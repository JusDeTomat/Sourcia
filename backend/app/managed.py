"""A desktop app managed by the company console (console.py on the server side).

Enrolled once with the console's address and a code, the app reports its state every few minutes and
applies the settings the administrator imposes (AI service, language, company name), locked if asked.
What is sent: the computer's name, the app's version, document counts, the AI used, and the statistics
of the last 30 days (number of questions, answer rate, questions without an answer, most cited documents).
The documents themselves never leave the computer.
"""

import contextlib
import hashlib
import hmac
import json
import logging
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from datetime import UTC, datetime
from pathlib import Path

import httpx

from . import __version__, jsonfile, tls
from .config import get_settings
from .db import SessionLocal
from .i18n import t
from .models import Document, Folder
from .security import decrypt, encrypt

log = logging.getLogger("sourcia.managed")
REPORT_INTERVAL = 5 * 60  # seconds
HEADERS = {"X-Requested-With": "sourcia"}


class ManagedError(Exception):
    pass


def _file():
    return get_settings().data_dir / "managed.json"


def state() -> dict | None:
    """None when the app is not managed. The device token is stored encrypted."""
    return jsonfile.read(_file()) or None


def _save(data: dict) -> None:
    jsonfile.write(_file(), data)


def _update(**fields) -> None:
    data = state()
    if data is not None:
        _save(data | fields)


def locked() -> bool:
    """The administrator locked the settings: the employee cannot change them."""
    data = state()
    return bool(data and not data.get("revoked") and (data.get("policy") or {}).get("lock"))


def public_state() -> dict:
    data = state()
    if not data:
        p = provisioning()
        # A company computer not signed in yet: the account screen shows the company and its domains.
        company = (
            {"company": p.get("company", ""), "console": p["console"], "domains": p.get("domains", [])} if p else None
        )
        return {"managed": False, "provisioning": company}
    policy = data.get("policy") or {}
    return {
        "managed": True,
        "console": data["console"],
        "user": data.get("user", ""),
        "enrolled_at": data.get("enrolled_at"),
        "last_report": data.get("last_report"),
        "last_error": data.get("last_error"),
        "revoked": bool(data.get("revoked")),
        "locked": locked(),
        "account": data.get("account"),
        "update": {"version": data["update"]["version"]} if data.get("update") else None,
        "policy": {
            k: policy.get(k, "") for k in ("company_name", "language", "llm_base_url", "llm_model", "embedding_model")
        }
        if policy
        else None,
    }


def _token(data: dict) -> str:
    return decrypt(data["token"].encode()).decode()


def _url(console: str, path: str) -> str:
    return console.rstrip("/") + path


