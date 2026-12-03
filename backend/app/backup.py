"""Backups of the company console: accounts, computers, journal, imposed settings, deployment and the keys.

One ZIP a day in data_dir/backups (the last KEEP are kept), and on demand from the console. The installers are
left out (they are uploaded again in a minute) and so are the copies of documents of the shared space.

Restoring (console stopped):
    uv run --directory backend python -m app.backup restore ./console-data/backups/<file>.zip
"""

import logging
import sqlite3
import sys
import tempfile
import threading
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .config import get_settings

log = logging.getLogger("sourcia.backup")

KEEP = 14
EVERY = timedelta(days=1)
# Besides the database: the settings, the deployment, and the keys without which the stored secrets
# (API key, deployment key) and the links cannot be read again.
FILES = (
    "policy.json",
    "deployment.json",
    "settings.json",
    ".encryption_key",
    ".access_token",
    ".admin_token",
)
_lock = threading.Lock()
_stop = threading.Event()


def folder() -> Path:
    path = get_settings().data_dir / "backups"
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def listing() -> list[dict]:
    return [
        {"name": p.name, "size": p.stat().st_size, "created_at": datetime.fromtimestamp(p.stat().st_mtime, UTC)}
        for p in sorted(folder().glob("sourcia-backup-*.zip"), reverse=True)
    ]


def path_of(name: str) -> Path | None:
    """A backup of the folder, by its name only (no path can be slipped in)."""
    path = folder() / Path(name).name
    return path if path.name.startswith("sourcia-backup-") and path.suffix == ".zip" and path.is_file() else None


def create() -> Path:
    """A consistent copy of the database (SQLite's own backup, safe while the console runs) and of the files."""
    s = get_settings()
    with _lock, tempfile.TemporaryDirectory() as tmp:
        db_copy = Path(tmp) / "sourcia.db"
        with sqlite3.connect(s.db_path) as source, sqlite3.connect(db_copy) as target:
            source.backup(target)
        name = f"sourcia-backup-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}.zip"
        partial = folder() / f".{name}.part"
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(db_copy, "sourcia.db")
            for file in FILES:
                if (s.data_dir / file).exists():
                    z.write(s.data_dir / file, file)
        partial.chmod(0o600)
        path = partial.replace(folder() / name)
    for old in sorted(folder().glob("sourcia-backup-*.zip"), reverse=True)[KEEP:]:
        old.unlink()
    log.info("Backup made: %s", path.name)
    return path


def restore(path: Path, into: Path | None = None) -> None:
    """Puts a backup back in the data folder (the console must be stopped)."""
    target_dir = into or get_settings().data_dir
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if "sourcia.db" not in names:
            raise ValueError(f"{path} is not a Sourcia backup")
        for stale in ("sourcia.db-wal", "sourcia.db-shm"):
            (target_dir / stale).unlink(missing_ok=True)
        for name in names & {"sourcia.db", *FILES}:
            target = target_dir / name
            target.write_bytes(z.read(name))
            target.chmod(0o600)


def _due() -> bool:
    latest = listing()
    return not latest or datetime.now(UTC) - latest[0]["created_at"] > EVERY


def _loop() -> None:
    while not _stop.is_set():
        try:
            if _due():
                create()
        except Exception:
            log.exception("Backup failed")
        _stop.wait(3600)


def start() -> None:
    """Daily backups, for a console (server mode) only: a desktop app's data stays with its user."""
    if get_settings().server:
        _stop.clear()
        threading.Thread(target=_loop, name="sourcia-backup", daemon=True).start()


def stop() -> None:
    _stop.set()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "restore":
        raise SystemExit("Usage: python -m app.backup restore <backup.zip>")
    restore(Path(sys.argv[2]))
    print(f"Restored into {get_settings().data_dir}: start the console again.")
