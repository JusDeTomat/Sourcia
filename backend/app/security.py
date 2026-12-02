"""Window access (launch token -> session cookie), file encryption, audit log."""

import hmac
import secrets
from datetime import UTC, datetime

from cryptography.fernet import Fernet
from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from .config import get_settings
from .i18n import t
from .models import AuditLog

COOKIE_NAME = "sourcia_session"
_fernet = Fernet(get_settings().encryption_key.encode())


def _session_id() -> str:
    s = get_settings()
    if s.server and s.desktop_token:
        # A server keeps its sessions across restarts (new image, NAS reboot) until its access token changes.
        return hmac.new(s.encryption_key.encode(), b"session:" + s.desktop_token.encode(), "sha256").hexdigest()
    return secrets.token_urlsafe(32)  # desktop: valid while the app is running


SESSION_ID = _session_id()

# Company console (server mode): a separate link, for the administrator only.
ADMIN_COOKIE = "sourcia_admin"


def admin_session() -> str:
    s = get_settings()
    if not (s.server and s.admin_token):
        return ""
    return hmac.new(s.encryption_key.encode(), b"admin:" + s.admin_token.encode(), "sha256").hexdigest()


def check_admin_token(token: str) -> bool:
    expected = get_settings().admin_token
    return bool(expected) and get_settings().server and hmac.compare_digest(token, expected)


def is_admin(request: Request) -> bool:
    expected = admin_session()
    return bool(expected) and hmac.compare_digest(request.cookies.get(ADMIN_COOKIE, ""), expected)


def require_admin(request: Request) -> None:
    if not is_admin(request):
        raise HTTPException(403, t("admin_only"))


def aware(dt: datetime) -> datetime:
    """SQLite returns naive datetimes: treat them as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def check_launch_token(token: str) -> bool:
    expected = get_settings().desktop_token
    return bool(expected) and hmac.compare_digest(token, expected)


def require_session(request: Request) -> None:
    if not hmac.compare_digest(request.cookies.get(COOKIE_NAME, ""), SESSION_ID):
        raise HTTPException(401, t("session_expired"))


def encrypt(data: bytes) -> bytes:
    return _fernet.encrypt(data)


def decrypt(data: bytes) -> bytes:
    return _fernet.decrypt(data)


def audit(db: Session, action: str, detail: str = "") -> None:
    db.add(AuditLog(action=action, detail=detail[:2000]))
    db.commit()
