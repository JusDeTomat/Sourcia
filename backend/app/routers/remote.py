"""Cloud storage reached through rclone: accounts, their folders, and following one of them."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import remote
from ..config import get_settings
from ..db import get_db
from ..i18n import t
from ..models import Folder
from ..security import audit, require_session
from .folders import follow, unfollow

router = APIRouter(prefix="/api/remote", tags=["remote"], dependencies=[Depends(require_session)])


def _error(exc: remote.RemoteError) -> HTTPException:
    message = t(exc.code, hint=remote.install_hint())
    return HTTPException(400, f"{message} ({exc.detail})" if exc.detail else message)


@router.get("")
def overview():
    """Whether rclone is installed, its accounts, and the services that can be connected from here."""
    s = get_settings()
    installed = remote.binary() is not None
    try:
        accounts = remote.accounts() if installed else []
        hidden = remote.hidden() if installed else []
        error = None
    except remote.RemoteError as exc:
        accounts, hidden, error = [], [], _error(exc).detail
    return {
        "installed": installed,
        "install_hint": remote.install_hint(),
        # Signing in opens a page on this computer: not possible from a server's browser.
        "can_connect": installed and not s.server,
        "connectable": [{"type": k, "label": v} for k, v in remote.CONNECTABLE.items()],
        "remotes": accounts,
        "hidden": hidden,
        "job": remote.connect_job(),
        "error": error,
    }


class ConnectIn(BaseModel):
    type: str


@router.post("/connect")
def connect(body: ConnectIn):
    if get_settings().server:
        raise HTTPException(400, t("server_only_desktop"))
    try:
        return remote.connect(body.type)
    except remote.RemoteError as exc:
        raise _error(exc) from exc


@router.get("/dirs")
def dirs(remote_name: str, path: str = ""):
    try:
        return {"remote": remote_name, "path": path.strip("/"), "dirs": remote.list_dirs(remote_name, path)}
    except remote.RemoteError as exc:
        raise _error(exc) from exc


class FollowIn(BaseModel):
    remote: str
    path: str = ""


@router.post("/folders")
def follow_remote(body: FollowIn, db: Session = Depends(get_db)):
    """Follows a cloud folder: it is copied in the background, then indexed."""
    try:
        mirror, created = remote.add(body.remote, body.path)
    except remote.RemoteError as exc:
        raise _error(exc) from exc
    audit(db, "remote_followed", f"{body.remote}:{body.path}")
    try:
        out = follow(db, mirror.resolve())
    except HTTPException:
        if created:
            remote.forget(mirror)
        raise
    remote.trigger()  # first copy, now that the folder exists: its scan follows the copy
    return out


@router.delete("/{name}")
def disconnect(name: str, db: Session = Depends(get_db)):
    """Removes a cloud account from Sourcia: its followed folders leave Sourcia with their local copies.
    Nothing is deleted in the cloud."""
    copies = {str(p.resolve()) for p in remote.followed_by(name)}
    try:
        remote.disconnect(name)
    except remote.RemoteError as exc:
        raise _error(exc) from exc
    for folder in db.query(Folder).all():
        if folder.path in copies:
            unfollow(db, folder)
    audit(db, "remote_disconnected", name)
    return {"ok": True, "folders": len(copies)}


@router.post("/{name}/show")
def show(name: str):
    """Shows again an account of the user's rclone that was disconnected (hidden) in Sourcia."""
    remote.show(name)
    return {"ok": True}
