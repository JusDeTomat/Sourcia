import logging
import shutil
from collections.abc import Iterator
from datetime import datetime

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

SCHEMA_VERSION = 2
log = logging.getLogger("docpme.db")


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
    """Une base d'une version précédente incompatible est mise de côté (jamais supprimée)."""
    global engine
    with engine.connect() as conn:
        version = conn.execute(text("PRAGMA user_version")).scalar()
    tables = inspect(engine).get_table_names()
    if not tables or version == SCHEMA_VERSION:
        return
    target = _settings.data_dir / f"ancienne-version-{datetime.now():%Y%m%d-%H%M%S}"
    target.mkdir()
    engine.dispose()
    for name in ("docpme.db", "docpme.db-wal", "docpme.db-shm"):
        if (_settings.data_dir / name).exists():
            shutil.move(_settings.data_dir / name, target / name)
    shutil.move(_settings.files_dir, target / "files")
    _settings.files_dir.mkdir()
    log.warning("Base d'une version précédente déplacée dans %s", target)


def init_db() -> None:
    from . import models  # noqa: F401

    _archive_old_database()
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))
