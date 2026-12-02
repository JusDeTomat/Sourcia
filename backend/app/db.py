import logging
import shutil
from collections.abc import Iterator
from datetime import datetime

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

SCHEMA_VERSION = 2
log = logging.getLogger("sourcia.db")


class Base(DeclarativeBase):
    pass


_settings = get_settings()
engine = create_engine(f"sqlite:///{_settings.db_path.resolve()}", connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _archive_old_database() -> None:
    """A database from an incompatible earlier version is moved aside (never deleted)."""
    global engine
    with engine.connect() as conn:
        version = conn.execute(text("PRAGMA user_version")).scalar()
    tables = inspect(engine).get_table_names()
    if not tables or version == SCHEMA_VERSION:
        return
    target = _settings.data_dir / f"previous-version-{datetime.now():%Y%m%d-%H%M%S}"
    target.mkdir()
    engine.dispose()
    for name in ("sourcia.db", "sourcia.db-wal", "sourcia.db-shm"):
        if (_settings.data_dir / name).exists():
            shutil.move(_settings.data_dir / name, target / name)
    shutil.move(_settings.files_dir, target / "files")
    _settings.files_dir.mkdir()
    log.warning("Database from a previous version moved to %s", target)


# Columns added to existing tables since SCHEMA_VERSION 2 (added in place: nothing is lost).
ADDED_COLUMNS = {"devices": {"account_id": "INTEGER REFERENCES accounts(id) ON DELETE SET NULL"}}


def _add_missing_columns() -> None:
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in ADDED_COLUMNS.items():
            if table not in inspector.get_table_names():
                continue
            present = {c["name"] for c in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in present:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))


def init_db() -> None:
    from . import models  # noqa: F401

    _archive_old_database()
    Base.metadata.create_all(engine)
    _add_missing_columns()
    with engine.begin() as conn:
        conn.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))
