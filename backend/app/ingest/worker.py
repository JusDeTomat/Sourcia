"""Tâche de fond d'indexation : un fil d'exécution traite les documents en attente, un par un.

L'état est stocké en base (statut du document), donc rien n'est perdu en cas de redémarrage.
"""

import logging
import threading

import numpy as np

from .. import llm
from ..config import get_settings
from ..db import SessionLocal
from ..models import Chunk, Document, now
from ..search import index
from ..security import decrypt
from .chunk import chunk
from .extract import ExtractionError, extract

log = logging.getLogger("docpme.worker")
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None


def notify() -> None:
    _wake.set()


def process(doc_id: int) -> None:
    s = get_settings()
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if not doc:
            return
        key = doc.storage_key
        try:
            data = decrypt((s.files_dir / key).read_bytes())
            blocks, pages = extract(data, doc.extension)
            passages = chunk(blocks)
            if not passages:
                raise ExtractionError("Aucun texte exploitable.")
            vectors: list[np.ndarray | None] = [None] * len(passages)
            if s.embeddings_enabled:
                try:
                    vectors = llm.embed_sync([p.text for p in passages])
                except Exception as exc:  # noqa: BLE001
                    raise ExtractionError("Service d'embeddings indisponible, réessayez plus tard.") from exc

            db.refresh(doc)
            if doc.storage_key != key:
                return  # remplacé pendant l'indexation : la nouvelle version est déjà en attente
            index.remove_document(doc.id)
            db.query(Chunk).filter_by(document_id=doc.id).delete()
            chunks = [
                Chunk(
                    document_id=doc.id,
                    ordinal=i,
                    page=p.page,
                    section=p.section,
                    text=p.text,
                    embedding=v.astype(np.float32).tobytes() if v is not None else None,
                )
                for i, (p, v) in enumerate(zip(passages, vectors, strict=True))
            ]
            db.add_all(chunks)
            doc.pages, doc.chunk_count = pages, len(chunks)
            doc.status, doc.error, doc.updated_at = "ready", None, now()
            db.commit()
            index.add_document(chunks)
            log.info("Indexé : %s (%d passages)", doc.path, len(chunks))
        except ExtractionError as exc:
            doc.status, doc.error, doc.updated_at = "error", str(exc), now()
            db.commit()
        except Exception:  # noqa: BLE001
            log.exception("Erreur d'indexation %s", doc_id)
            doc.status, doc.error, doc.updated_at = "error", "Erreur inattendue pendant l'indexation.", now()
            db.commit()


def _loop() -> None:
    while not _stop.is_set():
        with SessionLocal() as db:
            doc = db.query(Document).filter_by(status="pending").order_by(Document.id).first()
            if doc:
                doc.status = "processing"
                db.commit()
                doc_id = doc.id
        if doc:
            process(doc_id)
            continue
        _wake.wait(timeout=5)
        _wake.clear()


def start() -> None:
    global _thread
    with SessionLocal() as db:
        db.query(Document).filter_by(status="processing").update({"status": "pending"})
        db.commit()
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="docpme-indexer", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
    _wake.set()
