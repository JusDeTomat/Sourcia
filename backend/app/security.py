"""Mots de passe (Argon2), sessions (JWT en cookie httpOnly), chiffrement des fichiers, journal d'accès."""

import hashlib
import re
import secrets
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request
from pydantic import AfterValidator
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuditLog, AuthToken, User

COOKIE_NAME = "docpme_session"
_hasher = PasswordHasher()
_settings = get_settings()
_fernet = Fernet(_settings.encryption_key.encode())


def aware(dt: datetime) -> datetime:
    """SQLite renvoie des dates sans fuseau : on les considère en UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# --- Mots de passe -----------------------------------------------------------------

def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return _hasher.verify(hashed, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def check_password_strength(password: str) -> None:
    if len(password) < 10:
        raise HTTPException(400, "Le mot de passe doit contenir au moins 10 caractères.")


# --- Limitation des tentatives de connexion ----------------------------------------

_attempts: dict[str, list[float]] = defaultdict(list)


def throttle(key: str, limit: int = 8, window: int = 300) -> None:
    t = time.time()
    _attempts[key] = [a for a in _attempts[key] if t - a < window]
    if len(_attempts[key]) >= limit:
        raise HTTPException(429, "Trop de tentatives. Réessayez dans quelques minutes.")
    _attempts[key].append(t)


# --- Jetons ------------------------------------------------------------------------

def make_jwt(payload: dict, minutes: int) -> str:
    data = payload | {"exp": datetime.now(UTC) + timedelta(minutes=minutes)}
    return jwt.encode(data, _settings.secret_key, algorithm="HS256")


def read_jwt(token: str, kind: str) -> dict | None:
    try:
        data = jwt.decode(token, _settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return data if data.get("kind") == kind else None


def create_one_time_token(db: Session, user: User, hours: int) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=datetime.now(UTC) + timedelta(hours=hours),
        )
    )
    db.commit()
    return raw


def consume_one_time_token(db: Session, raw: str) -> User | None:
    tok = db.query(AuthToken).filter_by(token_hash=hashlib.sha256(raw.encode()).hexdigest()).first()
    if not tok or tok.used or aware(tok.expires_at) < datetime.now(UTC):
        return None
    tok.used = True
    return db.get(User, tok.user_id)


# --- Session courante --------------------------------------------------------------

def set_session_cookie(response, user: User) -> None:
    token = make_jwt(
        {"kind": "session", "sub": str(user.id), "sv": user.session_version},
        _settings.session_hours * 60,
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=_settings.cookie_secure,
        samesite="lax",
        max_age=_settings.session_hours * 3600,
        path="/",
    )


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    data = read_jwt(request.cookies.get(COOKIE_NAME, ""), "session")
    if not data:
        raise HTTPException(401, "Non connecté.")
    user = db.get(User, int(data["sub"]))
    if not user or not user.active or user.session_version != data.get("sv"):
        raise HTTPException(401, "Session expirée.")
    return user


def local_user(db: Session) -> User:
    """Mode bureau : profil local unique, créé au premier lancement."""
    user = db.query(User).filter_by(role="admin", active=True).order_by(User.id).first()
    if not user:
        user = User(email="local@docpme", name="", role="admin")
        db.add(user)
        db.commit()
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Réservé aux administrateurs.")
    return user


# --- Chiffrement des fichiers ------------------------------------------------------

def encrypt(data: bytes) -> bytes:
    return _fernet.encrypt(data)


def decrypt(data: bytes) -> bytes:
    return _fernet.decrypt(data)


# --- Journal d'accès ---------------------------------------------------------------

def audit(db: Session, request: Request | None, user: User | None, action: str, detail: str = "") -> None:
    ip = request.client.host if request and request.client else ""
    db.add(AuditLog(user_id=user.id if user else None, action=action, detail=detail[:2000], ip=ip))
    db.commit()


# --- Adresses e-mail ---------------------------------------------------------------

def _check_email(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value) or len(value) > 255:
        raise ValueError("Adresse e-mail invalide.")
    return value


# Volontairement tolérant : les PME utilisent parfois des domaines internes.
Email = Annotated[str, AfterValidator(_check_email)]
