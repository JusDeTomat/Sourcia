"""Ouverture de la fenêtre et informations sur le logiciel."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse

from .. import __version__
from ..config import get_settings
from ..security import COOKIE_NAME, SESSION_ID, check_launch_token, require_session

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/open")
def open_window(token: str):
    """La fenêtre du logiciel s'ouvre sur cette adresse avec le jeton de lancement."""
    if not check_launch_token(token):
        raise HTTPException(401, "Jeton invalide.")
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(COOKIE_NAME, SESSION_ID, httponly=True, samesite="strict", path="/")
    return response


@router.get("/app", dependencies=[Depends(require_session)])
def app_info():
    s = get_settings()
    return {"version": __version__, "company_name": s.company_name, "llm_enabled": s.llm_enabled}
