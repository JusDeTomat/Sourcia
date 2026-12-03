"""What the company's desktop apps call on the console: create an account, sign in, report, leave."""

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import __version__, console, installers, tls
from ..config import get_settings
from ..db import get_db
from ..i18n import t
from ..models import Account, Device, now
from ..security import audit, guesses

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


def _server_only() -> None:
    if not get_settings().server:
        raise HTTPException(404, t("console_only"))


def _device(db: Session, authorization: str) -> Device:
    device = console.device_for(db, authorization.removeprefix("Bearer ").strip())
    if not device:
        raise HTTPException(401, t("device_unknown"))
    return device


def _answer(device: Device, db: Session | None = None) -> dict:
    account = db.get(Account, device.account_id) if db and device.account_id else None
    if device.revoked_at or (account and account.disabled_at):
        return {"revoked": True, "policy": None}
    p = console.policy(with_key=True)
    return {
        "revoked": False,
        "policy": p if p["enabled"] else None,
        "console_version": __version__,
        "update": _update(device),
        "addresses": console.addresses(),
    }


def _update(device: Device) -> dict | None:
    """A newer version for the computer's system: the app downloads it from /api/fleet/installer and checks it
    against the fingerprint given here."""
    return installers.update_for(device.platform, device.version)


@router.get("/installer", dependencies=[Depends(_server_only)])
def installer(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """The software offered to this computer as an update (the ZIP as uploaded: the app is already set up)."""
    device = _device(db, authorization)
    update = None if _answer(device, db)["revoked"] else _update(device)
    if not update:
        raise HTTPException(404, t("update_unavailable"))
    return FileResponse(installers.path_of(update["system"]), media_type="application/zip")


@router.post("/report", dependencies=[Depends(_server_only)])
def report(body: dict, request: Request, authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """The app's state (counts, AI, statistics of the period); the answer carries the imposed settings."""
    device = _device(db, authorization)
    if not device.revoked_at:
        device.last_seen = now()
        device.version = str(body.get("version", device.version))[:20]
        device.platform = str(body.get("platform", device.platform))[:40]
        device.report = body
        db.commit()
    answer = _answer(device, db)
    if tls.enabled() and request.url.scheme == "http" and not answer.get("revoked"):
        # An app configured before HTTPS: told where the console is now, and its certificate.
        answer["console_https"] = {
            "url": tls.https_url(console.deployment()["console_url"] or str(request.base_url)),
            "certificate": tls.certificate(),
        }
    return answer


class DeviceIn(BaseModel):
    name: str = Field(max_length=120)
    platform: str = Field(default="", max_length=40)
    version: str = Field(default="", max_length=20)


class SignupIn(BaseModel):
    key: str = Field(max_length=100)
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    device: DeviceIn


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    device: DeviceIn


def _check_key(key: str, request: Request) -> None:
    """The deployment key of the configuration file, given by every call of an app not signed in yet."""
    guesses.check(request)
    if not console.key_ok(key):
        guesses.failed(request)
        raise HTTPException(403, t("deployment_key_invalid"))


@router.get("/company", dependencies=[Depends(_server_only)])
def company(key: str, request: Request):
    """What the account screen of a company app shows (it holds the deployment key of the configuration file)."""
    _check_key(key, request)
    p = console.policy()
    return {"company": p["company_name"], "domains": console.deployment()["domains"]}


def _new_device(db: Session, account: Account, device: DeviceIn) -> dict:
    d, token = console.enroll(db, device.name, account.name, device.platform, device.version)
    d.account_id = account.id
    account.last_login = now()
    db.commit()
    return {"device_id": d.id, "token": token, "account": {"name": account.name, "email": account.email}} | _answer(
        d, db
    )


@router.post("/signup", dependencies=[Depends(_server_only)])
def signup(body: SignupIn, request: Request, db: Session = Depends(get_db)):
    """An employee creates their account from the software: company e-mail, password."""
    _check_key(body.key, request)
    email = body.email.strip().lower()
    if not console.email_allowed(email):
        raise HTTPException(
            400, t("email_not_allowed", domains=", ".join(f"@{d}" for d in console.deployment()["domains"]))
        )
    if len(body.password) < console.PASSWORD_MIN:
        raise HTTPException(400, t("password_too_short", n=console.PASSWORD_MIN))
    account = console.account_for(db, email)
    if account and (account.password_hash or account.disabled_at):
        raise HTTPException(409, t("account_exists"))
    if account:  # reset by the administrator: the person sets a new password
        account.name = body.name.strip()
        account.password_hash = console.hash_password(body.password)
    else:
        account = Account(name=body.name.strip(), email=email, password_hash=console.hash_password(body.password))
        db.add(account)
    db.commit()
    audit(db, "account_created", f"{account.name} <{account.email}>")
    return _new_device(db, account, body.device)


@router.post("/login", dependencies=[Depends(_server_only)])
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    """Signing in on a computer (a new one, or after reinstalling)."""
    guesses.check(request)
    account = console.account_for(db, body.email)
    if not account or not console.check_password(body.password, account.password_hash):
        guesses.failed(request)
        raise HTTPException(401, t("login_failed"))
    if account.disabled_at:
        raise HTTPException(403, t("account_disabled"))
    audit(db, "account_signed_in", account.email)
    return _new_device(db, account, body.device)


@router.post("/leave", dependencies=[Depends(_server_only)])
def leave(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """The employee stopped the management of the app: it is kept in the list as left."""
    device = _device(db, authorization)
    device.revoked_at = device.revoked_at or now()
    device.report = (device.report or {}) | {"left": True}
    db.commit()
    audit(db, "device_left", device.name)
    return {"ok": True}
