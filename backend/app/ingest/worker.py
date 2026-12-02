"""Background indexing: one thread processes pending documents, one at a time.

The state lives in the database (document status), so nothing is lost on restart.
"""

import logging
import threading
import time

import numpy as np

from .. import llm, storage
from ..config import get_settings
from ..db import SessionLocal
from ..i18n import t
from ..models import Chunk, Document, now
from ..search import index
from .chunk import chunk
from .extract import ExtractionError, extract

log = logging.getLogger("sourcia.worker")
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None


# Bump when extraction, chunking or tokenization change: documents indexed by an older version are reindexed.
INDEX_VERSION = 3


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
    _retry_with_ocr()
    _reindex_code()


CODE_INDEX_VERSION = "2"  # 2: source code read by definition (class, function) with line numbers


def _reindex_code() -> None:
    """Source code files are read again when the way they are read changes (not the other documents,
    whose vectors would be computed again for nothing)."""
    from .extract import CODE

    marker = get_settings().data_dir / "code_index_version"
    if (marker.read_text().strip() if marker.exists() else "1") == CODE_INDEX_VERSION:
        return
    with SessionLocal() as db:
        count = (
            db.query(Document)
            .filter(Document.extension.in_(sorted(CODE)), Document.status != "error")
            .update({"status": "pending"}, synchronize_session=False)
        )
        db.commit()
    if count:
        log.info("Source code read by definition: reading %d files again", count)
    marker.write_text(CODE_INDEX_VERSION)


def _retry_with_ocr() -> None:
    """Scans and images that could not be read get another chance once text recognition is available."""
    from .extract import IMAGES
    from .ocr import engine

    marker = get_settings().data_dir / "ocr_engine"
    current = engine() or ""
    if (marker.read_text().strip() if marker.exists() else "") == current:
        return
    if current:
        with SessionLocal() as db:
            count = (
                db.query(Document)
                .filter(Document.status == "error", Document.extension.in_(["pdf", *IMAGES]))
                .update({"status": "pending", "error": None}, synchronize_session=False)
            )
            db.commit()
        if count:
            log.info("Text recognition available (%s): reading %d documents again", current, count)
    marker.write_text(current)


def notify() -> None:
    _wake.set()


def process(doc_id: int) -> None:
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
            # No vectors here: the document is searchable by keywords at once, and backfill_embeddings() adds
            # the vectors afterwards in large batches across documents (4x faster with a local model).
            vectors: list[np.ndarray | None] = [None] * len(passages)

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
        except Exception:
            log.exception("Indexing error %s", doc_id)
            doc.status, doc.error, doc.updated_at = "error", t("indexing_error"), now()
            db.commit()


_backfill_paused_until = 0.0


EMBED_BATCH = 32  # passages per request: large batches are much faster, small ones keep questions responsive


def backfill_embeddings(batch: int = EMBED_BATCH) -> int:
    """Adds the missing vectors: of every passage just indexed, and of those indexed while the embedding service
    was unavailable. Returns the number of passages embedded (0 when there is nothing to do or the service fails)."""
    global _backfill_paused_until
    s = get_settings()
    if not s.embeddings_enabled or time.monotonic() < _backfill_paused_until:
        return 0
    with SessionLocal() as db:
        chunks = db.query(Chunk).filter(Chunk.embedding.is_(None)).order_by(Chunk.id).limit(batch).all()
        if not chunks:
            return 0
        try:
            vectors = llm.embed_sync([c.text for c in chunks])
        except Exception as exc:  # noqa: BLE001
            log.warning("Embedding service still unavailable (%s); next try in 5 minutes", exc)
            _backfill_paused_until = time.monotonic() + 300
            return 0
        for c, v in zip(chunks, vectors, strict=True):
            c.embedding = v.astype(np.float32).tobytes()
        db.commit()
        index.set_vectors({c.id: c.embedding for c in chunks})
    log.debug("Added vectors to %d passages", len(chunks))
    return len(chunks)


def resume_backfill() -> None:
    """Called when the AI settings change: retry the embedding service right away."""
    global _backfill_paused_until
    _backfill_paused_until = 0.0
    notify()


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
        try:
            if backfill_embeddings():
                continue
        except Exception:
            log.exception("Embedding backfill failed")
        _wake.wait(timeout=5)
        _wake.clear()


def start() -> None:
    global _thread
    reindex_if_outdated()
    with SessionLocal() as db:
        db.query(Document).filter_by(status="processing").update({"status": "pending"})
        db.commit()
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="sourcia-indexer", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
    _wake.set()
