"""Synced folders on the computer.

Every `sync_interval` seconds (or on demand) each synced folder is scanned: new or changed files are
(re)indexed, files that disappeared are removed from the index. A file is only read again when its
modification time or size changed.
"""

import hashlib
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import cloud, remote
from .config import get_settings
from .db import SessionLocal
from .i18n import t
from .ingest import worker
from .ingest.files import walk
from .models import Document, Folder, now
from .search import index

log = logging.getLogger("sourcia.sync")
_wake = threading.Event()
_stop = threading.Event()
_lock = threading.RLock()  # one scan at a time: a folder scanned twice at once would index its files twice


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


# Files of each synced folder that are still only in the cloud (being downloaded by the provider's app).
cloud_pending: dict[int, int] = {}


def _candidates(root: Path, placeholders: list[Path] | None = None):
    yield from walk(root, get_settings().max_file_mb * 1024 * 1024, placeholders=placeholders)


def scan(folder_id: int) -> SyncResult:
    with _lock:
        return _scan(folder_id)


def _scan(folder_id: int) -> SyncResult:
    result = SyncResult()
    with SessionLocal() as db:
        folder = db.get(Folder, folder_id)
        if not folder:
            return result
        root = Path(folder.path)
        if not root.is_dir():
            folder.error = t("folder_missing_on_disk")
            db.commit()
            result.errors.append(folder.path)
            return result

        if not remote.ready(root):
            return result  # a cloud copy being made: scanned once rclone has finished
        root_name = display_name(root)
        existing = {d.source_path: d for d in db.query(Document).filter_by(source_folder_id=folder.id)}
        seen: set[str] = set()
        placeholders: list[Path] = []
        try:
            for f, rel in _candidates(root, placeholders):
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
                display = "/".join([root_name, *rel.parts[:-1]])
                db.add(
                    Document(
                        name=f.name,
                        folder=display,
                        extension=f.suffix.lower().lstrip("."),
                        size=st.st_size,
                        sha256=digest,
                        source_path=key,
                        source_folder_id=folder.id,
                        mtime=st.st_mtime,
                    )
                )
                result.added += 1
        except OSError as exc:
            folder.error = t("folder_unreadable", error=exc.strerror or exc)
            db.commit()
            result.errors.append(folder.path)
            return result

        # Files kept online only: ask for their download, and keep the ones already indexed (a file that iCloud
        # evicted to save space is still a document of the folder).
        for placeholder in placeholders:
            real = str(placeholder.with_name(cloud.ICLOUD_PLACEHOLDER.match(placeholder.name).group("name")))
            seen.add(real)
            if real not in existing:
                cloud.request_download(placeholder)
        cloud_pending[folder.id] = sum(
            1
            for p in placeholders
            if str(p.with_name(cloud.ICLOUD_PLACEHOLDER.match(p.name).group("name"))) not in existing
        )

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
        log.info("Synced %s: +%d ~%d -%d", folder.path, result.added, result.updated, result.removed)
    return result


def display_name(root: Path, clouds: list | None = None) -> str:
    """The name a synced folder is shown under: the cloud's name for a cloud root or a cloud copy."""
    if copy := remote.info(root):
        return copy["name"]
    provider = cloud.provider_of(root, clouds)
    # The root of a cloud drive is shown under the provider's name ("iCloud Drive", not "com~apple~CloudDocs").
    return provider.label if provider and provider.path.resolve() == root.resolve() else root.name


def scan_path(root: Path) -> SyncResult:
    with SessionLocal() as db:
        folder = db.query(Folder).filter_by(path=str(root.resolve())).first()
        folder_id = folder.id if folder else None
    return scan(folder_id) if folder_id else SyncResult()


def scan_all() -> SyncResult:
    total = SyncResult()
    with _lock:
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
        except Exception:
            log.exception("Sync error")
        _wake.wait(timeout=get_settings().sync_interval)
        _wake.clear()


def start() -> None:
    _stop.clear()
    threading.Thread(target=_loop, name="sourcia-sync", daemon=True).start()


def stop() -> None:
    _stop.set()
    _wake.set()
