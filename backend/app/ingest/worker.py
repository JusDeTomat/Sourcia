"""Background indexing: one thread processes pending documents, one at a time.

The state lives in the database (document status), so nothing is lost on restart.
"""

import logging
import threading

import numpy as np

from .. import llm, storage
from ..config import get_settings
from ..db import SessionLocal
from ..i18n import t
from ..models import Chunk, Document, now
from ..search import index
from .chunk import chunk
from .extract import ExtractionError, extract

log = logging.getLogger("docpme.worker")
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None


# Bump when extraction, chunking or tokenization change: documents indexed by an older version are reindexed.
INDEX_VERSION = 2


def reindex_if_outdated() -> None:
    marker = get_settings().data_dir / "index_version"
    current = marker.read_text().strip() if marker.exists() else "1"
    if current != str(INDEX_VERSION):
        with SessionLocal() as db:
            count = db.query(Document).update({"status": "pending", "error": None})
            db.commit()
        if count:
            log.info("Index format changed: reindexing %d documents", count)
    marker.write_text(str(INDEX_VERSION))


def notify() -> None:
    _wake.set()


def process(doc_id: int) -> None:
    s = get_settings()
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if not doc:
            return
        version = doc.sha256
        try:
            data = storage.read(doc)
            blocks, pages = extract(data, doc.extension)
            passages = chunk(blocks)
            if not passages:
                raise ExtractionError(t("no_usable_text"))
            vectors: list[np.ndarray | None] = [None] * len(passages)
            if s.embeddings_enabled:
                try:
                    vectors = llm.embed_sync([p.text for p in passages])
                except Exception as exc:  # noqa: BLE001
                    raise ExtractionError(t("embeddings_unavailable")) from exc

            db.refresh(doc)
            if doc.sha256 != version:
                return  # replaced while indexing: the new version is already pending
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
            index.add_document(chunks, doc.name)
            log.info("Indexed %s (%d passages)", doc.path, len(chunks))
        except (ExtractionError, storage.MissingFile) as exc:
            doc.status, doc.error, doc.updated_at = "error", str(exc), now()
            db.commit()
        except Exception:  # noqa: BLE001
            log.exception("Indexing error %s", doc_id)
            doc.status, doc.error, doc.updated_at = "error", t("indexing_error"), now()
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
    reindex_if_outdated()
    with SessionLocal() as db:
        db.query(Document).filter_by(status="processing").update({"status": "pending"})
        db.commit()
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="docpme-indexer", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
    _wake.set()
