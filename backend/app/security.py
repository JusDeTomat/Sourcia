"""Window access (launch token -> session cookie), limits on guessing, file encryption, audit log."""

import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime

from cryptography.fernet import Fernet
from fastapi import HTTPException, Request, Response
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


def set_session_cookie(request: Request, response: Response, name: str, value: str) -> None:
    """A cookie the page's scripts cannot read, sent only to this site, and only over HTTPS when the site is."""
    secure = request.url.scheme == "https"
    response.set_cookie(name, value, httponly=True, samesite="strict", secure=secure, path="/")


class Guesses:
    """Limits the wrong attempts (links, passwords, codes, keys) of an address: after MAX of them within
    WINDOW seconds, the next ones are refused until the oldest expires. Each wrong attempt also waits a
    second, which slows down guessing even below the limit."""

    MAX = 10
    WINDOW = 15 * 60
    DELAY = 1.0

    def __init__(self) -> None:
        self._failures: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, who: str) -> deque:
        failures = self._failures[who]
        while failures and failures[0] < time.monotonic() - self.WINDOW:
            failures.popleft()
        return failures

    def check(self, request: Request) -> None:
        """Before checking a secret: refuses an address that already failed too often."""
        with self._lock:
            if len(self._recent(_client(request))) >= self.MAX:
                raise HTTPException(429, t("too_many_attempts"))

    def failed(self, request: Request) -> None:
        with self._lock:
            self._recent(_client(request)).append(time.monotonic())
        time.sleep(self.DELAY)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


guesses = Guesses()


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
