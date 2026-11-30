"""Accès à la fenêtre (jeton de lancement → cookie de session), chiffrement des fichiers, journal."""

import hmac
import secrets
from datetime import UTC, datetime

from cryptography.fernet import Fernet
from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AuditLog

COOKIE_NAME = "docpme_session"
SESSION_ID = secrets.token_urlsafe(32)  # valable tant que le logiciel est ouvert
_fernet = Fernet(get_settings().encryption_key.encode())


def aware(dt: datetime) -> datetime:
    """SQLite renvoie des dates sans fuseau : on les considère en UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def check_launch_token(token: str) -> bool:
    expected = get_settings().desktop_token
    return bool(expected) and hmac.compare_digest(token, expected)


def require_session(request: Request) -> None:
    if not hmac.compare_digest(request.cookies.get(COOKIE_NAME, ""), SESSION_ID):
        raise HTTPException(401, "Session expirée.")


def encrypt(data: bytes) -> bytes:
    return _fernet.encrypt(data)


def decrypt(data: bytes) -> bytes:
    return _fernet.decrypt(data)


def audit(db: Session, action: str, detail: str = "") -> None:
    db.add(AuditLog(action=action, detail=detail[:2000]))
    db.commit()
