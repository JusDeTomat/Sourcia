from datetime import UTC, datetime

import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..mailer import send_mail
from ..models import User
from ..security import (
    Email,
    COOKIE_NAME,
    audit,
    check_password_strength,
    consume_one_time_token,
    create_one_time_token,
    current_user,
    hash_password,
    make_jwt,
    read_jwt,
    set_session_cookie,
    throttle,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])


def user_out(u: User) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "name": u.name,
        "role": u.role,
        "mfa_enabled": u.mfa_enabled,
        "active": u.active,
        "invited": u.password_hash is None,
        "created_at": u.created_at,
        "last_login": u.last_login,
    }


# --- Premier lancement -------------------------------------------------------------

@router.get("/setup")
def setup_status(db: Session = Depends(get_db)):
    s = get_settings()
    return {
        "needs_setup": not s.desktop and db.query(User).count() == 0,
        "company_name": s.company_name,
        "llm_enabled": s.llm_enabled,
        "desktop": s.desktop,
    }


class SetupIn(BaseModel):
    name: str
    email: Email
    password: str


@router.post("/setup")
def setup(body: SetupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if get_settings().desktop or db.query(User).count() > 0:
        raise HTTPException(409, "L'application est déjà configurée.")
    check_password_strength(body.password)
    user = User(email=body.email.lower(), name=body.name.strip(), role="admin", password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    audit(db, request, user, "setup")
    set_session_cookie(response, user)
    return user_out(user)


# --- Connexion ---------------------------------------------------------------------

class LoginIn(BaseModel):
    email: Email
    password: str


def _finish_login(db: Session, request: Request, response: Response, user: User) -> dict:
    user.last_login = datetime.now(UTC)
    db.commit()
    audit(db, request, user, "login")
    set_session_cookie(response, user)
    return {"user": user_out(user)}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    throttle(f"login:{email}")
    throttle(f"ip:{request.client.host if request.client else ''}", limit=30)
    user = db.query(User).filter_by(email=email).first()
    if not user or not user.active or not verify_password(body.password, user.password_hash):
        audit(db, request, user, "login_failed", email)
        raise HTTPException(401, "E-mail ou mot de passe incorrect.")
    if user.mfa_enabled:
        return {"mfa_required": True, "ticket": make_jwt({"kind": "mfa", "sub": str(user.id)}, 5)}
    return _finish_login(db, request, response, user)


class MfaIn(BaseModel):
    ticket: str
    code: str


@router.post("/auth/mfa")
def login_mfa(body: MfaIn, request: Request, response: Response, db: Session = Depends(get_db)):
    data = read_jwt(body.ticket, "mfa")
    if not data:
        raise HTTPException(401, "Session expirée, reconnectez-vous.")
    throttle(f"mfa:{data['sub']}", limit=6)
    user = db.get(User, int(data["sub"]))
    if not user or not user.active or not user.mfa_secret:
        raise HTTPException(401, "Session expirée, reconnectez-vous.")
    if not pyotp.TOTP(user.mfa_secret).verify(body.code.replace(" ", ""), valid_window=1):
        audit(db, request, user, "mfa_failed")
        raise HTTPException(401, "Code incorrect.")
    return _finish_login(db, request, response, user)


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


# --- Mot de passe ------------------------------------------------------------------

class ForgotIn(BaseModel):
    email: Email


@router.post("/auth/forgot")
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    throttle(f"forgot:{request.client.host if request.client else ''}", limit=5)
    user = db.query(User).filter_by(email=body.email.lower(), active=True).first()
    if user:
        token = create_one_time_token(db, user, hours=2)
        link = f"{get_settings().public_url}/#/reset/{token}"
        send_mail(
            user.email,
            "Réinitialisation de votre mot de passe DocPME",
            f"Bonjour,\n\nPour choisir un nouveau mot de passe, ouvrez ce lien (valable 2 heures) :\n{link}\n\n"
            "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message.",
        )
        audit(db, request, user, "password_reset_requested")
    # Réponse identique que le compte existe ou non.
    return {"ok": True}


class ResetIn(BaseModel):
    token: str
    password: str


@router.post("/auth/reset")
def reset(body: ResetIn, request: Request, response: Response, db: Session = Depends(get_db)):
    check_password_strength(body.password)
    user = consume_one_time_token(db, body.token)
    if not user or not user.active:
        raise HTTPException(400, "Lien invalide ou expiré.")
    user.password_hash = hash_password(body.password)
    user.session_version += 1
    db.commit()
    audit(db, request, user, "password_reset")
    if user.mfa_enabled:
        return {"mfa_required": True, "ticket": make_jwt({"kind": "mfa", "sub": str(user.id)}, 5)}
    return _finish_login(db, request, response, user)


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/auth/password")
def change_password(
    body: PasswordIn, request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(400, "Mot de passe actuel incorrect.")
    check_password_strength(body.new)
    user.password_hash = hash_password(body.new)
    user.session_version += 1
    db.commit()
    audit(db, request, user, "password_changed")
    set_session_cookie(response, user)
    return {"ok": True}


# --- Double authentification (TOTP) ------------------------------------------------

@router.post("/auth/mfa/setup")
def mfa_setup(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.mfa_enabled:
        raise HTTPException(400, "La double authentification est déjà activée.")
    user.mfa_secret = pyotp.random_base32()
    db.commit()
    uri = pyotp.TOTP(user.mfa_secret).provisioning_uri(name=user.email, issuer_name="DocPME")
    return {"secret": user.mfa_secret, "uri": uri}


class CodeIn(BaseModel):
    code: str


@router.post("/auth/mfa/enable")
def mfa_enable(body: CodeIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.mfa_secret or not pyotp.TOTP(user.mfa_secret).verify(body.code.replace(" ", ""), valid_window=1):
        raise HTTPException(400, "Code incorrect.")
    user.mfa_enabled = True
    db.commit()
    audit(db, request, user, "mfa_enabled")
    return user_out(user)


class DisableIn(BaseModel):
    password: str


@router.post("/auth/mfa/disable")
def mfa_disable(body: DisableIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(400, "Mot de passe incorrect.")
    user.mfa_enabled, user.mfa_secret = False, None
    db.commit()
    audit(db, request, user, "mfa_disabled")
    return user_out(user)
