import json
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import backup, managed, remote, sync, tls
from .config import get_settings
from .db import SessionLocal, init_db
from .i18n import t
from .ingest import worker
from .routers import admin, chat, documents, fleet, folders, install, preview, search, settings, stats, system
from .routers import managed as managed_router
from .routers import remote as remote_router
from .search import index


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"t": self.formatTime(record), "lvl": record.levelname, "log": record.name, "msg": record.getMessage()}
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)


_handler = logging.StreamHandler()
_handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[_handler])
log = logging.getLogger("sourcia")

# Resolved: in the macOS app this folder is reached through a symbolic link (Frameworks/static -> Resources/static).
STATIC_DIR = (Path(__file__).resolve().parent.parent / "static").resolve()


def _load_and_start() -> None:
    with SessionLocal() as db:
        index.load(db)
    log.info("Index loaded: %d passages", index.size)
    worker.start()
    sync.start()
    remote.start()
    managed.start()
    backup.start()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings.apply_saved_settings()
    # A large library takes a few seconds to load: the window opens meanwhile, only search waits.
    threading.Thread(target=_load_and_start, name="sourcia-start", daemon=True).start()
    yield
    backup.stop()
    managed.stop()
    remote.stop()
    sync.stop()
    worker.stop()


app = FastAPI(title="Sourcia", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


# With HTTPS (a console started with --https-port), plain HTTP only serves the install pages and the apps
# configured before HTTPS (told then to move); everything else goes to HTTPS.
PLAIN_HTTP_PATHS = ("/install/", "/api/fleet/", "/api/health")
MAX_BODY = 2 * 1024 * 1024  # bytes: larger requests are only uploads (documents, installers), sent in parts
LARGE_BODIES = ("/api/documents/upload", "/api/admin/installers/")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",  # never shown inside another site's page (clickjacking)
    "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
}


def _refused(status: int = 403, key: str = "request_refused") -> JSONResponse:
    return JSONResponse({"detail": t(key)}, status_code=status)


@app.middleware("http")
async def protect(request: Request, call_next):
    s = get_settings()
    host = request.headers.get("host", "").rsplit(":", 1)[0].strip("[]").lower()
    path = request.url.path
    # Only the addresses of this computer (against DNS rebinding).
    if host not in s.hosts:
        return _refused()
    if request.url.scheme == "http" and tls.enabled() and not path.startswith(PLAIN_HTTP_PATHS):
        if request.method != "GET":
            return _refused()
        query = f"?{request.url.query}" if request.url.query else ""
        name = f"[{host}]" if ":" in host else host
        return RedirectResponse(f"https://{name}:{s.https_port}{path}{query}", status_code=307)
    # A header only the interface sets, on every change (against CSRF).
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "sourcia":
        return _refused()
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


class BodyLimit:
    """Refuses a request body over MAX_BODY, counting the bytes that really arrive: a request sent in parts
    (chunked) has no Content-Length and would otherwise be read into memory whatever its size."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["path"].startswith(LARGE_BODIES):
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > MAX_BODY:
            return await _refused(413, "too_large")(scope, receive, send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return  # the client left
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                return await _refused(413, "too_large")(scope, receive, send)
            chunks.append(message.get("body", b""))
            if not message.get("more_body"):
                break
        body, given = b"".join(chunks), False

        async def replay():
            nonlocal given
            if given:
                return await receive()
            given = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(BodyLimit)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    msg = str(first.get("msg", "")).removeprefix("Value error, ")
    return JSONResponse({"detail": msg or t("check_input")}, status_code=422)


for r in (
    system.router,
    settings.router,
    folders.router,
    documents.router,
    preview.router,
    search.router,
    chat.router,
    stats.router,
    remote_router.router,
    admin.router,
    install.router,
    fleet.router,
    managed_router.router,
):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True, "ready": index.ready, "passages": index.size}


if (STATIC_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    """The interface (built into backend/static): its files, and index.html for every other address."""
    target = (STATIC_DIR / path).resolve()
    if path and target.is_file() and STATIC_DIR in target.parents:
        return FileResponse(target)
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(404, t("interface_missing"))
    return FileResponse(index_file)
