"""Settings edited from the interface (company name, language, AI service).

Stored in data_dir/settings.json, with the API key encrypted.
"""

import contextlib
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import jsonfile, managed
from ..config import Settings, get_settings
from ..db import get_db
from ..i18n import t
from ..ingest import worker
from ..models import Document
from ..security import audit, decrypt, encrypt, require_session

router = APIRouter(prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_session)])

EDITABLE = ("company_name", "language", "llm_base_url", "llm_model", "embedding_model", "onboarded", "welcome_again")


def _file(s: Settings):
    return s.data_dir / "settings.json"


def apply_saved_settings() -> None:
    """Applies the settings saved from the interface at startup."""
    s = get_settings()
    data = jsonfile.read(_file(s))
    for key in EDITABLE:
        if key in data:
            setattr(s, key, data[key])
    if data.get("llm_api_key"):
        # A key encrypted with another data folder's key cannot be read: it has to be entered again.
        with contextlib.suppress(Exception):
            s.llm_api_key = decrypt(data["llm_api_key"].encode()).decode()


def _save(s: Settings) -> None:
    data = {key: getattr(s, key) for key in EDITABLE}
    data["llm_api_key"] = encrypt(s.llm_api_key.encode()).decode() if s.llm_api_key else ""
    jsonfile.write(_file(s), data)


def _out(s: Settings) -> dict:
    return {
        "company_name": s.company_name,
        "language": s.language,
        "llm_base_url": s.llm_base_url,
        "llm_model": s.llm_model,
        "embedding_model": s.embedding_model,
        "has_api_key": bool(s.llm_api_key),
        "llm_enabled": s.llm_enabled,
        "locked": managed.locked(),  # imposed by the company console
    }


@router.get("")
def read():
    return _out(get_settings())


class SettingsIn(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)
    language: Literal["en", "fr"] = "en"
    llm_base_url: str = Field(default="", max_length=300)
    llm_model: str = Field(default="", max_length=120)
    embedding_model: str = Field(default="", max_length=120)
    llm_api_key: str | None = Field(default=None, max_length=500)  # None = unchanged


@router.put("")
def update(body: SettingsIn, db: Session = Depends(get_db)):
    s = get_settings()
    if managed.locked():
        imposed = (s.company_name, s.language, s.llm_base_url, s.llm_model, s.embedding_model)
        asked = (
            body.company_name.strip(),
            body.language,
            body.llm_base_url.strip().rstrip("/"),
            body.llm_model.strip(),
            body.embedding_model.strip() if body.llm_base_url.strip() else "",
        )
        if asked != imposed or body.llm_api_key is not None:
            raise HTTPException(403, t("settings_locked"))
    url = body.llm_base_url.strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        raise HTTPException(400, t("url_scheme"))
    previous_embedding = (s.llm_base_url, s.embedding_model) if s.embeddings_enabled else None
    if url != s.llm_base_url and body.llm_api_key is None:
        # A key is only sent to the service it was given for: another address (another provider, or a server
        # set up to collect it, such as with the company's key) needs its own.
        s.llm_api_key = ""

    s.company_name = body.company_name.strip()
    s.language = body.language
    s.llm_base_url = url
    s.llm_model = body.llm_model.strip()
    s.embedding_model = body.embedding_model.strip() if url else ""
    if body.llm_api_key is not None:
        s.llm_api_key = body.llm_api_key.strip()
    _save(s)

    reindex = _after_change(db, previous_embedding)
    audit(db, "settings_updated", f"llm={url} model={s.llm_model} emb={s.embedding_model}")
    return _out(s) | {"reindexing": reindex}


def apply_policy(policy: dict) -> None:
    """Settings imposed by the company console (managed.py). An empty field is not imposed."""
    from ..db import SessionLocal

    s = get_settings()
    previous_embedding = (s.llm_base_url, s.embedding_model) if s.embeddings_enabled else None
    for key in ("company_name", "language", "llm_base_url", "llm_model", "embedding_model"):
        if policy.get(key):
            setattr(s, key, policy[key])
    if policy.get("llm_base_url") and not policy.get("embedding_model"):
        s.embedding_model = ""
    if policy.get("llm_api_key") is not None and policy.get("llm_base_url"):
        s.llm_api_key = policy["llm_api_key"]
    _save(s)
    with SessionLocal() as db:
        _after_change(db, previous_embedding)
        audit(db, "settings_imposed", f"llm={s.llm_base_url} model={s.llm_model} emb={s.embedding_model}")


def forget_api_key() -> None:
    s = get_settings()
    s.llm_api_key = ""
    _save(s)


def _after_change(db: Session, previous_embedding: tuple | None) -> bool:
    """Vectors depend on the embedding model: reindex when it changes. Returns whether it reindexes."""
    s = get_settings()
    current_embedding = (s.llm_base_url, s.embedding_model) if s.embeddings_enabled else None
    reindex = previous_embedding != current_embedding
    if reindex:
        db.query(Document).update({"status": "pending", "error": None})
        db.commit()
        worker.notify()
    else:
        # Documents that failed while the service was unreachable get another chance, and passages
        # indexed without vectors are completed.
        db.query(Document).filter_by(status="error").update({"status": "pending", "error": None})
        db.commit()
        worker.resume_backfill()
    return reindex


