from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import sync
from ..db import get_db
from ..models import Document, Folder
from ..search import index
from ..security import audit, require_session

router = APIRouter(prefix="/api/folders", tags=["folders"], dependencies=[Depends(require_session)])


def _out(db: Session, f: Folder) -> dict:
    counts = dict(
        db.query(Document.status, func.count()).filter_by(source_folder_id=f.id).group_by(Document.status).all()
    )
    return {
        "id": f.id,
        "path": f.path,
        "name": Path(f.path).name,
        "last_sync": f.last_sync,
        "error": f.error,
        "documents": sum(counts.values()),
        "ready": counts.get("ready", 0),
        "pending": counts.get("pending", 0) + counts.get("processing", 0),
        "errors": counts.get("error", 0),
    }


@router.get("")
def list_folders(db: Session = Depends(get_db)):
    return [_out(db, f) for f in db.query(Folder).order_by(Folder.path)]


class FolderIn(BaseModel):
    path: str


@router.post("")
def add_folder(body: FolderIn, db: Session = Depends(get_db)):
    path = Path(body.path).expanduser().resolve()
    if not path.is_dir():
        raise HTTPException(400, "Ce dossier n'existe pas.")
    if path == Path.home() or len(path.parts) <= 2:
        raise HTTPException(400, "Choisissez un dossier plus précis que le dossier personnel ou la racine du disque.")
    for other in db.query(Folder):
        o = Path(other.path)
        if path == o or o in path.parents:
            raise HTTPException(409, f"Ce dossier est déjà suivi (dans « {o.name} »).")
        if path in o.parents:
            raise HTTPException(409, f"« {o.name} » est déjà suivi : retirez-le avant d'ajouter le dossier parent.")
    folder = Folder(path=str(path))
    db.add(folder)
    db.commit()
    audit(db, "folder_added", str(path))
    sync.scan(folder.id)
    db.refresh(folder)
    return _out(db, folder)


@router.post("/sync")
def sync_now(db: Session = Depends(get_db)):
    r = sync.scan_all()
    return {"added": r.added, "updated": r.updated, "removed": r.removed, "folders": list_folders(db)}


@router.delete("/{folder_id}")
def remove_folder(folder_id: int, db: Session = Depends(get_db)):
    """Arrête de suivre le dossier : ses documents sont retirés de DocPME (les fichiers ne sont pas touchés)."""
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(404, "Dossier introuvable.")
    for doc in db.query(Document).filter_by(source_folder_id=folder.id):
        index.remove_document(doc.id)
        db.delete(doc)
    db.delete(folder)
    db.commit()
    audit(db, "folder_removed", folder.path)
    return {"ok": True}
