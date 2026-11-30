"""Synchronisation des dossiers de l'ordinateur.

Toutes les `sync_interval` secondes (ou à la demande), chaque dossier suivi est parcouru :
les fichiers nouveaux ou modifiés sont (ré)indexés, ceux qui ont disparu sont retirés de l'index.
Un fichier n'est relu que si sa date de modification ou sa taille a changé.
"""

import hashlib
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .config import get_settings
from .db import SessionLocal
from .ingest import worker
from .ingest.extract import SUPPORTED
from .models import Document, Folder, now
from .search import index

log = logging.getLogger("docpme.sync")
_wake = threading.Event()
_stop = threading.Event()
_lock = threading.Lock()


@dataclass
class SyncResult:
    added: int = 0
    updated: int = 0
    removed: int = 0
    errors: list[str] = field(default_factory=list)

    def merge(self, other: "SyncResult") -> None:
        self.added += other.added
        self.updated += other.updated
        self.removed += other.removed
        self.errors += other.errors


def _candidates(root: Path):
    limit = get_settings().max_file_mb * 1024 * 1024
    for f in root.rglob("*"):
        rel = f.relative_to(root)
        if any(part.startswith((".", "~$")) for part in rel.parts):
            continue  # fichiers cachés et fichiers temporaires d'Office
        if f.is_file() and f.suffix.lower().lstrip(".") in SUPPORTED and f.stat().st_size <= limit:
            yield f, rel


def scan(folder_id: int) -> SyncResult:
    result = SyncResult()
    with SessionLocal() as db:
        folder = db.get(Folder, folder_id)
        if not folder:
            return result
        root = Path(folder.path)
        if not root.is_dir():
            folder.error = "Dossier introuvable (déplacé, renommé ou disque débranché)."
            db.commit()
            result.errors.append(folder.path)
            return result

        existing = {d.source_path: d for d in db.query(Document).filter_by(source_folder_id=folder.id)}
        seen: set[str] = set()
        try:
            for f, rel in _candidates(root):
                key = str(f)
                seen.add(key)
                st = f.stat()
                doc = existing.get(key)
                if doc and doc.mtime == st.st_mtime and doc.size == st.st_size:
                    continue
                digest = hashlib.sha256(f.read_bytes()).hexdigest()
                if doc:
                    doc.mtime, doc.size = st.st_mtime, st.st_size
                    if doc.sha256 != digest:
                        doc.sha256, doc.status, doc.error, doc.updated_at = digest, "pending", None, now()
                        result.updated += 1
                    continue
                display = "/".join([root.name, *rel.parts[:-1]])
                db.add(
                    Document(
                        name=f.name, folder=display, extension=f.suffix.lower().lstrip("."), size=st.st_size,
                        sha256=digest, source_path=key, source_folder_id=folder.id, mtime=st.st_mtime,
                    )
                )
                result.added += 1
        except OSError as exc:
            folder.error = f"Lecture impossible : {exc.strerror or exc}"
            db.commit()
            result.errors.append(folder.path)
            return result

        for key, doc in existing.items():
            if key not in seen:
                index.remove_document(doc.id)
                db.delete(doc)
                result.removed += 1
        folder.last_sync, folder.error = now(), None
        db.commit()
    if result.added or result.updated:
        worker.notify()
    if result.added or result.updated or result.removed:
        log.info("Synchronisé %s : +%d ~%d -%d", folder.path, result.added, result.updated, result.removed)
    return result


def scan_all() -> SyncResult:
    total = SyncResult()
    with _lock:  # un seul parcours à la fois
        with SessionLocal() as db:
            ids = [f.id for f in db.query(Folder)]
        for folder_id in ids:
            total.merge(scan(folder_id))
    return total


def trigger() -> None:
    _wake.set()


def _loop() -> None:
    while not _stop.is_set():
        try:
            scan_all()
        except Exception:  # noqa: BLE001
            log.exception("Erreur de synchronisation")
        _wake.wait(timeout=get_settings().sync_interval)
        _wake.clear()


def start() -> None:
    _stop.clear()
    threading.Thread(target=_loop, name="docpme-sync", daemon=True).start()


def stop() -> None:
    _stop.set()
    _wake.set()
