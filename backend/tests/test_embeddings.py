"""Embedding service down (e.g. Ollama model not downloaded): documents are still indexed, vectors come later."""

import time

import numpy as np

from .conftest import H


def test_index_without_embeddings_then_backfill(admin, monkeypatch, tmp_path):
    from app import llm
    from app.config import get_settings
    from app.db import SessionLocal
    from app.ingest import worker
    from app.models import Chunk, Document
    from app.search import index

    s = get_settings()
    monkeypatch.setattr(s, "llm_base_url", "http://localhost:11434/v1")
    monkeypatch.setattr(s, "embedding_model", "bge-m3")

    def unavailable(texts):
        raise llm.LLMError("model 'bge-m3' not found")

    monkeypatch.setattr(llm, "embed_sync", unavailable)
    folder = tmp_path / "Plans"
    folder.mkdir()
    (folder / "badges.txt").write_text("Lost badges are replaced by reception within one day.")
    f = admin.post("/api/folders", json={"path": str(folder)}, headers=H).json()
    for _ in range(50):
        docs = [d for d in admin.get("/api/documents").json()["documents"] if d["folder_id"] == f["id"]]
        if docs and docs[0]["status"] in ("ready", "error"):
            break
        time.sleep(0.1)
    assert docs[0]["status"] == "ready", docs[0]  # indexed for keyword search despite the failure

    with SessionLocal() as db:
        doc_id = db.query(Document).filter_by(source_folder_id=f["id"]).one().id
        chunk_ids = [c.id for c in db.query(Chunk).filter_by(document_id=doc_id)]
        assert all(c.embedding is None for c in db.query(Chunk).filter_by(document_id=doc_id))

    # The model is now available: missing vectors are added.
    monkeypatch.setattr(llm, "embed_sync", lambda texts: [np.ones(8, dtype=np.float32) for _ in texts])
    worker.resume_backfill()
    for _ in range(50):
        with SessionLocal() as db:
            if all(db.get(Chunk, c).embedding for c in chunk_ids):
                break
        time.sleep(0.1)
    with SessionLocal() as db:
        assert all(db.get(Chunk, c).embedding for c in chunk_ids)
    assert all(c in index._vec for c in chunk_ids)
    admin.delete(f"/api/folders/{f['id']}", headers=H)
