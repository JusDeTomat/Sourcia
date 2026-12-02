"""Full-text search in the documents, and resolution of question scopes."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..i18n import t
from ..ingest.extract import CODE
from ..models import Chunk, Document
from ..search import highlight_spans, index
from ..security import require_session

router = APIRouter(prefix="/api", tags=["search"], dependencies=[Depends(require_session)])


class Scope(BaseModel):
    """Restricts a question or a search to synced folders and/or documents."""

    folder_ids: list[int] = Field(default_factory=list)
    document_ids: list[int] = Field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.folder_ids and not self.document_ids


def allowed_documents(db: Session, scope: Scope | None) -> set[int] | None:
    if scope is None or scope.empty:
        return None
    q = db.query(Document.id).filter(
        or_(Document.source_folder_id.in_(scope.folder_ids), Document.id.in_(scope.document_ids))
    )
    return {i for (i,) in q}


def _snippet(text: str, query: str, width: int = 280) -> tuple[str, list[tuple[int, int]]]:
    """Snippet centred on the first match, with the positions to highlight."""
    text = " ".join(text.split())
    spans = highlight_spans(text, query)
    start = 0
    if spans and spans[0][0] > width // 3:
        start = text.rfind(" ", 0, spans[0][0] - width // 3) + 1
    end = min(len(text), start + width)
    if end < len(text):
        end = text.rfind(" ", start, end) if text.rfind(" ", start, end) > start else end
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    shift = start - len(prefix)
    out = [(a - shift, b - shift) for a, b in spans if a >= start and b <= end]
    return prefix + text[start:end] + suffix, out


def _code_snippet(text: str, query: str, before: int = 2, after: int = 5) -> tuple[str, list[tuple[int, int]]]:
    """Source code keeps its lines: a few lines around the first match, without their common indentation."""
    lines = text.split("\n")
    spans = highlight_spans(text, query)
    first = text.count("\n", 0, spans[0][0]) if spans else 0
    start, end = max(0, first - before), min(len(lines), first + after + 1)
    window = lines[start:end]
    indent = min((len(ln) - len(ln.lstrip()) for ln in window if ln.strip()), default=0)
    snippet = "\n".join(ln[indent:] for ln in window).strip("\n")
    snippet = ("…\n" if start > 0 else "") + snippet + ("\n…" if end < len(lines) else "")
    return snippet, highlight_spans(snippet, query)


@router.get("/search")
def search(q: str, folder_id: int | None = None, document_id: int | None = None, db: Session = Depends(get_db)):
    if not index.ready:
        raise HTTPException(503, t("index_loading"))
    q = q.strip()
    if len(q) < 2:
        return {"query": q, "total": 0, "results": []}
    scope = Scope(folder_ids=[folder_id] if folder_id else [], document_ids=[document_id] if document_id else [])
    hits = index.keyword_search(q, limit=60, allowed=allowed_documents(db, scope))
    chunks = {c.id: c for c in db.query(Chunk).filter(Chunk.id.in_([h[0] for h in hits]))}
    docs = {d.id: d for d in db.query(Document).filter(Document.id.in_({h[1] for h in hits}))}

    grouped: dict[int, dict] = {}
    for cid, did, score in hits:
        c, d = chunks.get(cid), docs.get(did)
        if not c or not d:
            continue
        g = grouped.setdefault(
            did,
            {
                "document_id": d.id,
                "document": d.name,
                "folder": d.folder,
                "extension": d.extension,
                "synced": d.source_folder_id is not None,
                "score": score,
                "matches": [],
            },
        )
        if len(g["matches"]) < 3:
            snippet, spans = _code_snippet(c.text, q) if d.extension in CODE else _snippet(c.text, q)
            g["matches"].append(
                {"chunk_id": c.id, "page": c.page, "section": c.section, "snippet": snippet, "highlights": spans}
            )
    results = sorted(grouped.values(), key=lambda g: -g["score"])
    return {"query": q, "total": len(results), "results": results}


@router.get("/scope-options")
def scope_options(db: Session = Depends(get_db)):
    """Folders and documents offered in the question scope picker."""
    from ..models import Folder
    from ..sync import display_name

    return {
        "folders": [{"id": f.id, "name": display_name(Path(f.path))} for f in db.query(Folder).order_by(Folder.path)],
        "documents": [
            {"id": d.id, "name": d.name, "folder": d.folder}
            for d in db.query(Document).filter_by(status="ready").order_by(Document.name)
        ],
    }
