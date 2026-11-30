import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import SessionLocal, init_db
from .ingest import worker
from .config import get_settings
from .routers import auth, chat, desktop, documents, settings, stats, users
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
log = logging.getLogger("docpme")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings.apply_saved_settings()
    with SessionLocal() as db:
        index.load(db)
    log.info("Index chargé : %d passages", index.size)
    worker.start()
    yield
    worker.stop()


app = FastAPI(title="DocPME", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def protect(request: Request, call_next):
    # Protection CSRF : les requêtes qui modifient des données doivent venir de l'interface.
    # Logiciel de bureau : on n'accepte que les requêtes adressées à 127.0.0.1 (anti « DNS rebinding »).
    if get_settings().desktop and request.headers.get("host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Requête refusée."}, status_code=403)
    if (
        request.url.path.startswith("/api/")
        and request.method not in ("GET", "HEAD", "OPTIONS")
        and request.headers.get("x-requested-with") != "docpme"
    ):
        return JSONResponse({"detail": "Requête refusée."}, status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    msg = str(first.get("msg", "")).removeprefix("Value error, ")
    return JSONResponse({"detail": msg or "Vérifiez les informations saisies."}, status_code=422)


for r in (desktop.router, settings.router, auth.router, users.router, documents.router, chat.router, stats.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True, "passages": index.size}


if (STATIC_DIR / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        target = (STATIC_DIR / path).resolve()
        if path and target.is_file() and STATIC_DIR in target.parents:
            return FileResponse(target)
        return FileResponse(STATIC_DIR / "index.html")
