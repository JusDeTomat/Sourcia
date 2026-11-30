import hashlib
import mimetypes
import uuid
from pathlib import PurePosixPath
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..ingest import worker
from ..ingest.extract import SUPPORTED
from ..models import Document, User, now
from ..search import index
from ..security import admin_user, audit, current_user, decrypt, encrypt

router = APIRouter(prefix="/api/documents", tags=["documents"])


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
        "created_at": d.created_at,
        "updated_at": d.updated_at,
    }


def _split_path(raw: str) -> tuple[str, str]:
    parts = [p for p in PurePosixPath(raw.replace("\\", "/")).parts if p not in ("", ".", "..", "/")]
    if not parts:
        raise HTTPException(400, "Nom de fichier invalide.")
    return "/".join(parts[:-1])[:1024], parts[-1][:512]


async def _read_upload(f: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await f.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"« {f.filename} » dépasse {get_settings().max_upload_mb} Mo.")
    return data


def _store(data: bytes) -> str:
    key = uuid.uuid4().hex
    (get_settings().files_dir / key).write_bytes(encrypt(data))
    return key


def _remove_file(key: str) -> None:
    (get_settings().files_dir / key).unlink(missing_ok=True)


@router.get("")
def list_documents(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    docs = db.query(Document).order_by(Document.folder, Document.name).all()
    return {
        "documents": [doc_out(d) for d in docs],
        "supported": sorted(SUPPORTED),
        "max_upload_mb": get_settings().max_upload_mb,
    }


@router.post("")
async def upload(
    request: Request,
    files: list[UploadFile] = File(...),
    paths: list[str] = Form(default=[]),
    admin: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    """Import de fichiers ou de dossiers. Un fichier déjà présent au même emplacement est remplacé."""
    created, replaced, unchanged, skipped = [], [], [], []
    for i, f in enumerate(files):
        raw_path = paths[i] if i < len(paths) and paths[i] else (f.filename or "")
        folder, name = _split_path(raw_path)
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in SUPPORTED:
            skipped.append(name)
            continue
        data = await _read_upload(f)
        digest = hashlib.sha256(data).hexdigest()
        existing = db.query(Document).filter_by(folder=folder, name=name).first()
        if existing and existing.sha256 == digest and existing.status != "error":
            unchanged.append(name)
            continue
        key = _store(data)
        if existing:
            old_key = existing.storage_key
            existing.storage_key, existing.sha256, existing.size = key, digest, len(data)
            existing.status, existing.error, existing.updated_at = "pending", None, now()
            _remove_file(old_key)
            replaced.append(name)
        else:
            db.add(
                Document(
                    name=name, folder=folder, extension=ext, size=len(data), sha256=digest,
                    storage_key=key, uploaded_by=admin.id,
                )
            )
            created.append(name)
        db.commit()
    worker.notify()
    audit(db, request, admin, "documents_uploaded", f"+{len(created)} ~{len(replaced)}")
    return {"created": created, "replaced": replaced, "unchanged": unchanged, "skipped": skipped}


@router.put("/{doc_id}")
async def replace(
    doc_id: int, request: Request, file: UploadFile = File(...), admin: User = Depends(admin_user), db: Session = Depends(get_db)
):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable.")
    _, name = _split_path(file.filename or doc.name)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in SUPPORTED:
        raise HTTPException(400, f"Format non pris en charge : .{ext}")
    data = await _read_upload(file)
    old_key = doc.storage_key
    doc.storage_key, doc.sha256, doc.size = _store(data), hashlib.sha256(data).hexdigest(), len(data)
    doc.name, doc.extension = name, ext
    doc.status, doc.error, doc.updated_at = "pending", None, now()
    db.commit()
    _remove_file(old_key)
    worker.notify()
    audit(db, request, admin, "document_replaced", doc.path)
    return doc_out(doc)


@router.post("/{doc_id}/retry")
def retry(doc_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable.")
    doc.status, doc.error = "pending", None
    db.commit()
    worker.notify()
    return doc_out(doc)


@router.delete("/{doc_id}")
def delete(doc_id: int, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable.")
    index.remove_document(doc.id)
    _remove_file(doc.storage_key)
    db.delete(doc)
    db.commit()
    audit(db, request, admin, "document_deleted", doc.path)
    return {"ok": True}


@router.get("/{doc_id}/file")
def open_file(doc_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable.")
    path = get_settings().files_dir / doc.storage_key
    if not path.exists():
        raise HTTPException(404, "Fichier introuvable.")
    media = "text/plain; charset=utf-8" if doc.extension in ("txt", "md") else (
        mimetypes.guess_type(doc.name)[0] or "application/octet-stream"
    )
    inline = doc.extension in ("pdf", "txt", "md")
    disposition = f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(doc.name)}"
    audit(db, request, user, "document_opened", doc.path)
    return Response(
        decrypt(path.read_bytes()),
        media_type=media,
        headers={"Content-Disposition": disposition, "Cache-Control": "private, no-store"},
    )
