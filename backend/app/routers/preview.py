"""Built-in preview: PDF pages rendered with the passage highlighted, text for other formats."""

import re

import pymupdf
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import storage
from ..db import get_db
from ..i18n import t
from ..models import Chunk, Document
from ..security import require_session

router = APIRouter(prefix="/api/documents", tags=["preview"], dependencies=[Depends(require_session)])


def _document(db: Session, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, t("doc_not_found"))
    return doc


@router.get("/{doc_id}/preview")
def preview(doc_id: int, db: Session = Depends(get_db)):
    doc = _document(db, doc_id)
    chunks = db.query(Chunk).filter_by(document_id=doc.id).order_by(Chunk.ordinal).all()
    out = {
        "id": doc.id,
        "name": doc.name,
        "folder": doc.folder,
        "extension": doc.extension,
        "kind": "pdf" if doc.extension == "pdf" else "text",
        "pages": doc.pages,
        "status": doc.status,
    }
    if out["kind"] == "text":
        out["passages"] = [{"chunk_id": c.id, "page": c.page, "section": c.section, "text": c.text} for c in chunks]
    else:
        out["chunk_pages"] = {c.id: c.page for c in chunks}
    return out


def _lines_to_find(text: str) -> list[str]:
    """Fragments of the passage to look for on the page (PDF lines do not always match)."""
    out = []
    for line in text.split("\n"):
        words = line.split()
        for i in range(0, len(words), 6):
            frag = " ".join(words[i : i + 6])
            if len(frag) >= 12:
                out.append(frag)
    return out[:80]


@router.get("/{doc_id}/page/{page}.png")
def page_image(doc_id: int, page: int, chunk_id: int | None = None, q: str = "", db: Session = Depends(get_db)):
    doc = _document(db, doc_id)
    if doc.extension != "pdf":
        raise HTTPException(400, t("pdf_only"))
    try:
        data = storage.read(doc)
    except storage.MissingFile as exc:
        raise HTTPException(404, str(exc)) from exc
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if not 1 <= page <= pdf.page_count:
            raise HTTPException(404, t("page_not_found"))
        p = pdf[page - 1]
        if chunk_id:
            chunk = db.get(Chunk, chunk_id)
            if chunk and chunk.document_id == doc.id:
                for frag in _lines_to_find(chunk.text):
                    for quad in p.search_for(frag, quads=True):
                        annot = p.add_highlight_annot(quad)
                        annot.set_colors(stroke=(1, 0.9, 0.55))
                        annot.update()
        for word in {w for w in re.findall(r"[\w\-]{3,}", q)}:
            for quad in p.search_for(word, quads=True):
                annot = p.add_highlight_annot(quad)
                annot.set_colors(stroke=(1, 0.75, 0.2))
                annot.update()
        png = p.get_pixmap(matrix=pymupdf.Matrix(2, 2), annots=True).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=60"})
