"""Company console (server mode, administrator link): the fleet of desktop apps, imposed settings,
enrollment codes and the statistics of the whole company."""

from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import __version__, console
from ..db import get_db
from ..i18n import t
from ..models import AuditLog, Device, EnrollmentCode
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
    audit(db, "device_removed", d.name)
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
        audit(db, "enrollment_code_revoked", c.label or c.hint)
    return {"ok": True}


def _active(db: Session):
    return db.query(Device).filter(Device.revoked_at.is_(None))


@router.get("/stats", dependencies=admin)
def stats(db: Session = Depends(get_db)):
    """The statistics of the whole company: the sum of the last report of every app (30 days)."""
    totals: Counter = Counter()
    per_day: Counter = Counter()
    unanswered, cited, per_device = [], Counter(), []
    for d in _active(db):
        r = (d.report or {}).get("stats") or {}
        for key in ("questions", "answered", "rated", "useful"):
            totals[key] += int(r.get(key) or 0)
        totals["documents"] += int(((d.report or {}).get("documents") or {}).get("all") or 0)
        unanswered += [u | {"device": d.name, "user": d.user} for u in r.get("unanswered", [])]
        for doc in r.get("top_documents", []):
            cited[doc["name"]] += int(doc["count"])
        for day in r.get("timeline", []):
            per_day[day["date"]] += int(day["count"])
        q = int(r.get("questions") or 0)
        per_device.append(
            {
                "id": d.id,
                "name": d.name,
                "user": d.user,
                "questions": q,
                "answered_rate": int(r.get("answered") or 0) / q if q else None,
            }
        )
    q = totals["questions"]
    today = datetime.now(UTC).date()
    days = [(today - timedelta(days=i)).isoformat() for i in range(29, -1, -1)]
    return {
        "devices": _active(db).count(),
        "questions": q,
        "answered_rate": totals["answered"] / q if q else None,
        "satisfaction": totals["useful"] / totals["rated"] if totals["rated"] else None,
        "rated": totals["rated"],
        "documents": totals["documents"],
        "timeline": [{"date": d, "count": per_day.get(d, 0)} for d in days],
        "per_device": sorted(per_device, key=lambda x: -x["questions"]),
        "unanswered": sorted(unanswered, key=lambda u: str(u.get("date")), reverse=True)[:100],
        "top_documents": [{"name": n, "count": c} for n, c in cited.most_common(10)],
    }


@router.get("/overview", dependencies=admin)
def overview(db: Session = Depends(get_db)):
    """The console's home: state of the fleet, of the imposed settings and of the codes, and what needs a look."""
    devices = [_device_out(d) for d in db.query(Device)]
    active = [d for d in devices if not d["revoked"]]
    p = console.policy()
    now_ = datetime.now(UTC)
    alerts = []
    for d in active:
        if not d["last_seen"] or now_ - aware(d["last_seen"]) > timedelta(days=3):
            alerts.append(
                {"kind": "silent", "device": d["id"], "name": d["name"], "user": d["user"], "since": d["last_seen"]}
            )
        if d["errors"]:
            alerts.append(
                {"kind": "errors", "device": d["id"], "name": d["name"], "user": d["user"], "detail": d["errors"][0]}
            )
        if d["outdated"]:
            alerts.append(
                {"kind": "outdated", "device": d["id"], "name": d["name"], "user": d["user"], "detail": d["version"]}
            )
        if p["enabled"] and d["online"] and not d["policy_applied"]:
            alerts.append({"kind": "policy", "device": d["id"], "name": d["name"], "user": d["user"]})
    codes = db.query(EnrollmentCode).filter(EnrollmentCode.revoked.is_(False)).all()
    return {
        "version": __version__,
        "devices": {
            "active": len(active),
            "online": sum(1 for d in active if d["online"]),
            "revoked": sum(1 for d in devices if d["revoked"]),
            "outdated": sum(1 for d in active if d["outdated"]),
            "policy_applied": sum(1 for d in active if d["policy_applied"]),
        },
        "policy": {"enabled": p["enabled"], "lock": p["lock"], "model": p["llm_model"], "updated_at": p["updated_at"]},
        "codes": sum(1 for c in codes if aware(c.expires_at) > now_),
        "alerts": alerts,
        "recent": [d for d in sorted(active, key=lambda d: str(d["last_seen"] or ""), reverse=True)][:5],
    }


@router.get("/devices/{device_id}", dependencies=admin)
def device_detail(device_id: int, db: Session = Depends(get_db)):
    """One app: its state and the statistics of its last report."""
    d = db.get(Device, device_id) or _not_found()
    r = d.report or {}
    st = r.get("stats") or {}
    q = int(st.get("questions") or 0)
    return _device_out(d) | {
        "token_hint": d.token_hash[:8],
        "stats": {
            "questions": q,
            "answered_rate": int(st.get("answered") or 0) / q if q else None,
            "satisfaction": int(st.get("useful") or 0) / int(st["rated"]) if st.get("rated") else None,
            "p95_latency_ms": st.get("p95_latency_ms"),
            "timeline": st.get("timeline", []),
            "unanswered": st.get("unanswered", []),
            "top_documents": st.get("top_documents", []),
        },
    }


# Actions recorded by the console (and by the server itself).
CONSOLE_ACTIONS = {
    "device_enrolled",
    "device_revoked",
    "device_left",
    "device_removed",
    "enrollment_code_revoked",
    "policy_updated",
    "enrollment_code_created",
}


@router.get("/journal", dependencies=admin)
def journal(limit: int = 200, everything: bool = False, db: Session = Depends(get_db)):
    """What happened: enrollments, revocations, imposed settings, codes (or every action with `everything`)."""
    query = db.query(AuditLog).order_by(AuditLog.created_at.desc())
    if not everything:
        query = query.filter(AuditLog.action.in_(sorted(CONSOLE_ACTIONS)))
    return [
        {"id": a.id, "action": a.action, "detail": a.detail, "date": a.created_at}
        for a in query.limit(min(limit, 1000))
    ]
