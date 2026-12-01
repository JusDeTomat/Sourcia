from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import cloud, remote, sync
from ..config import get_settings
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
    path = Path(f.path)
    copy = remote.info(path)
    provider = None if copy else cloud.provider_of(path, clouds)
    first_copy = bool(copy) and copy["last_pull"] is None and not copy["error"]
    return {
        "id": f.id,
        "path": f.path,
        "name": sync.display_name(path, clouds),
        "scanning": (f.last_sync is None and not f.error) or first_copy,
        "last_sync": f.last_sync,
        "error": f.error or (copy and copy["error"] and t("remote_copy_failed", error=copy["error"])),
        "documents": sum(counts.values()),
        "ready": counts.get("ready", 0),
        "pending": counts.get("pending", 0) + counts.get("processing", 0),
        "errors": counts.get("error", 0),
        "cloud": _cloud_info(provider),
        "remote": copy and {k: copy[k] for k in ("remote", "path", "label", "pulling")},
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
    return follow(db, Path(body.path).expanduser().resolve())


def follow(db: Session, path: Path) -> dict:
    """Syncs a folder of the computer (or the local copy of a cloud folder)."""
    if not path.is_dir():
        raise HTTPException(400, t("folder_does_not_exist"))
    # A whole disk or home folder is too broad; a server reads a mounted volume such as /documents.
    if remote.info(path) is None and (path == Path.home() or len(path.parts) <= (1 if get_settings().server else 2)):
        raise HTTPException(400, t("folder_too_broad"))
    for other in db.query(Folder):
        o = Path(other.path)
        if path == o or o in path.parents:
            raise HTTPException(409, t("folder_already_synced", name=sync.display_name(o)))
        if path in o.parents:
            raise HTTPException(409, t("folder_parent_conflict", name=sync.display_name(o)))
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
    remote.trigger(force=True)  # cloud copies are refreshed in the background
    r = sync.scan_all()
    return {"added": r.added, "updated": r.updated, "removed": r.removed, "folders": list_folders(db)}


@router.delete("/{folder_id}")
def remove_folder(folder_id: int, db: Session = Depends(get_db)):
    """Stops syncing the folder: its documents leave Sourcia (the files themselves are untouched)."""
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(404, t("folder_not_found"))
    unfollow(db, folder)
    return {"ok": True}


def unfollow(db: Session, folder: Folder) -> None:
    for doc in db.query(Document).filter_by(source_folder_id=folder.id):
        index.remove_document(doc.id)
        db.delete(doc)
    db.delete(folder)
    db.commit()
    remote.forget(Path(folder.path))
    audit(db, "folder_removed", folder.path)
