"""Company console (server mode, administrator link): the fleet of desktop apps, imposed settings,
accounts, deployment and the statistics of the whole company."""

import os
import secrets
from collections import Counter
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import __version__, backup, console, installers, tls
from ..config import get_settings
from ..db import get_db
from ..i18n import t
from ..models import Account, AuditLog, Device
from ..security import (
    ADMIN_COOKIE,
    COOKIE_NAME,
    SESSION_ID,
    admin_session,
    audit,
    aware,
    check_admin_token,
    guesses,
    require_admin,
    set_session_cookie,
)
from .install import install_command

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin = [Depends(require_admin)]


@router.get("/open")
def open_console(token: str, request: Request):
    """The administrator link: opens the console (and Sourcia itself)."""
    guesses.check(request)
    if not check_admin_token(token):
        guesses.failed(request)
        raise HTTPException(401, t("invalid_token"))
    response = RedirectResponse("/#/admin", status_code=303)
    set_session_cookie(request, response, ADMIN_COOKIE, admin_session())
    set_session_cookie(request, response, COOKIE_NAME, SESSION_ID)
    return response


@router.post("/link", dependencies=admin)
def renew_admin_link(request: Request, db: Session = Depends(get_db)):
    """A new administrator link: every browser that opened the console with the old one is signed out, this one
    stays signed in. Kept in the data folder (.admin_token) and printed at the next start."""
    s = get_settings()
    token = secrets.token_urlsafe(24)
    path = s.data_dir / ".admin_token"
    path.write_text(token)
    path.chmod(0o600)
    s.admin_token = token
    os.environ["SOURCIA_ADMIN_TOKEN"] = token
    audit(db, "admin_link_renewed")
    link = f"{str(request.base_url).rstrip('/')}/api/admin/open?token={token}"
    response = JSONResponse({"link": link})
    set_session_cookie(request, response, ADMIN_COOKIE, admin_session())
    return response


@router.post("/logout")
def sign_out():
    """Leaves the console on this browser (the administrator link opens it again)."""
    response = JSONResponse({"ok": True})
    for name in (ADMIN_COOKIE, COOKIE_NAME):
        response.delete_cookie(name, path="/")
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
    """The console's home: state of the fleet and of the imposed settings, and what needs a look."""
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
    return {
        "version": __version__,
        "devices": {
            "active": len(active),
            "online": sum(1 for d in active if d["online"]),
            "revoked": sum(1 for d in devices if d["revoked"]),
            "outdated": sum(1 for d in active if d["outdated"]),
            "policy_applied": sum(1 for d in active if d["policy_applied"]),
        },
        "policy": {
            "enabled": p["enabled"],
            "lock": p["lock"],
            "model": p["llm_model"],
            "updated_at": p["updated_at"],
            "company_name": p["company_name"],
        },
        "alerts": alerts,
        "recent": sorted(active, key=lambda d: str(d["last_seen"] or ""), reverse=True)[:5],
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
    "account_created",
    "account_signed_in",
    "account_disabled",
    "account_enabled",
    "account_reset",
    "admin_link_renewed",
    "deployment_updated",
    "deployment_key_renewed",
    "installer_uploaded",
    "installer_removed",
    "backup_made",
    "policy_updated",
}


@router.get("/journal", dependencies=admin)
def journal(limit: int = 200, everything: bool = False, db: Session = Depends(get_db)):
    """What happened: accounts, computers, imposed settings, deployment (or every action with `everything`)."""
    query = db.query(AuditLog).order_by(AuditLog.created_at.desc())
    if not everything:
        query = query.filter(AuditLog.action.in_(sorted(CONSOLE_ACTIONS)))
    return [
        {"id": a.id, "action": a.action, "detail": a.detail, "date": a.created_at}
        for a in query.limit(min(limit, 1000))
    ]


# --- People and deployment ------------------------------------------------------------------------------


@router.get("/accounts", dependencies=admin)
def accounts(db: Session = Depends(get_db)):
    """The people with an account, and their computers."""
    devices: dict[int, list] = {}
    for d in db.query(Device).filter(Device.account_id.isnot(None)):
        devices.setdefault(d.account_id, []).append(d)
    out = []
    for a in db.query(Account).order_by(Account.name):
        mine = devices.get(a.id, [])
        seen = [aware(d.last_seen) for d in mine if d.last_seen]
        out.append(
            {
                "id": a.id,
                "name": a.name,
                "email": a.email,
                "created_at": a.created_at,
                "last_login": a.last_login,
                "last_seen": max(seen) if seen else None,
                "disabled": bool(a.disabled_at),
                "reset": not a.password_hash,
                "devices": [
                    {"id": d.id, "name": d.name, "online": console.online(d), "revoked": bool(d.revoked_at)}
                    for d in mine
                ],
            }
        )
    return out


@router.post("/accounts/{account_id}/disable", dependencies=admin)
def disable_account(account_id: int, db: Session = Depends(get_db)):
    """Someone who left: the account can no longer sign in, and its computers stop receiving the settings."""
    a = db.get(Account, account_id) or _not_found()
    a.disabled_at = a.disabled_at or datetime.now(UTC)
    for d in db.query(Device).filter_by(account_id=a.id, revoked_at=None):
        d.revoked_at = datetime.now(UTC)
    db.commit()
    audit(db, "account_disabled", f"{a.name} <{a.email}>")
    return {"ok": True}


