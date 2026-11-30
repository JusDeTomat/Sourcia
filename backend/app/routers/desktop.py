"""Spécifique au logiciel de bureau : connexion automatique et ouverture des fichiers avec l'application du système."""

import hmac
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Document, User
from ..security import current_user, decrypt, local_user, set_session_cookie

router = APIRouter(prefix="/api/desktop", tags=["desktop"])


def require_desktop() -> None:
    if not get_settings().desktop:
        raise HTTPException(404, "Introuvable.")


@router.get("/login", dependencies=[Depends(require_desktop)])
def login(token: str, db: Session = Depends(get_db)):
    expected = get_settings().desktop_token
    if not expected or not hmac.compare_digest(token, expected):
        raise HTTPException(401, "Jeton invalide.")
    response = RedirectResponse("/", status_code=303)
    set_session_cookie(response, local_user(db))
    return response


def open_with_system(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    elif os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)])


_open_dir = Path(tempfile.gettempdir()) / "docpme-ouverts"


@router.post("/open/{doc_id}", dependencies=[Depends(require_desktop)])
def open_document(doc_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Déchiffre une copie temporaire du document et l'ouvre dans l'application par défaut (Aperçu, Word, Excel…)."""
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable.")
    target_dir = _open_dir / str(doc.id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / doc.name
    target.write_bytes(decrypt((get_settings().files_dir / doc.storage_key).read_bytes()))
    open_with_system(target)
    return {"ok": True}


def collect_files(paths: list[str]) -> list[tuple[Path, str]]:
    """Liste (fichier, chemin relatif) pour des fichiers ou dossiers choisis dans la boîte de dialogue."""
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