def _post(where: dict, path: str, **kwargs) -> httpx.Response:
    """A call to the console (`where`: its address and, over HTTPS, its certificate, the only one trusted).
    When the console no longer answers at that address (its computer got another IP address), its other
    addresses are tried; the one that answers replaces the first in `where`."""
    certificate = where.get("certificate")
    verify = tls.context(certificate) if certificate else True
    try:
        return httpx.post(_url(where["console"], path), verify=verify, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        others = [a for a in where.get("addresses") or [] if a != where["console"]]
        if not others:
            raise
        error = None
    for other in others:
        try:
            r = httpx.post(_url(other, path), verify=verify, **kwargs | {"timeout": httpx.Timeout(20, connect=3)})
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            error = exc
            continue
        log.info("The company console now answers at %s", other)
        where["console"] = other
        return r
    raise error


def _detail(r: httpx.Response) -> str:
    try:
        return str(r.json().get("detail") or "")
    except ValueError:
        return ""


# --- Company configuration file: accounts ----------------------------------------------------------------

PROVISIONING = "sourcia-entreprise.json"


def _provisioning_places() -> list[Path]:
    """Where the configuration file distributed by the IT department may be: given by the user (copied into
    the data folder), next to the app, or in the system folder a fleet management tool (MDM) writes to."""
    places = [get_settings().data_dir / PROVISIONING]
    if os.environ.get("SOURCIA_COMPANY_FILE"):
        places.insert(0, Path(os.environ["SOURCIA_COMPANY_FILE"]))
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        places += [exe.parent / PROVISIONING]
        if sys.platform == "darwin" and len(exe.parents) > 3:
            app = exe.parents[2]  # Sourcia.app
            places += [app / "Contents" / "Resources" / PROVISIONING, app.parent / PROVISIONING]
    # Downloaded from the install page and unzipped: the file may stay in Downloads when the app is moved.
    places += [Path.home() / "Downloads" / PROVISIONING, Path.home() / "Desktop" / PROVISIONING]
    if sys.platform == "darwin":
        places.append(Path("/Library/Application Support/Sourcia") / PROVISIONING)
    elif os.name == "nt":
        places.append(Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Sourcia" / PROVISIONING)
    else:
        places.append(Path("/etc/sourcia") / PROVISIONING)
    return places


def _valid(data: object) -> bool:
    return isinstance(data, dict) and data.get("sourcia") == 1 and bool(data.get("console")) and bool(data.get("key"))


def provisioning() -> dict | None:
    """The company configuration of this computer, if any: {company, console, key, domains}."""
    for place in _provisioning_places():
        data = jsonfile.read(place, encoding="utf-8-sig")  # utf-8-sig: a file saved by Windows Notepad
        if _valid(data):
            kept = get_settings().data_dir / PROVISIONING
            if place != kept and not kept.exists():
                # Kept with the app's data: the app can be moved and the downloaded file deleted.
                jsonfile.write(kept, data)
            return data
    return None


def import_provisioning(content: str) -> dict:
    """A configuration file opened by the user: kept in the data folder."""
    try:
        data = json.loads(content)
    except ValueError as exc:
        raise ManagedError(t("provisioning_invalid")) from exc
    if not _valid(data):
        raise ManagedError(t("provisioning_invalid"))
    jsonfile.write(get_settings().data_dir / PROVISIONING, data)
    return data


def _device() -> dict:
    return {
        "name": socket.gethostname().removesuffix(".local"),
        "platform": f"{platform.system()} {platform.release()}",
        "version": __version__,
    }


def _account_call(path: str, body: dict) -> dict:
    p = provisioning()
    if not p:
        raise ManagedError(t("provisioning_invalid"))
    if state():
        raise ManagedError(t("already_managed"))
    try:
        r = _post(p, path, headers=HEADERS, json=body | {"device": _device()}, timeout=20)
    except httpx.HTTPError as exc:
        raise ManagedError(t("console_unreachable", url=p["console"])) from exc
    if r.status_code != 200:
        raise ManagedError(_detail(r) or t("console_refused", code=r.status_code))
    answer = r.json()
    _save(
        {
            "console": p["console"].rstrip("/"),
            "addresses": p.get("addresses") or [],
            "certificate": p.get("certificate"),
            "device_id": answer["device_id"],
            "token": encrypt(answer["token"].encode()).decode(),
            "user": answer["account"]["name"],
            "account": answer["account"],
            "enrolled_at": datetime.now(UTC).isoformat(),
            "last_report": None,
            "last_error": None,
            "revoked": False,
            "policy": None,
        }
    )
    _apply(answer)
    trigger()
    return public_state()


def signup(name: str, email: str, password: str) -> dict:
    p = provisioning() or {}
    return _account_call(
        "/api/fleet/signup", {"key": p.get("key", ""), "name": name, "email": email, "password": password}
    )


def login(email: str, password: str) -> dict:
    return _account_call("/api/fleet/login", {"email": email, "password": password})


def _report_body() -> dict:
    from .routers.stats import stats

    s = get_settings()
    with SessionLocal() as db:
        st = stats(days=30, db=db)
        counts = {
            "all": db.query(Document).count(),
            "ready": db.query(Document).filter_by(status="ready").count(),
            "error": db.query(Document).filter_by(status="error").count(),
        }
        folders = db.query(Folder).count()
    rated = st["rated"]
    return {
        "version": __version__,
        "platform": f"{platform.system()} {platform.release()}",
        "documents": counts | {"folders": folders},
        "ai": {
            "model": s.llm_model if s.llm_enabled else "",
            "embedding": s.embedding_model if s.embeddings_enabled else "",
        },
        "stats": {
            "questions": st["questions"],
            "answered": round((st["answered_rate"] or 0) * st["questions"]),
            "rated": rated,
            "useful": round((st["satisfaction"] or 0) * rated),
            "unanswered": [
                {"question": u["question"], "date": str(u["date"]), "reason": u["reason"]}
                for u in st["unanswered"][:30]
            ],
            "top_documents": [{"name": d["name"], "count": d["count"]} for d in st["top_documents"]],
            "timeline": st["timeline"],  # questions per day
            "p95_latency_ms": st["p95_latency_ms"],
        },
        "errors": [t("documents_unreadable", count=counts["error"])] if counts["error"] else [],
        "policy_updated_at": ((state() or {}).get("policy") or {}).get("updated_at"),
    }


def report() -> dict:
    """Sends the state, applies the answer. Returns the public state."""
    data = state()
    if not data or data.get("revoked"):
        return public_state()
    try:
        r = _post(
            data,
            "/api/fleet/report",
            headers=HEADERS | {"Authorization": f"Bearer {_token(data)}"},
            json=_report_body(),
            timeout=20,
        )
        if data["console"] != (state() or {}).get("console"):
            _update(console=data["console"])  # reached at another of its addresses
        if r.status_code == 401:
            raise ManagedError(t("device_unknown"))
        if r.status_code != 200:
            raise ManagedError(_detail(r) or t("console_refused", code=r.status_code))
        _apply(r.json())
        _update(last_report=datetime.now(UTC).isoformat(), last_error=None)
    except (httpx.HTTPError, ManagedError) as exc:
        message = str(exc) if isinstance(exc, ManagedError) else t("console_unreachable", url=data["console"])
        _update(last_error=message)
        log.warning("Report to the console failed: %s", message)
    return public_state()


def _apply(answer: dict) -> None:
    """Applies the console's answer: revocation, or the imposed settings."""
    if answer.get("revoked"):
        if (state() or {}).get("key_imposed"):
            # The API key came from the company: a revoked computer must not keep it.
            from .routers.settings import forget_api_key

            forget_api_key()
        _update(revoked=True, policy=None, key_imposed=False)
        log.warning("Access revoked by the company console")
        return
    _update(update=answer.get("update"))
    if answer.get("addresses"):
        _update(addresses=answer["addresses"])
    moved = answer.get("console_https")
    if moved and not (state() or {}).get("certificate"):
        # The console now speaks HTTPS: this app goes on there, trusting the console's certificate only.
        _update(console=moved["url"], certificate=moved["certificate"])
        log.info("The company console is now reached over HTTPS")
    policy = answer.get("policy")
    previous = (state() or {}).get("policy") or {}
    stored = dict(policy or {})
    stored.pop("llm_api_key", None)  # kept in the settings (encrypted), not here
    _update(policy=stored or None)
    if policy and policy.get("updated_at") != previous.get("updated_at"):
        from .routers.settings import apply_policy

        apply_policy(policy)
        if policy.get("llm_api_key") and policy.get("llm_base_url"):
            _update(key_imposed=True)
        log.info("Company settings applied")


# Replaces the app with the one in the checked ZIP, once the app has closed, then opens it again.
# Arguments: the ZIP, the app to replace, the process to wait for.
REPLACE_APP = """set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
ditto -x -k "$1" "$tmp/unzipped"
app=$(find "$tmp/unzipped" -maxdepth 2 -name '*.app' -type d | head -n 1)
[ -n "$app" ]
osascript -e 'quit app "Sourcia"' 2>/dev/null || true
n=0
while kill -0 "$3" 2>/dev/null && [ $n -lt 60 ]; do sleep 0.5; n=$((n + 1)); done
kill "$3" 2>/dev/null || true
rm -rf "$2"
ditto "$app" "$2"
xattr -dr com.apple.quarantine "$2" 2>/dev/null || true
rm -f "$1"
open "$2"
"""


def _current_app() -> Path:
    """The Sourcia.app this program runs from (in development: the one in Applications)."""
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False) and len(exe.parents) > 2 and exe.parents[2].suffix == ".app":
        return exe.parents[2]
    return Path("/Applications/Sourcia.app")


def _download_update(data: dict, target: Path) -> str:
    """The installer offered by the console, written to `target`; returns its SHA-256. Over HTTPS the console's
    certificate is the only one trusted."""
    certificate = data.get("certificate")
    digest = hashlib.sha256()
    with (
        httpx.stream(
            "GET",
            _url(data["console"], "/api/fleet/installer"),
            headers=HEADERS | {"Authorization": f"Bearer {_token(data)}"},
            verify=tls.context(certificate) if certificate else True,
            timeout=60,
        ) as r,
        target.open("wb") as f,
    ):
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            digest.update(chunk)
            f.write(chunk)
    return digest.hexdigest()


def install_update() -> str:
    """Installs the newer version the console offers, once its download matches the fingerprint the console
    gave. macOS: the app closes, is replaced, then opens again: "installing". Elsewhere a running program cannot
    replace itself: the ZIP goes to Downloads and that folder opens: "downloaded"."""
    data = state() or {}
    update = data.get("update")
    if not update or not update.get("sha256") or data.get("revoked"):
        raise ManagedError(t("update_unavailable"))
    folder = get_settings().data_dir / "update"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(mode=0o700)
    archive = folder / "Sourcia.zip"
    try:
        digest = _download_update(data, archive)
    except (httpx.HTTPError, OSError) as e:
        log.warning("Update download failed: %s", e)
        raise ManagedError(t("update_failed")) from e
    if not hmac.compare_digest(digest, update["sha256"]):
        archive.unlink()
        log.warning("Update refused: its fingerprint does not match the console's")
        raise ManagedError(t("update_corrupt"))
    if sys.platform == "darwin":
        # In its own session: the script goes on once this app has closed.
        subprocess.Popen(
            ["/bin/sh", "-c", REPLACE_APP, "sourcia-update", str(archive), str(_current_app()), str(os.getpid())],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return "installing"
    downloads = Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    target = downloads / f"Sourcia-{update['version']}.zip"
    shutil.move(archive, target)
    webbrowser.open(target.parent.as_uri())
    return "downloaded"


def leave() -> None:
    """Stops the management (the console is told; the local settings stay as they are)."""
    data = state()
    if not data:
        return
    if not data.get("revoked"):
        with contextlib.suppress(httpx.HTTPError):  # the console may be unreachable: leave anyway
            _post(
                data,
                "/api/fleet/leave",
                headers=HEADERS | {"Authorization": f"Bearer {_token(data)}"},
                timeout=10,
            )
    _file().unlink(missing_ok=True)


_wake = threading.Event()
_stop = threading.Event()


def trigger() -> None:
    _wake.set()


def _loop() -> None:
    while not _stop.is_set():
        if state():
            try:
                report()
            except Exception:
                log.exception("Report to the console failed")
        _wake.wait(timeout=REPORT_INTERVAL)
        _wake.clear()


def start() -> None:
    if get_settings().server:
        return  # a server is the console, not a managed app
    _stop.clear()
    threading.Thread(target=_loop, name="sourcia-managed", daemon=True).start()


def stop() -> None:
    _stop.set()
    _wake.set()
