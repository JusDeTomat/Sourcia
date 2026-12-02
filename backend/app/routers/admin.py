"""Company console (server mode, administrator link): the fleet of desktop apps, imposed settings,
enrollment codes and the statistics of the whole company."""

from collections import Counter
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import __version__, console
from ..db import get_db
from ..i18n import t
from ..models import Device, EnrollmentCode
from ..security import (
    ADMIN_COOKIE,
    COOKIE_NAME,
    SESSION_ID,
    admin_session,
    audit,
    aware,
    check_admin_token,
    require_admin,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin = [Depends(require_admin)]


@router.get("/open")
def open_console(token: str):
    """The administrator link: opens the console (and Sourcia itself)."""
    if not check_admin_token(token):
        raise HTTPException(401, t("invalid_token"))
    response = RedirectResponse("/#/admin", status_code=303)
    response.set_cookie(ADMIN_COOKIE, admin_session(), httponly=True, samesite="strict", path="/")
    response.set_cookie(COOKIE_NAME, SESSION_ID, httponly=True, samesite="strict", path="/")
    return response


def _device_out(d: Device) -> dict:
    r = d.report or {}
    return {
        "id": d.id,
        "name": d.name,
        "user": d.user,
        "platform": d.platform,
        "version": d.version,
        "outdated": bool(d.version) and _version(d.version) < _version(__version__),
        "enrolled_at": d.enrolled_at,
        "last_seen": d.last_seen,
        "online": console.online(d) and not d.revoked_at,
        "revoked": bool(d.revoked_at),
        "left": bool(r.get("left")),
        "documents": r.get("documents", {}),
        "ai": r.get("ai", {}),
        "policy_applied": r.get("policy_updated_at") == console.policy()["updated_at"],
        "errors": r.get("errors", []),
    }


def _version(v: str) -> tuple:
    return tuple(int(p) if p.isdigit() else 0 for p in v.split("."))


@router.get("/devices", dependencies=admin)
def devices(db: Session = Depends(get_db)):
    return [_device_out(d) for d in db.query(Device).order_by(Device.revoked_at.isnot(None), Device.name)]


@router.post("/devices/{device_id}/revoke", dependencies=admin)
def revoke(device_id: int, db: Session = Depends(get_db)):
    """A lost computer, someone who left: the app no longer receives the settings (and the API key)."""
    d = db.get(Device, device_id) or _not_found()
    d.revoked_at = d.revoked_at or datetime.now(UTC)
    db.commit()
    audit(db, "device_revoked", d.name)
    return _device_out(d)


@router.delete("/devices/{device_id}", dependencies=admin)
def forget(device_id: int, db: Session = Depends(get_db)):
    d = db.get(Device, device_id) or _not_found()
    if not d.revoked_at:
        raise HTTPException(400, t("device_revoke_first"))
    db.delete(d)
    db.commit()
    return {"ok": True}


def _not_found():
    raise HTTPException(404, t("device_unknown"))


class PolicyIn(BaseModel):
    enabled: bool = True
    lock: bool = False
    company_name: str = Field(default="", max_length=120)
    language: str = Field(default="", max_length=5)
    llm_base_url: str = Field(default="", max_length=300)
    llm_model: str = Field(default="", max_length=120)
    embedding_model: str = Field(default="", max_length=120)
    llm_api_key: str | None = Field(default=None, max_length=500)  # None = unchanged


@router.get("/policy", dependencies=admin)
def read_policy():
    return console.policy()


@router.put("/policy", dependencies=admin)
def update_policy(body: PolicyIn, db: Session = Depends(get_db)):
    if body.llm_base_url and not body.llm_base_url.startswith(("http://", "https://")):
        raise HTTPException(400, t("url_scheme"))
    if body.language not in ("", "en", "fr"):
        raise HTTPException(400, t("check_input"))
    p = console.save_policy(body.model_dump(exclude={"llm_api_key"}), body.llm_api_key)
    audit(db, "policy_updated", f"enabled={p['enabled']} lock={p['lock']} model={p['llm_model']}")
    return p


class CodeIn(BaseModel):
    label: str = Field(default="", max_length=120)
    days: int = Field(default=7, ge=1, le=90)


@router.get("/codes", dependencies=admin)
def codes(db: Session = Depends(get_db)):
    out = []
    for c in db.query(EnrollmentCode).order_by(EnrollmentCode.created_at.desc()):
        expired = aware(c.expires_at) < datetime.now(UTC)
        out.append(
            {
                "id": c.id,
                "hint": c.hint,
                "label": c.label,
                "expires_at": c.expires_at,
                "uses": c.uses,
                "active": not (c.revoked or expired),
            }
        )
    return out


@router.post("/codes", dependencies=admin)
def create_code(body: CodeIn, request: Request, db: Session = Depends(get_db)):
    code = console.new_code(db, body.label, body.days)
    audit(db, "enrollment_code_created", body.label)
    # The address to type in the apps: the one the administrator uses to reach the console.
    return {"code": code, "console_url": str(request.base_url).rstrip("/"), "days": body.days}


@router.delete("/codes/{code_id}", dependencies=admin)
def revoke_code(code_id: int, db: Session = Depends(get_db)):
    c = db.get(EnrollmentCode, code_id)
    if c:
        c.revoked = True
        db.commit()
    return {"ok": True}


@router.get("/stats", dependencies=admin)
def stats(db: Session = Depends(get_db)):
    """The statistics of the whole company: the sum of the last report of every app (30 days)."""
    totals = Counter()
    unanswered, cited = [], Counter()
    for d in db.query(Device).filter(Device.revoked_at.is_(None)):
        r = (d.report or {}).get("stats") or {}
        for key in ("questions", "answered", "rated", "useful"):
            totals[key] += int(r.get(key) or 0)
        totals["documents"] += int(((d.report or {}).get("documents") or {}).get("all") or 0)
        unanswered += [u | {"device": d.name, "user": d.user} for u in r.get("unanswered", [])]
        for doc in r.get("top_documents", []):
            cited[doc["name"]] += int(doc["count"])
    q = totals["questions"]
    return {
        "devices": db.query(Device).filter(Device.revoked_at.is_(None)).count(),
        "questions": q,
        "answered_rate": totals["answered"] / q if q else None,
        "satisfaction": totals["useful"] / totals["rated"] if totals["rated"] else None,
        "documents": totals["documents"],
        "unanswered": sorted(unanswered, key=lambda u: str(u.get("date")), reverse=True)[:100],
        "top_documents": [{"name": n, "count": c} for n, c in cited.most_common(10)],
    }
