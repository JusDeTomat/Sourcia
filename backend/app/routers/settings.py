"""Réglages modifiables depuis l'interface (nom de l'entreprise, modèle de langage).

Ils sont enregistrés dans data_dir/settings.json (clé API chiffrée) et priment sur les variables d'environnement.
"""

import json

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..ingest import worker
from ..models import Document, User
from ..security import admin_user, audit, decrypt, encrypt

router = APIRouter(prefix="/api/settings", tags=["settings"])

EDITABLE = ("company_name", "llm_base_url", "llm_model", "embedding_model")


def _file(s: Settings):
    return s.data_dir / "settings.json"


def apply_saved_settings() -> None:
    """Applique au démarrage les réglages enregistrés depuis l'interface."""
    s = get_settings()
    path = _file(s)
    if not path.exists():
        return
    data = json.loads(path.read_text())
    for key in EDITABLE:
        if key in data:
            setattr(s, key, data[key])
    if data.get("llm_api_key"):
        try:
            s.llm_api_key = decrypt(data["llm_api_key"].encode()).decode()
        except Exception:  # noqa: BLE001
            pass


def _save(s: Settings) -> None:
    data = {key: getattr(s, key) for key in EDITABLE}
    data["llm_api_key"] = encrypt(s.llm_api_key.encode()).decode() if s.llm_api_key else ""
    path = _file(s)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    path.chmod(0o600)


def _out(s: Settings) -> dict:
    return {
        "company_name": s.company_name,
        "llm_base_url": s.llm_base_url,
        "llm_model": s.llm_model,
        "embedding_model": s.embedding_model,
        "has_api_key": bool(s.llm_api_key),
        "llm_enabled": s.llm_enabled,
    }


@router.get("")
def read(_: User = Depends(admin_user)):
    return _out(get_settings())


class SettingsIn(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)
    llm_base_url: str = Field(default="", max_length=300)
    llm_model: str = Field(default="", max_length=120)
    embedding_model: str = Field(default="", max_length=120)
    llm_api_key: str | None = Field(default=None, max_length=500)  # None = inchangée


@router.put("")
def update(body: SettingsIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    s = get_settings()
    url = body.llm_base_url.strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        raise HTTPException(400, "L'adresse du service doit commencer par https://")
    previous_embedding = (s.emb_base_url, s.embedding_model) if s.embeddings_enabled else None

    s.company_name = body.company_name.strip()
    s.llm_base_url = url
    s.llm_model = body.llm_model.strip()
    s.embedding_model = body.embedding_model.strip() if url else ""
    if body.llm_api_key is not None:
        s.llm_api_key = body.llm_api_key.strip()
    _save(s)

    # Les vecteurs dépendent du modèle d'embeddings : on réindexe s'il change.
    current_embedding = (s.emb_base_url, s.embedding_model) if s.embeddings_enabled else None
    reindex = previous_embedding != current_embedding
    if reindex:
        db.query(Document).update({"status": "pending", "error": None})
        db.commit()
        worker.notify()
    audit(db, request, admin, "settings_updated", f"llm={url} model={s.llm_model} emb={s.embedding_model}")
    return _out(s) | {"reindexing": reindex}


@router.post("/test")
async def test_connection(_: User = Depends(admin_user)):
    """Vérifie que le modèle de langage (et le modèle d'embeddings) répondent."""
    s = get_settings()
    if not s.llm_enabled:
        raise HTTPException(400, "Aucun service d'IA n'est configuré.")
    headers = {"Authorization": f"Bearer {s.llm_api_key}"} if s.llm_api_key else {}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{s.llm_base_url}/chat/completions",
                headers=headers,
                json={"model": s.llm_model, "messages": [{"role": "user", "content": "Réponds OK."}], "max_tokens": 5},
            )
            if r.status_code in (401, 403):
                raise HTTPException(400, "Clé API refusée par le service.")
            if r.status_code >= 400:
                raise HTTPException(400, f"Le service a répondu une erreur ({r.status_code}). Vérifiez le nom du modèle.")
            if s.embeddings_enabled:
                e = await client.post(
                    f"{s.emb_base_url}/embeddings", headers=headers, json={"model": s.embedding_model, "input": ["test"]}
                )
                if e.status_code >= 400:
                    raise HTTPException(400, f"Modèle d'embeddings refusé ({e.status_code}). Vérifiez son nom.")
    except httpx.HTTPError as exc:
        raise HTTPException(400, "Service injoignable. Vérifiez l'adresse et votre connexion.") from exc
    return {"ok": True}
