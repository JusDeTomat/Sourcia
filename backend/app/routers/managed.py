"""The desktop app's side of the company console: enroll, see the state, sync now, leave."""

from pathlib import Path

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


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class ProvisioningIn(BaseModel):
    path: str = Field(default="", max_length=2048)  # chosen in the desktop file dialog
    content: str = Field(default="", max_length=100_000)  # or read by the page (server mode)


def _account(fn, *args) -> dict:
    if get_settings().server:
        raise HTTPException(400, t("server_only_desktop"))
    try:
        out = fn(*args)
    except managed.ManagedError as exc:
        raise HTTPException(400, str(exc)) from exc
    _onboarded()
    return out


def _onboarded() -> None:
    """A company account replaces the welcome assistant: the company settings are already there."""
    from .settings import OnboardingIn, onboarding

    onboarding(OnboardingIn(done=True))


@router.post("/signup")
def signup(body: SignupIn):
    return _account(managed.signup, body.name.strip(), body.email.strip(), body.password)


@router.post("/login")
def login(body: LoginIn):
    return _account(managed.login, body.email.strip(), body.password)


@router.post("/provisioning")
def provisioning(body: ProvisioningIn):
    """The configuration file given by the IT department, opened by the user."""
    try:
        content = body.content or Path(body.path).read_text(encoding="utf-8-sig")
        managed.import_provisioning(content)
    except (OSError, managed.ManagedError) as exc:
        raise HTTPException(
            400, str(exc) if isinstance(exc, managed.ManagedError) else t("provisioning_invalid")
        ) from exc
    return managed.public_state()


@router.post("/sync")
def sync_now():
    return managed.report()


@router.delete("")
def leave():
    managed.leave()
    return managed.public_state()
