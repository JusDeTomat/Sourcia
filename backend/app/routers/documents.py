import hashlib
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..db import get_db
from ..ingest import worker
from ..ingest.extract import SUPPORTED
from ..models import Document, now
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
        raise HTTPException(400, "Nom de fichier invalide.")
    return "/".join(parts[:-1])[:1024], parts[-1][:512]


def too_big(size: int) -> bool:
    return size > get_settings().max_file_mb * 1024 * 1024


def ingest_copy(db: Session, raw_path: str, data: bytes) -> str:
    """Importe (ou remplace) une copie chiffrée. Renvoie created, replaced ou unchanged."""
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
    db.add(Document(name=name, folder=folder, extension=extension(name), size=len(data), sha256=digest, storage_key=key))
    db.commit()
    return "created"


@router.get("")
def list_documents(db: Session = Depends(get_db)):
    docs = db.query(Document).order_by(Document.folder, Document.name).all()
    return {"documents": [doc_out(d) for d in docs], "supported": sorted(SUPPORTED), "max_file_mb": get_settings().max_file_mb}


@router.post("/upload")
async def upload(files: list[UploadFile] = File(...), paths: list[str] = Form(default=[]), db: Session = Depends(get_db)):
    """Fichiers glissés-déposés dans la fenêtre."""
    result: dict[str, list[str]] = {"created": [], "replaced": [], "unchanged": [], "skipped": [], "too_big": []}
    for i, f in enumerate(files):
        raw = paths[i] if i < len(paths) and paths[i] else (f.filename or "")
        _, name = split_path(raw)
        if extension(name) not in SUPPORTED:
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
    """(fichier, chemin d'affichage) pour des fichiers ou dossiers choisis dans la boîte de dialogue."""
    out: list[tuple[Path, str]] = []
    for raw in paths:
        p = Path(raw).expanduser()
        if p.is_file():
            out.append((p, p.name))
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and not any(part.startswith(".") for part in f.relative_to(p).parts):
                    out.append((f, f"{p.name}/{f.relative_to(p).as_posix()}"))
    return out


@router.post("/import")
def import_paths(body: PathsIn, db: Session = Depends(get_db)):
    """Import ponctuel (copie) de fichiers ou dossiers choisis sur l'ordinateur."""
    result: dict[str, list[str]] = {"created": [], "replaced": [], "unchanged": [], "skipped": [], "too_big": []}
    for path, rel in collect_files(body.paths):
        if extension(path.name) not in SUPPORTED:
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
        raise HTTPException(404, "Document introuvable.")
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
        raise HTTPException(400, "Ce document vient d'un dossier synchronisé : retirez-le du dossier ou arrêtez la synchronisation.")
    index.remove_document(doc.id)
    storage.remove(doc.storage_key)
    db.delete(doc)
    db.commit()
    audit(db, "document_deleted", doc.path)
    return {"ok": True}


@router.post("/{doc_id}/open")
def open_document(doc_id: int, db: Session = Depends(get_db)):
    try:
        storage.open_document(_get(db, doc_id))
    except storage.MissingFile as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}
