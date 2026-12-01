import hashlib
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..db import get_db
from ..i18n import t
from ..ingest import worker
from ..ingest.extract import SUPPORTED
from ..ingest.files import is_supported, walk
from ..models import Chunk, Document, now
from ..search import index
from ..security import audit, require_session

router = APIRouter(prefix="/api/documents", tags=["documents"], dependencies=[Depends(require_session)])


def doc_out(d: Document) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "folder": d.folder,
        "path": d.path,
        "extension": d.extension,
        "size": d.size,
        "status": d.status,
        "error": d.error,
        "pages": d.pages,
        "chunk_count": d.chunk_count,
        "synced": d.source_folder_id is not None,
        "folder_id": d.source_folder_id,
        "updated_at": d.updated_at,
    }


def extension(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def split_path(raw: str) -> tuple[str, str]:
    parts = [p for p in PurePosixPath(raw.replace("\\", "/")).parts if p not in ("", ".", "..", "/")]
    if not parts:
        raise HTTPException(400, t("invalid_name"))
    return "/".join(parts[:-1])[:1024], parts[-1][:512]


def too_big(size: int) -> bool:
    return size > get_settings().max_file_mb * 1024 * 1024


def ingest_copy(db: Session, raw_path: str, data: bytes) -> str:
    """Imports (or replaces) an encrypted copy. Returns created, replaced or unchanged."""
    folder, name = split_path(raw_path)
    digest = hashlib.sha256(data).hexdigest()
    existing = db.query(Document).filter_by(folder=folder, name=name, source_folder_id=None).first()
    if existing and existing.sha256 == digest and existing.status != "error":
        return "unchanged"
    key = storage.store(data)
    if existing:
        storage.remove(existing.storage_key)
        existing.storage_key, existing.sha256, existing.size = key, digest, len(data)
        existing.status, existing.error, existing.updated_at = "pending", None, now()
        db.commit()
        return "replaced"
    db.add(
        Document(name=name, folder=folder, extension=extension(name), size=len(data), sha256=digest, storage_key=key)
    )
    db.commit()
    return "created"


PAGE_SIZE = 200


@router.get("")
def list_documents(
    q: str = "", status: str = "", offset: int = 0, limit: int = PAGE_SIZE, db: Session = Depends(get_db)
):
    """A page of documents (filtered by name or folder, and by status), with the counts of the whole library:
    a library of thousands of documents is never sent at once."""
    counts = dict(db.query(Document.status, func.count()).group_by(Document.status).all())
    # Search by meaning: passages whose vector is still being computed (after keyword indexing).
    vectors_pending = (
        db.query(func.count(Chunk.id)).filter(Chunk.embedding.is_(None)).scalar()
        if get_settings().embeddings_enabled
        else 0
    )
    query = db.query(Document)
    if q.strip():
        # "_" and "%" typed by the user are characters, not LIKE wildcards.
        text = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{text}%"
        query = query.filter(or_(Document.name.ilike(like, escape="\\"), Document.folder.ilike(like, escape="\\")))
    if status:
        query = query.filter(Document.status == status)
    total = query.count()
    page = query.order_by(Document.folder, Document.name).offset(max(offset, 0)).limit(min(max(limit, 1), 1000))
    return {
        "documents": [doc_out(d) for d in page],
        "total": total,
        "counts": {
            "all": sum(counts.values()),
            "ready": counts.get("ready", 0),
            "pending": counts.get("pending", 0) + counts.get("processing", 0),
            "error": counts.get("error", 0),
            "vectors_pending": vectors_pending,
        },
        "supported": sorted(SUPPORTED),
        "max_file_mb": get_settings().max_file_mb,
    }


@router.post("/upload")
async def upload(
    files: list[UploadFile] = File(...), paths: list[str] = Form(default=[]), db: Session = Depends(get_db)
):
    """Files dragged and dropped into the window."""
    result: dict[str, list[str]] = {"created": [], "replaced": [], "unchanged": [], "skipped": [], "too_big": []}
    for i, f in enumerate(files):
        raw = paths[i] if i < len(paths) and paths[i] else (f.filename or "")
        _, name = split_path(raw)
        if not is_supported(name):
            result["skipped"].append(name)
            continue
        data = await f.read()
        if too_big(len(data)):
            result["too_big"].append(name)
            continue
        result[ingest_copy(db, raw, data)].append(name)
    worker.notify()
    audit(db, "documents_imported", f"+{len(result['created'])} ~{len(result['replaced'])}")
    return result


class PathsIn(BaseModel):
    paths: list[str]


def collect_files(paths: list[str]) -> list[tuple[Path, str]]:
    """(file, display path) for files or folders picked in the dialog."""
    out: list[tuple[Path, str]] = []
    for raw in paths:
        p = Path(raw).expanduser()
        if p.is_file():
            out.append((p, p.name))
        elif p.is_dir():
            # Same rules as synced folders: no hidden, generated or secret files, no app bundles.
            out.extend((f, f"{p.name}/{rel.as_posix()}") for f, rel in walk(p, 2**63, unsupported=True))
    return out


@router.post("/import")
def import_paths(body: PathsIn, db: Session = Depends(get_db)):
    """One-off import (copy) of files or folders picked on the computer."""
    result: dict[str, list[str]] = {"created": [], "replaced": [], "unchanged": [], "skipped": [], "too_big": []}
    for path, rel in collect_files(body.paths):
        if not is_supported(path.name):
            result["skipped"].append(path.name)
        elif too_big(path.stat().st_size):
            result["too_big"].append(path.name)
        else:
            result[ingest_copy(db, rel, path.read_bytes())].append(path.name)
    worker.notify()
    audit(db, "documents_imported", f"+{len(result['created'])} ~{len(result['replaced'])}")
    return result


def _get(db: Session, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, t("doc_not_found"))
    return doc


@router.post("/{doc_id}/retry")
def retry(doc_id: int, db: Session = Depends(get_db)):
    doc = _get(db, doc_id)
    doc.status, doc.error = "pending", None
    db.commit()
    worker.notify()
    return doc_out(doc)


@router.delete("/{doc_id}")
def delete(doc_id: int, db: Session = Depends(get_db)):
    doc = _get(db, doc_id)
    if doc.source_folder_id:
        raise HTTPException(400, t("synced_no_delete"))
    index.remove_document(doc.id)
    storage.remove(doc.storage_key)
    db.delete(doc)
    db.commit()
    audit(db, "document_deleted", doc.path)
    return {"ok": True}


@router.get("/{doc_id}/file")
def download_document(doc_id: int, db: Session = Depends(get_db)):
    """The original file, to save it or open it from the browser (server mode)."""
    doc = _get(db, doc_id)
    try:
        data = storage.read(doc)
    except storage.MissingFile as exc:
        raise HTTPException(404, str(exc)) from exc
    disposition = f"attachment; filename*=UTF-8''{quote(doc.name)}"
    return Response(data, media_type="application/octet-stream", headers={"Content-Disposition": disposition})


@router.post("/{doc_id}/open")
def open_document(doc_id: int, db: Session = Depends(get_db)):
    if get_settings().server:
        raise HTTPException(400, t("server_only_desktop"))
    try:
        storage.open_document(_get(db, doc_id))
    except storage.MissingFile as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}
