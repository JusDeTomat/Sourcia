from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..mailer import mail_enabled, send_mail
from ..models import User
from ..security import Email, admin_user, audit, create_one_time_token
from .auth import user_out

router = APIRouter(prefix="/api/users", tags=["users"])


def _invite(db: Session, user: User, first: bool) -> dict:
    token = create_one_time_token(db, user, hours=72)
    link = f"{get_settings().public_url}/#/reset/{token}"
    s = get_settings()
    subject = f"Votre accès à l'assistant documentaire {s.company_name}" if first else "Choisissez un nouveau mot de passe DocPME"
    sent = send_mail(
        user.email,
        subject,
        f"Bonjour {user.name},\n\nVoici votre lien pour choisir votre mot de passe (valable 3 jours) :\n{link}\n",
    )
    return {"user": user_out(user), "link": link, "email_sent": sent}


@router.get("")
def list_users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {"users": [user_out(u) for u in db.query(User).order_by(User.name, User.email)], "mail_enabled": mail_enabled()}


class UserIn(BaseModel):
    email: Email
    name: str = ""
    role: Literal["admin", "user"] = "user"


@router.post("")
def create_user(body: UserIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "Un compte existe déjà avec cet e-mail.")
    user = User(email=email, name=body.name.strip() or email.split("@")[0], role=body.role)
    db.add(user)
    db.commit()
    audit(db, request, admin, "user_created", email)
    return _invite(db, user, first=True)


class UserPatch(BaseModel):
    name: str | None = None
    role: Literal["admin", "user"] | None = None
    active: bool | None = None


def _last_admin(db: Session, user: User) -> bool:
    return user.role == "admin" and db.query(User).filter_by(role="admin", active=True).count() <= 1


@router.patch("/{user_id}")
def update_user(user_id: int, body: UserPatch, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "Utilisateur introuvable.")
    if (body.role == "user" or body.active is False) and _last_admin(db, user):
        raise HTTPException(400, "Il doit rester au moins un administrateur actif.")
    if body.name is not None:
        user.name = body.name.strip()
    if body.role is not None:
        user.role = body.role
    if body.active is not None:
        user.active = body.active
        user.session_version += 1
    db.commit()
    audit(db, request, admin, "user_updated", f"{user.email} {body.model_dump(exclude_none=True)}")
    return user_out(user)


@router.post("/{user_id}/link")
def reset_link(user_id: int, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "Utilisateur introuvable.")
    audit(db, request, admin, "user_link", user.email)
    return _invite(db, user, first=user.password_hash is None)


@router.delete("/{user_id}")
def delete_user(user_id: int, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "Utilisateur introuvable.")
    if user.id == admin.id:
        raise HTTPException(400, "Vous ne pouvez pas supprimer votre propre compte.")
    if _last_admin(db, user):
        raise HTTPException(400, "Il doit rester au moins un administrateur actif.")
    db.delete(user)
    db.commit()
    audit(db, request, admin, "user_deleted", user.email)
    return {"ok": True}
