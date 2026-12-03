import csv
import io
from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..i18n import t
from ..models import Document, Message
from ..security import aware, require_session

router = APIRouter(prefix="/api/stats", tags=["stats"], dependencies=[Depends(require_session)])


def _pairs(db: Session, since: datetime):
    """(question, answer) pairs over the period."""
    msgs = db.query(Message).filter(Message.created_at >= since).order_by(Message.conversation_id, Message.id)
    last_q: dict[int, Message] = {}
    for m in msgs:
        if m.role == "user":
            last_q[m.conversation_id] = m
        elif m.conversation_id in last_q:
            yield last_q.pop(m.conversation_id), m


def _gaps(pairs: list) -> list:
    """Questions without a good answer: not found, or found not useful. One answered well afterwards (asked again
    in all the documents, or in other words that are the same) is not a gap in the documentation."""
    answered = {_same(q.content) for q, a in pairs if a.answered and a.rating != -1}
    return [(q, a) for q, a in pairs if (a.answered is False or a.rating == -1) and _same(q.content) not in answered]


def _same(question: str) -> str:
    return " ".join(question.lower().split()).rstrip(" ?")


@router.get("")
def stats(days: int = 30, db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=days)
    pairs = list(_pairs(db, since))
    rated = [a for _, a in pairs if a.rating is not None]
    unanswered = _gaps(pairs)
    doc_counts: Counter = Counter()
    for _, a in pairs:
        for doc_id in {c["document_id"] for c in a.citations or []}:
            doc_counts[doc_id] += 1
    docs = {d.id: d for d in db.query(Document).filter(Document.id.in_(list(doc_counts)))}
    latencies = sorted(a.latency_ms for _, a in pairs if a.latency_ms)

    per_day: Counter = Counter(aware(q.created_at).date().isoformat() for q, _ in pairs)
    timeline = []
    for i in range(days - 1, -1, -1):
        d = (datetime.now(UTC) - timedelta(days=i)).date().isoformat()
        timeline.append({"date": d, "count": per_day.get(d, 0)})

    return {
        "days": days,
        "questions": len(pairs),
        "answered_rate": (sum(1 for _, a in pairs if a.answered) / len(pairs)) if pairs else None,
        "satisfaction": (sum(1 for a in rated if a.rating == 1) / len(rated)) if rated else None,
        "rated": len(rated),
        "p95_latency_ms": latencies[int(len(latencies) * 0.95) - 1] if latencies else None,
        "tokens": sum(a.prompt_tokens + a.completion_tokens for _, a in pairs),
        "documents": db.query(Document).count(),
        "documents_error": db.query(Document).filter_by(status="error").count(),
        "timeline": timeline,
        "unanswered": [
            {
                "question": q.content,
                "date": q.created_at,
                "reason": "no_answer" if a.answered is False else "not_useful",
                "comment": a.rating_comment,
            }
            for q, a in reversed(unanswered[-50:])
        ],
        "top_documents": [
            {"id": doc_id, "name": docs[doc_id].path, "count": n}
            for doc_id, n in doc_counts.most_common(8)
            if doc_id in docs
        ],
    }


def _csv(rows: list[list], filename: str) -> StreamingResponse:
    buf = io.StringIO()
    buf.write("﻿")  # BOM so that Excel opens the file correctly
    w = csv.writer(buf, delimiter=";")
    w.writerows(rows)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/questions.csv")
def export_questions(days: int = 90, db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=days)
    rows = [t("csv_questions").split(";")]
    for q, a in _pairs(db, since):
        rows.append(
            [
                aware(q.created_at).strftime("%Y-%m-%d %H:%M"),
                q.content,
                t("yes") if a.answered else t("no"),
                {1: t("useful"), -1: t("not_useful")}.get(a.rating, ""),
                a.rating_comment or "",
                ", ".join(sorted({c["document"] for c in a.citations or []})),
                a.latency_ms or "",
            ]
        )
    return _csv(rows, "sourcia-questions.csv")


@router.get("/export/unanswered.csv")
def export_unanswered(days: int = 90, db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=days)
    rows = [t("csv_unanswered").split(";")]
    for q, a in _gaps(list(_pairs(db, since))):
        rows.append(
            [
                aware(q.created_at).strftime("%Y-%m-%d %H:%M"),
                q.content,
                t("reason_no_answer") if a.answered is False else t("reason_not_useful"),
                a.rating_comment or "",
            ]
        )
    return _csv(rows, "sourcia-unanswered-questions.csv")
