"""Lecture et stockage du contenu des documents.

- Document importé : copie chiffrée dans data_dir/files (le fichier d'origine peut disparaître).
- Document synchronisé : lu directement à son emplacement sur l'ordinateur.
"""

import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from .config import get_settings
from .models import Document
from .security import decrypt, encrypt


class MissingFile(Exception):
    pass


def store(data: bytes) -> str:
    key = uuid.uuid4().hex
    (get_settings().files_dir / key).write_bytes(encrypt(data))
    return key


def remove(key: str | None) -> None:
    if key:
        (get_settings().files_dir / key).unlink(missing_ok=True)


def read(doc: Document) -> bytes:
    if doc.source_path:
        path = Path(doc.source_path)
        if not path.is_file():
            raise MissingFile(f"Fichier introuvable : {doc.source_path}")
        return path.read_bytes()
    path = get_settings().files_dir / (doc.storage_key or "")
    if not doc.storage_key or not path.exists():
        raise MissingFile("Copie du document introuvable.")
    return decrypt(path.read_bytes())


def open_with_system(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    elif os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)])


def open_document(doc: Document) -> None:
    """Ouvre le document dans l'application par défaut (Aperçu, Word, Excel…)."""
    if doc.source_path and Path(doc.source_path).is_file():
        open_with_system(Path(doc.source_path))
        return
    target = Path(tempfile.gettempdir()) / "docpme-ouverts" / str(doc.id) / doc.name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(read(doc))
    open_with_system(target)
