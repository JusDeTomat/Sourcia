from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import cloud, sync
from ..db import get_db
from ..i18n import t
from ..models import Document, Folder
from ..search import index
from ..security import audit, require_session

router = APIRouter(prefix="/api/folders", tags=["folders"], dependencies=[Depends(require_session)])


def _out(db: Session, f: Folder, clouds: list | None = None) -> dict:
    counts = dict(
        db.query(Document.status, func.count()).filter_by(source_folder_id=f.id).group_by(Document.status).all()
    )
    provider = cloud.provider_of(Path(f.path), clouds)
    at_root = provider is not None and provider.path.resolve() == Path(f.path).resolve()
    return {
        "id": f.id,
        "path": f.path,
        "name": provider.label if at_root else Path(f.path).name,
        "scanning": f.last_sync is None and not f.error,
        "last_sync": f.last_sync,
        "error": f.error,
        "documents": sum(counts.values()),
        "ready": counts.get("ready", 0),
        "pending": counts.get("pending", 0) + counts.get("processing", 0),
        "errors": counts.get("error", 0),
        "cloud": _cloud_info(provider),
        "downloading": sync.cloud_pending.get(f.id, 0),
    }


def _cloud_info(c: "cloud.CloudFolder | None") -> dict | None:
    return {"provider": c.provider, "label": c.label} if c else None


@router.get("")
def list_folders(db: Session = Depends(get_db)):
    clouds = cloud.detect()
    return [_out(db, f, clouds) for f in db.query(Folder).order_by(Folder.path)]


@router.get("/cloud")
def cloud_folders(db: Session = Depends(get_db)):
    """Cloud folders found on the computer, and whether they (or a folder inside them) are already synced."""
    synced = [Path(f.path).resolve() for f in db.query(Folder)]
    out = []
    for c in cloud.detect():
        root = c.path.resolve()
        out.append(
            {
                "provider": c.provider,
                "label": c.label,
                "path": str(c.path),
                "synced": any(p == root or root in p.parents for p in synced),
            }
        )
    return out


class FolderIn(BaseModel):
    path: str


@router.post("")
def add_folder(body: FolderIn, db: Session = Depends(get_db)):
    path = Path(body.path).expanduser().resolve()
    if not path.is_dir():
        raise HTTPException(400, t("folder_does_not_exist"))
    if path == Path.home() or len(path.parts) <= 2:
        raise HTTPException(400, t("folder_too_broad"))
    for other in db.query(Folder):
        o = Path(other.path)
        if path == o or o in path.parents:
            raise HTTPException(409, t("folder_already_synced", name=o.name))
        if path in o.parents:
            raise HTTPException(409, t("folder_parent_conflict", name=o.name))
    folder = Folder(path=str(path))
    db.add(folder)
    db.commit()
    audit(db, "folder_added", str(path))
    # The first scan can take a while (a large cloud drive, files downloaded on access): it runs in the
    # background and the page follows its progress.
    sync.trigger()
    return _out(db, folder)


@router.post("/sync")
def sync_now(db: Session = Depends(get_db)):
    r = sync.scan_all()
    return {"added": r.added, "updated": r.updated, "removed": r.removed, "folders": list_folders(db)}


@router.delete("/{folder_id}")
def remove_folder(folder_id: int, db: Session = Depends(get_db)):
    """Stops syncing the folder: its documents leave Sourcia (the files themselves are untouched)."""
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(404, t("folder_not_found"))
    for doc in db.query(Document).filter_by(source_folder_id=folder.id):
        index.remove_document(doc.id)
        db.delete(doc)
    db.delete(folder)
    db.commit()
    audit(db, "folder_removed", folder.path)
    return {"ok": True}
