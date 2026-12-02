"""What the enrolled desktop apps call on the company console: enroll, report, leave."""

import time

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import __version__, console
from ..config import get_settings
from ..db import get_db
from ..i18n import t
from ..models import Device, now
from ..security import audit

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


def _server_only() -> None:
    if not get_settings().server:
        raise HTTPException(404, t("console_only"))


def _device(db: Session, authorization: str) -> Device:
    device = console.device_for(db, authorization.removeprefix("Bearer ").strip())
    if not device:
        raise HTTPException(401, t("device_unknown"))
    return device


def _answer(device: Device) -> dict:
    if device.revoked_at:
        return {"revoked": True, "policy": None}
    p = console.policy(with_key=True)
    return {"revoked": False, "policy": p if p["enabled"] else None, "console_version": __version__}


class EnrollIn(BaseModel):
    code: str = Field(max_length=40)
    name: str = Field(max_length=120)
    user: str = Field(default="", max_length=120)
    platform: str = Field(default="", max_length=40)
    version: str = Field(default="", max_length=20)


@router.post("/enroll", dependencies=[Depends(_server_only)])
def enroll(body: EnrollIn, db: Session = Depends(get_db)):
    if not console.use_code(db, body.code):
        time.sleep(1)  # slows down guessing
        raise HTTPException(403, t("enrollment_code_invalid"))
    device, token = console.enroll(db, body.name, body.user, body.platform, body.version)
    audit(db, "device_enrolled", f"{device.name} ({device.user})" if device.user else device.name)
    return {"device_id": device.id, "token": token} | _answer(device)


@router.post("/report", dependencies=[Depends(_server_only)])
def report(body: dict, authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """The app's state (counts, AI, statistics of the period); the answer carries the imposed settings."""
    device = _device(db, authorization)
    if not device.revoked_at:
        device.last_seen = now()
        device.version = str(body.get("version", device.version))[:20]
        device.platform = str(body.get("platform", device.platform))[:40]
        device.report = body
        db.commit()
    return _answer(device)


@router.post("/leave", dependencies=[Depends(_server_only)])
def leave(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """The employee stopped the management of the app: it is kept in the list as left."""
    device = _device(db, authorization)
    device.revoked_at = device.revoked_at or now()
    device.report = (device.report or {}) | {"left": True}
    db.commit()
    audit(db, "device_left", device.name)
    return {"ok": True}