@router.post("/accounts/{account_id}/enable", dependencies=admin)
def enable_account(account_id: int, db: Session = Depends(get_db)):
    """The account can sign in again (on each computer, the person signs in again)."""
    a = db.get(Account, account_id) or _not_found()
    a.disabled_at = None
    db.commit()
    audit(db, "account_enabled", f"{a.name} <{a.email}>")
    return {"ok": True}


@router.post("/accounts/{account_id}/reset", dependencies=admin)
def reset_account(account_id: int, db: Session = Depends(get_db)):
    """A forgotten password, or an account created by someone else in that person's name: the password is
    erased and the account's computers are signed out. The person creates the account again from the software,
    with the same e-mail and a new password, and finds it as it was."""
    a = db.get(Account, account_id) or _not_found()
    a.password_hash = ""
    for d in db.query(Device).filter_by(account_id=a.id, revoked_at=None):
        d.revoked_at = datetime.now(UTC)
    db.commit()
    audit(db, "account_reset", f"{a.name} <{a.email}>")
    return {"ok": True}


class DeploymentIn(BaseModel):
    console_url: str = Field(max_length=300)
    domains: list[str] = Field(default_factory=list, max_length=20)


@router.get("/deployment", dependencies=admin)
def read_deployment(request: Request):
    d = console.deployment()
    # The address the administrator uses, unless it is this computer only ("localhost"): then its address on
    # the local network, that the other computers can reach.
    suggested = str(request.base_url).rstrip("/")
    if request.url.hostname in ("localhost", "127.0.0.1"):
        from ..serve import network_names

        ip = next((n for n in network_names() if n[0].isdigit()), None)
        if ip:
            suggested = f"{request.url.scheme}://{ip}:{request.url.port or 80}"
    return d | {"suggested_url": tls.http_url(suggested) if suggested else suggested}


@router.put("/deployment", dependencies=admin)
def update_deployment(body: DeploymentIn, db: Session = Depends(get_db)):
    if not body.console_url.startswith(("http://", "https://")):
        raise HTTPException(400, t("url_scheme"))
    d = console.save_deployment(tls.http_url(body.console_url), body.domains)
    audit(db, "deployment_updated", f"{d['console_url']} {' '.join(d['domains'])}")
    return d


@router.post("/deployment/key", dependencies=admin)
def new_deployment_key(db: Session = Depends(get_db)):
    d = console.regenerate_key()
    audit(db, "deployment_key_renewed")
    return d


@router.get("/deployment/file", dependencies=admin)
def deployment_file():
    """The configuration file distributed with the software (it lets the computers create accounts)."""
    d = console.deployment(with_key=True)
    if not d.get("key") or not d["console_url"]:
        raise HTTPException(400, t("deployment_incomplete"))
    return Response(
        installers.configuration(),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="sourcia-entreprise.json"'},
    )


# --- Installers hosted for the install page ----------------------------------------------------------------


@router.get("/installers", dependencies=admin)
def list_installers():
    code = installers.install_code()
    d = console.deployment()
    return {
        "systems": installers.SYSTEMS,
        "available": installers.available(),
        "install_url": f"{d['console_url']}/install/{code}" if code and d["console_url"] else None,
        "macos_command": install_command(d["console_url"], code)
        if code and d["console_url"] and installers.path_of("macos").exists()
        else None,
    }


@router.put("/installers/{system}", dependencies=admin)
async def upload_installer(system: str, request: Request, db: Session = Depends(get_db)):
    """The software for one system, as a ZIP (written to disk as it arrives: about 100 MB)."""
    if system not in installers.SYSTEMS:
        raise HTTPException(404, t("doc_not_found"))
    partial = installers.partial_path(system)
    size = 0
    with partial.open("wb") as out:
        async for chunk in request.stream():
            size += len(chunk)
            if size > installers.MAX_SIZE:
                out.close()
                partial.unlink(missing_ok=True)
                raise HTTPException(413, t("installer_too_large"))
            out.write(chunk)
    name = unquote(request.headers.get("x-file-name", "")) or f"sourcia-{system}.zip"
    try:
        info = installers.finish(system, name[:200])
    except ValueError as exc:
        raise HTTPException(400, t(str(exc))) from exc
    audit(db, "installer_uploaded", f"{installers.SYSTEMS[system]}: {name}")
    return info


@router.delete("/installers/{system}", dependencies=admin)
def delete_installer(system: str, db: Session = Depends(get_db)):
    if system in installers.SYSTEMS:
        installers.remove(system)
        audit(db, "installer_removed", installers.SYSTEMS[system])
    return {"ok": True}


@router.get("/backups", dependencies=admin)
def list_backups():
    return {"backups": backup.listing(), "keep": backup.KEEP}


@router.post("/backups", dependencies=admin)
def new_backup(db: Session = Depends(get_db)):
    path = backup.create()
    audit(db, "backup_made", path.name)
    return {"backups": backup.listing(), "keep": backup.KEEP}


@router.get("/backups/{name}", dependencies=admin)
def download_backup(name: str):
    path = backup.path_of(name)
    if not path:
        raise HTTPException(404, t("backup_unknown"))
    return FileResponse(path, media_type="application/zip", filename=path.name)