class OnboardingIn(BaseModel):
    done: bool = True


@router.post("/onboarding")
def onboarding(body: OnboardingIn):
    """The welcome assistant was completed or skipped (False shows it again)."""
    s = get_settings()
    s.onboarded = body.done
    s.welcome_again = not body.done
    _save(s)
    return {"onboarded": s.onboarded}


# Ollama answers on the computer, or on the host when Sourcia runs in Docker.
OLLAMA_HOSTS = ("localhost", "127.0.0.1", "host.docker.internal")
# Preferred models, best first: answers in French and English that follow the sources, on 16 GB of memory.
CHAT_MODELS = ("qwen2.5:7b", "qwen2.5", "qwen3:8b", "mistral-nemo", "llama3.1:8b", "mistral", "gemma2:9b", "llama3.2")
EMBEDDING_MODELS = ("bge-m3", "nomic-embed-text", "mxbai-embed-large", "snowflake-arctic-embed")


def _pick(installed: list[str], preferred: tuple[str, ...]) -> str | None:
    for name in preferred:
        for model in installed:
            if model == name or model == f"{name}:latest" or (":" not in name and model.startswith(f"{name}:")):
                return model
    return None


@router.get("/ollama")
async def ollama():
    """Whether Ollama runs here, its models, and the ones Sourcia would use."""
    hosts = ("host.docker.internal",) if get_settings().server else ("127.0.0.1",)
    for host in hosts:
        try:
            async with httpx.AsyncClient(timeout=2) as client:
                tags = (await client.get(f"http://{host}:11434/api/tags")).json()
        except (httpx.HTTPError, ValueError):
            continue
        installed = sorted(m["name"] for m in tags.get("models", []))
        embedding = _pick(installed, EMBEDDING_MODELS)
        chat = _pick([m for m in installed if m != embedding], CHAT_MODELS)
        chat = chat or next((m for m in installed if "embed" not in m and m != embedding and "bge" not in m), None)
        return {
            "running": True,
            "base_url": f"http://{'localhost' if host == '127.0.0.1' else host}:11434/v1",
            "models": installed,
            "chat": chat,
            "embedding": embedding,
            "suggested_chat": CHAT_MODELS[0],
            "suggested_embedding": EMBEDDING_MODELS[0],
        }
    return {"running": False, "suggested_chat": CHAT_MODELS[0], "suggested_embedding": EMBEDDING_MODELS[0]}


@router.post("/test")
async def test_connection():
    """Checks that the language model (and the embedding model) respond."""
    s = get_settings()
    if not s.llm_enabled:
        raise HTTPException(400, t("no_ai"))
    headers = {"Authorization": f"Bearer {s.llm_api_key}"} if s.llm_api_key else {}
    local = any(f"{host}:11434" in s.llm_base_url for host in OLLAMA_HOSTS)

    def missing(response: httpx.Response, model: str) -> HTTPException | None:
        """The service does not know this model (Ollama: not downloaded yet)."""
        if response.status_code == 404 or "not found" in response.text.lower():
            return HTTPException(400, t("model_missing_ollama" if local else "model_missing", model=model))
        return None

    def failed(response: httpx.Response, model: str) -> HTTPException | None:
        """A local model that exists but does not start (incompatible file, not enough memory…)."""
        if not local or response.status_code < 500:
            return None
        try:
            detail = response.json()["error"]
            detail = detail.get("message", "") if isinstance(detail, dict) else str(detail)
        except (ValueError, KeyError, TypeError):
            detail = response.text
        # Ollama repeats the loader's log: its first useful line is enough.
        lines = [line.strip() for line in detail.splitlines() if line.strip()]
        detail = next((line for line in lines if "error loading model" in line), lines[0] if lines else "")
        detail = detail.removeprefix("error loading model:").strip().rstrip(".")[:200]
        return HTTPException(400, t("model_load_failed", model=model, detail=detail or response.status_code))

    try:
        # A local model may take a while to load the first time: use the LLM timeout.
        async with httpx.AsyncClient(timeout=s.llm_timeout) as client:
            r = await client.post(
                f"{s.llm_base_url}/chat/completions",
                headers=headers,
                json={"model": s.llm_model, "messages": [{"role": "user", "content": "Reply OK."}], "max_tokens": 5},
            )
            if r.status_code in (401, 403):
                raise HTTPException(400, t("key_rejected"))
            if err := missing(r, s.llm_model) or failed(r, s.llm_model):
                raise err
            if r.status_code >= 400:
                raise HTTPException(400, t("service_error", code=r.status_code))
            if s.embeddings_enabled:
                e = await client.post(
                    f"{s.llm_base_url}/embeddings",
                    headers=headers,
                    json={"model": s.embedding_model, "input": ["test"]},
                )
                if err := missing(e, s.embedding_model) or failed(e, s.embedding_model):
                    raise err
                if e.status_code >= 400:
                    raise HTTPException(400, t("embedding_rejected", code=e.status_code))
    except httpx.HTTPError as exc:
        raise HTTPException(400, t("service_unreachable")) from exc
    return {"ok": True}
