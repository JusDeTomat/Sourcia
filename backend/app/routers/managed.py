"""The desktop app's side of the company console: enroll, see the state, sync now, leave."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import managed
from ..config import get_settings
from ..i18n import t
from ..security import require_session

router = APIRouter(prefix="/api/managed", tags=["managed"], dependencies=[Depends(require_session)])


@router.get("")
def read():
    return managed.public_state()


class EnrollIn(BaseModel):
    console: str = Field(min_length=3, max_length=300)
    code: str = Field(min_length=4, max_length=40)
    user: str = Field(default="", max_length=120)


@router.post("/enroll")
def enroll(body: EnrollIn):
    if get_settings().server:
        raise HTTPException(400, t("server_only_desktop"))
    if managed.state():
        raise HTTPException(409, t("already_managed"))
    try:
        return managed.enroll(body.console, body.code, body.user)
    except managed.ManagedError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sync")
def sync_now():
    return managed.report()


@router.delete("")
def leave():
    managed.leave()
    return managed.public_state()
