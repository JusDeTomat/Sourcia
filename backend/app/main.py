import json
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import managed, remote, sync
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


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings.apply_saved_settings()
    # A large library takes a few seconds to load: the window opens meanwhile, only search waits.
    threading.Thread(target=_load_and_start, name="sourcia-start", daemon=True).start()
    yield
    managed.stop()
    remote.stop()
    sync.stop()
    worker.stop()


app = FastAPI(title="Sourcia", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


# What the address on the internet answers (console started with --public): the install page, the employees'
# apps and the console. The shared space of the server, its documents, stays on the company network.
PUBLIC_PATHS = ("/api/fleet/", "/api/admin/", "/api/health")
PUBLIC_API = {"/api/app"}  # read by the console's page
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
    # Only the addresses of this computer (against DNS rebinding)…
    if host not in s.hosts:
        return _refused()
    # …and on the internet, only the services the console offers there.
    if host == s.public_host and path.startswith("/api/") and not (path.startswith(PUBLIC_PATHS) or path in PUBLIC_API):
        return _refused(404)
    # A header only the interface sets, on every change (against CSRF).
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "sourcia":
        return _refused()
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_BODY and not path.startswith(LARGE_BODIES):
        return _refused(413, "too_large")
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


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
