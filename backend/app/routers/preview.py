"""Built-in preview: PDF pages rendered with the passage highlighted, text for other formats."""

import re

import pymupdf
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import rag, storage
from ..db import get_db
from ..i18n import t
from ..ingest.extract import CODE, IMAGES, _decode
from ..models import Chunk, Document
from ..security import require_session

router = APIRouter(prefix="/api/documents", tags=["preview"], dependencies=[Depends(require_session)])


def _document(db: Session, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, t("doc_not_found"))
    return doc


SOURCE_LIMIT = 1_500_000  # characters of a Markdown, code or text file shown as it is
BROWSER_IMAGES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "bmp": "image/bmp",
}


def _kind(ext: str) -> str:
    """How the preview shows a document: PDF pages, an image, its source (Markdown rendered, code, plain text),
    or the passages extracted from it (Word, Excel, PowerPoint…)."""
    if ext == "pdf":
        return "pdf"
    if ext in IMAGES:
        return "image"
    if ext == "md":
        return "markdown"
    if ext in CODE:
        return "code"
    if ext in ("txt", "csv", "tsv"):
        return "plain"
    return "text"


@router.get("/{doc_id}/preview")
def preview(doc_id: int, db: Session = Depends(get_db)):
    doc = _document(db, doc_id)
    chunks = db.query(Chunk).filter_by(document_id=doc.id).order_by(Chunk.ordinal).all()
    out = {
        "id": doc.id,
        "name": doc.name,
        "folder": doc.folder,
        "extension": doc.extension,
        "kind": _kind(doc.extension),
        "pages": doc.pages,
        "size": doc.size,
        "status": doc.status,
        "updated_at": doc.updated_at,
    }
    if out["kind"] == "pdf":
        out["chunk_pages"] = {c.id: c.page for c in chunks}
        return out
    out["passages"] = [{"chunk_id": c.id, "page": c.page, "section": c.section, "text": c.text} for c in chunks]
    if out["kind"] in ("markdown", "code", "plain"):
        try:
            text = _decode(storage.read(doc))
            out["content"] = text[:SOURCE_LIMIT]
            out["truncated"] = len(text) > SOURCE_LIMIT
        except storage.MissingFile:
            out["kind"] = "text"  # the file is gone: what was indexed is still shown
    return out


@router.get("/{doc_id}/focus")
def focus(doc_id: int, chunk_id: int, text: str = "", passage: str = "", db: Session = Depends(get_db)):
    """The sentences of a cited passage that the answer uses (highlighted alone in the preview). `passage`:
    the text kept with the citation, for a document indexed again since the answer."""
    chunk = db.get(Chunk, chunk_id)
    source = chunk.text if chunk and chunk.document_id == doc_id else passage[:8000]
    return {"fragments": rag.focus(source, text[:4000]) if source else []}


@router.get("/{doc_id}/image")
def image(doc_id: int, db: Session = Depends(get_db)):
    """An image document, to show it next to the text recognised in it."""
    doc = _document(db, doc_id)
    if doc.extension not in IMAGES:
        raise HTTPException(400, t("doc_not_found"))
    try:
        data = storage.read(doc)
    except storage.MissingFile as exc:
        raise HTTPException(404, str(exc)) from exc
    if doc.extension in BROWSER_IMAGES:
        return Response(
            data, media_type=BROWSER_IMAGES[doc.extension], headers={"Cache-Control": "private, max-age=300"}
        )
    try:  # TIFF and the like: converted for the browser
        with pymupdf.open(stream=data, filetype=doc.extension) as img:
            png = img[0].get_pixmap().tobytes("png")
    except Exception as exc:
        raise HTTPException(415, t("pdf_only")) from exc
    return Response(png, media_type="image/png")


@router.get("/{doc_id}/find")
def find_in_pdf(doc_id: int, q: str, db: Session = Depends(get_db)):
    """The pages of a PDF where a text appears, with the number of matches on each."""
    doc = _document(db, doc_id)
    if doc.extension != "pdf" or len(q.strip()) < 2:
        return {"pages": []}
    try:
        data = storage.read(doc)
    except storage.MissingFile as exc:
        raise HTTPException(404, str(exc)) from exc
    pages = []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for number, page in enumerate(pdf, start=1):
            if hits := len(page.search_for(q.strip())):
                pages.append({"page": number, "count": hits})
    return {"pages": pages}


def _lines_to_find(text: str) -> list[str]:
    """Fragments of the passage to look for on the page (PDF lines do not always match)."""
    out = []
    for line in text.split("\n"):
        words = line.split()
        for i in range(0, len(words), 6):
            frag = " ".join(words[i : i + 6])
            if len(frag) < 12 and i:
                frag = " ".join(words[-6:])  # a short end of line: searched with the words before it
            if len(frag) >= 12:
                out.append(frag)
    return out[:80]


@router.get("/{doc_id}/page/{page}.png")
def page_image(
    doc_id: int,
    page: int,
    chunk_id: int | None = None,
    q: str = "",
    focus: str = "",
    passage: str = "",
    db: Session = Depends(get_db),
):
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
            # `passage`: the text kept with an older citation, when the document was indexed again since.
            text = chunk.text if chunk and chunk.document_id == doc.id else passage[:8000]
            if text:
                # Only what the answer uses (`focus`: its text), else the whole passage.
                used = rag.focus(text, focus[:4000]) if focus else []
                for frag in _lines_to_find("\n".join(used) or text):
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
