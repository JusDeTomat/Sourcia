"""Window opening and app information."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from .. import __version__
from ..config import get_settings
from ..i18n import t
from ..security import (
    COOKIE_NAME,
    SESSION_ID,
    check_launch_token,
    guesses,
    is_admin,
    require_session,
    set_session_cookie,
)

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/open")
def open_window(token: str, request: Request):
    """The app window opens this address with the launch token."""
    guesses.check(request)
    if not check_launch_token(token):
        guesses.failed(request)
        raise HTTPException(401, t("invalid_token"))
    response = RedirectResponse("/", status_code=303)
    set_session_cookie(request, response, COOKIE_NAME, SESSION_ID)
    return response


@router.get("/app", dependencies=[Depends(require_session)])
def app_info(request: Request):
    s = get_settings()
    return {
        "version": __version__,
        "company_name": s.company_name,
        "language": s.language,
        "llm_enabled": s.llm_enabled,
        "data_dir": str(s.data_dir.resolve()),
        "server": s.server,
        "admin": is_admin(request),  # company console opened with the administrator link
        "company": _company(s),
        # The welcome assistant is shown at the first start, not to someone who already has documents, unless
        # asked again from Settings.
        "onboarded": (s.onboarded or _has_documents()) and not s.welcome_again,
    }


def _company(s) -> dict | None:
    """A desktop app of a company: the configuration file found (account not created yet), or the account."""
    if s.server:
        return None
    from .. import managed

    state = managed.public_state()
    return {
        "provisioning": state.get("provisioning"),
        "account": state.get("account"),
        "managed": state["managed"],
        "update": state.get("update"),
    }


def _has_documents() -> bool:
    from ..db import SessionLocal
    from ..models import Document, Folder

    with SessionLocal() as db:
        return db.query(Document.id).first() is not None or db.query(Folder.id).first() is not None


@router.post("/app/reveal-data", dependencies=[Depends(require_session)])
def reveal_data():
    """Opens the data folder (database, encrypted copies, log) in Finder / Explorer."""
    from ..storage import open_with_system

    if get_settings().server:
        raise HTTPException(400, t("server_only_desktop"))
    open_with_system(get_settings().data_dir.resolve())
    return {"ok": True}
