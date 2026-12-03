"""Company console: settings imposed on the desktop apps, devices, accounts and deployment.

The console is a Sourcia running in server mode (Docker, NAS). Each employee's desktop app is enrolled once
with a code; it then reports its state every few minutes (managed.py) and receives the imposed settings.
Documents never leave the computers: a report holds counts, the AI used, and the statistics of the period
(questions without an answer included, so that the documentation can be completed).
"""

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy.orm import Session

from . import jsonfile, tls
from .config import get_settings
from .models import Account, Device
from .security import aware, decrypt, encrypt

ONLINE_MINUTES = 15  # an app that reported within this delay is shown online (it reports every 5 minutes)
POLICY_FIELDS = ("company_name", "language", "llm_base_url", "llm_model", "embedding_model")


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


# --- Imposed settings ------------------------------------------------------------------------------------


def _policy_file():
    return get_settings().data_dir / "policy.json"


def policy(with_key: bool = False) -> dict:
    """The settings imposed on the apps. `lock`: employees cannot change them. The API key is only given to
    enrolled apps (with_key), never shown back in the console."""
    data = jsonfile.read(_policy_file())
    out = {k: data.get(k, "") for k in POLICY_FIELDS}
    out["enabled"] = bool(data.get("enabled"))
    out["lock"] = bool(data.get("lock"))
    out["updated_at"] = data.get("updated_at")
    out["has_api_key"] = bool(data.get("llm_api_key"))
    if with_key:
        out["llm_api_key"] = decrypt(data["llm_api_key"].encode()).decode() if data.get("llm_api_key") else ""
    return out


def save_policy(values: dict, api_key: str | None) -> dict:
    previous = jsonfile.read(_policy_file())
    data = {k: str(values.get(k, "")).strip() for k in POLICY_FIELDS}
    data["llm_base_url"] = data["llm_base_url"].rstrip("/")
    data["enabled"] = bool(values.get("enabled"))
    data["lock"] = bool(values.get("lock"))
    data["updated_at"] = datetime.now(UTC).isoformat()
    if api_key is None:
        data["llm_api_key"] = previous.get("llm_api_key", "")  # unchanged
    else:
        data["llm_api_key"] = encrypt(api_key.strip().encode()).decode() if api_key.strip() else ""
    jsonfile.write(_policy_file(), data)
    return policy()


# --- Devices ---------------------------------------------------------------------------------------------


def enroll(db: Session, name: str, user: str, platform: str, version: str) -> tuple[Device, str]:
    token = secrets.token_urlsafe(32)
    device = Device(
        name=name.strip()[:120] or "?",
        user=user.strip()[:120],
        platform=platform[:40],
        version=version[:20],
        token_hash=digest(token),
    )
    db.add(device)
    db.commit()
    return device, token


def device_for(db: Session, token: str) -> Device | None:
    return db.query(Device).filter_by(token_hash=digest(token)).first() if token else None


def online(device: Device) -> bool:
    return bool(device.last_seen) and datetime.now(UTC) - aware(device.last_seen) < timedelta(minutes=ONLINE_MINUTES)


# --- Accounts and deployment ------------------------------------------------------------------------------


PASSWORD_MIN = 8
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest_ = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${salt.hex()}${digest_.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, expected = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), dklen=32, n=int(n), r=int(r), p=int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got.hex(), expected)


def _deployment_file():
    return get_settings().data_dir / "deployment.json"


def deployment(with_key: bool = False) -> dict:
    """How the software is distributed: the console address written in the configuration file, the e-mail
    domains allowed to create an account, and the deployment key (shown only in the file)."""
    data = jsonfile.read(_deployment_file())
    out = {
        "console_url": data.get("console_url", ""),
        "domains": data.get("domains", []),
        "has_key": bool(data.get("key")),
        "key_created_at": data.get("key_created_at"),
    }
    if with_key and data.get("key"):
        out["key"] = decrypt(data["key"].encode()).decode()
    return out


def save_deployment(console_url: str, domains: list[str]) -> dict:
    data = jsonfile.read(_deployment_file())
    data["console_url"] = console_url.strip().rstrip("/")
    data["domains"] = sorted({d.strip().lower().lstrip("@") for d in domains if d.strip()})
    if not data.get("key"):
        data |= _new_key()
    jsonfile.write(_deployment_file(), data)
    return deployment()


def _new_key() -> dict:
    return {
        "key": encrypt(secrets.token_urlsafe(24).encode()).decode(),
        "key_created_at": datetime.now(UTC).isoformat(),
    }


def regenerate_key() -> dict:
    """A new key: configuration files already distributed can no longer create accounts (signing in still works)."""
    data = jsonfile.read(_deployment_file())
    jsonfile.write(_deployment_file(), data | _new_key())
    return deployment()


def addresses() -> list[str]:
    """Every address the apps may reach the console at: the one set on the Deployment page, then this computer's
    name on the local network (name.local, which follows it when its IP address changes) and its current IP
    address, on the same port. An app that loses the first tries the others and keeps the one that answers;
    each report gives it the list again. Over HTTPS when the console has it."""
    url = deployment()["console_url"]
    if not url:
        return []
    out = [url]
    if not Path("/.dockerenv").exists():  # in a container, these are the container's, not the computer's
        from .serve import network_names

        parts = urlsplit(url)
        for name in network_names():
            if name.endswith(".local") or name[0].isdigit():
                out.append(urlunsplit((parts.scheme, f"{name}:{parts.port}" if parts.port else name, "", "", "")))
    if tls.enabled():
        out = [tls.https_url(u) for u in out]
    return list(dict.fromkeys(out))


def key_ok(key: str) -> bool:
    expected = deployment(with_key=True).get("key")
    return bool(expected) and hmac.compare_digest(key or "", expected)


EMAIL = re.compile(r"^[^@\s]+@([^@\s]+\.[^@\s]+)$")


def email_allowed(email: str) -> bool:
    m = EMAIL.match(email)
    domains = deployment()["domains"]
    return bool(m) and (not domains or m.group(1).lower() in domains)


def account_for(db: Session, email: str) -> Account | None:
    return db.query(Account).filter_by(email=email.strip().lower()).first()
