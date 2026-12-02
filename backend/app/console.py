"""Company console: settings imposed on the enrolled desktop apps, enrollment codes, devices.

The console is a Sourcia running in server mode (Docker, NAS). Each employee's desktop app is enrolled once
with a code; it then reports its state every few minutes (managed.py) and receives the imposed settings.
Documents never leave the computers: a report holds counts, the AI used, and the statistics of the period
(questions without an answer included, so that the documentation can be completed).
"""

import hashlib
import hmac
import json
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from .config import get_settings
from .models import Account, Device, EnrollmentCode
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
    try:
        data = json.loads(_policy_file().read_text())
    except (OSError, ValueError):
        data = {}
    out = {k: data.get(k, "") for k in POLICY_FIELDS}
    out["enabled"] = bool(data.get("enabled"))
    out["lock"] = bool(data.get("lock"))
    out["updated_at"] = data.get("updated_at")
    out["has_api_key"] = bool(data.get("llm_api_key"))
    if with_key:
        out["llm_api_key"] = decrypt(data["llm_api_key"].encode()).decode() if data.get("llm_api_key") else ""
    return out


def save_policy(values: dict, api_key: str | None) -> dict:
    try:
        previous = json.loads(_policy_file().read_text())
    except (OSError, ValueError):
        previous = {}
    data = {k: str(values.get(k, "")).strip() for k in POLICY_FIELDS}
    data["llm_base_url"] = data["llm_base_url"].rstrip("/")
    data["enabled"] = bool(values.get("enabled"))
    data["lock"] = bool(values.get("lock"))
    data["updated_at"] = datetime.now(UTC).isoformat()
    if api_key is None:
        data["llm_api_key"] = previous.get("llm_api_key", "")  # unchanged
    else:
        data["llm_api_key"] = encrypt(api_key.strip().encode()).decode() if api_key.strip() else ""
    path = _policy_file()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    path.chmod(0o600)
    return policy()


# --- Enrollment codes ------------------------------------------------------------------------------------


def new_code(db: Session, label: str, days: int) -> str:
    """A code to give to employees, valid `days` days for any number of apps. Shown once."""
    code = "-".join(secrets.token_hex(2).upper() for _ in range(3))  # e.g. 4F2A-9C1B-07DE
    db.add(
        EnrollmentCode(
            code_hash=digest(code),
            hint=code[-4:],
            label=label.strip()[:120],
            expires_at=datetime.now(UTC) + timedelta(days=days),
        )
    )
    db.commit()
    return code


def use_code(db: Session, code: str) -> EnrollmentCode | None:
    entry = db.query(EnrollmentCode).filter_by(code_hash=digest(code.strip().upper())).first()
    if not entry or entry.revoked or aware(entry.expires_at) < datetime.now(UTC):
        return None
    entry.uses += 1
    return entry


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
    try:
        data = json.loads(_deployment_file().read_text())
    except (OSError, ValueError):
        data = {}
    out = {
        "console_url": data.get("console_url", ""),
        "domains": data.get("domains", []),
        "has_key": bool(data.get("key")),
        "key_created_at": data.get("key_created_at"),
    }
    if with_key and data.get("key"):
        out["key"] = decrypt(data["key"].encode()).decode()
    return out


def _save_deployment(data: dict) -> None:
    path = _deployment_file()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    path.chmod(0o600)


def save_deployment(console_url: str, domains: list[str]) -> dict:
    try:
        data = json.loads(_deployment_file().read_text())
    except (OSError, ValueError):
        data = {}
    data["console_url"] = console_url.strip().rstrip("/")
    data["domains"] = sorted({d.strip().lower().lstrip("@") for d in domains if d.strip()})
    if not data.get("key"):
        data |= _new_key()
    _save_deployment(data)
    return deployment()


def _new_key() -> dict:
    return {
        "key": encrypt(secrets.token_urlsafe(24).encode()).decode(),
        "key_created_at": datetime.now(UTC).isoformat(),
    }


def regenerate_key() -> dict:
    """A new key: configuration files already distributed can no longer create accounts (signing in still works)."""
    try:
        data = json.loads(_deployment_file().read_text())
    except (OSError, ValueError):
        data = {}
    _save_deployment(data | _new_key())
    return deployment()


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
