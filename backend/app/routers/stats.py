import csv
import io
from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Conversation, Document, Message, User
from ..security import admin_user, aware

router = APIRouter(prefix="/api/stats", tags=["stats"])


def _pairs(db: Session, since: datetime):
    """Couples (question, réponse) sur la période."""
    msgs = (
        db.query(Message, Conversation.user_id)
        .join(Conversation)
        .filter(Message.created_at >= since)
        .order_by(Message.conversation_id, Message.id)
        .all()
    )
    last_q: dict[int, Message] = {}
    for m, uid in msgs:
        if m.role == "user":
            last_q[m.conversation_id] = m
        elif m.conversation_id in last_q:
            yield last_q.pop(m.conversation_id), m, uid


@router.get("")
def stats(days: int = 30, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=days)
    pairs = list(_pairs(db, since))
    rated = [a for _, a, _ in pairs if a.rating is not None]
    unanswered = [(q, a) for q, a, _ in pairs if a.answered is False or a.rating == -1]
    doc_counts: Counter = Counter()
    for _, a, _ in pairs:
        for doc_id in {c["document_id"] for c in a.citations or []}:
            doc_counts[doc_id] += 1
    docs = {d.id: d for d in db.query(Document).filter(Document.id.in_(list(doc_counts)))}
    latencies = sorted(a.latency_ms for _, a, _ in pairs if a.latency_ms)
    weekly_users = {uid for q, _, uid in pairs if aware(q.created_at) >= datetime.now(UTC) - timedelta(days=7)}

    per_day: Counter = Counter(aware(q.created_at).date().isoformat() for q, _, _ in pairs)
    timeline = []
    for i in range(days - 1, -1, -1):
        d = (datetime.now(UTC) - timedelta(days=i)).date().isoformat()
        timeline.append({"date": d, "count": per_day.get(d, 0)})

    return {
        "days": days,
        "questions": len(pairs),
        "answered_rate": (sum(1 for _, a, _ in pairs if a.answered) / len(pairs)) if pairs else None,
        "satisfaction": (sum(1 for a in rated if a.rating == 1) / len(rated)) if rated else None,
        "rated": len(rated),
        "weekly_active_users": len(weekly_users),
        "active_users_total": db.query(User).filter_by(active=True).count(),
        "p95_latency_ms": latencies[int(len(latencies) * 0.95) - 1] if latencies else None,
        "tokens": sum(a.prompt_tokens + a.completion_tokens for _, a, _ in pairs),
        "documents": db.query(Document).count(),
        "documents_error": db.query(Document).filter_by(status="error").count(),
        "timeline": timeline,
        "unanswered": [
            {
                "question": q.content,
                "date": q.created_at,
                "reason": "Pas de réponse" if a.answered is False else "Jugée pas utile",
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
    buf.write("﻿")  # BOM pour l'ouverture correcte dans Excel
    w = csv.writer(buf, delimiter=";")
    w.writerows(rows)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/questions.csv")
def export_questions(days: int = 90, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=days)
    rows = [["date", "question", "reponse_trouvee", "note", "commentaire", "sources", "temps_ms"]]
    for q, a, _ in _pairs(db, since):
        rows.append([
            aware(q.created_at).strftime("%Y-%m-%d %H:%M"),
            q.content,
            "oui" if a.answered else "non",
            {1: "utile", -1: "pas utile"}.get(a.rating, ""),
            a.rating_comment or "",
            ", ".join(sorted({c["document"] for c in a.citations or []})),
            a.latency_ms or "",
        ])
    return _csv(rows, "docpme-questions.csv")


@router.get("/export/unanswered.csv")
def export_unanswered(days: int = 90, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    since = datetime.now(UTC) - timedelta(days=days)
    rows = [["date", "question", "motif", "commentaire"]]
    for q, a, _ in _pairs(db, since):
        if a.answered is False or a.rating == -1:
            rows.append([
                aware(q.created_at).strftime("%Y-%m-%d %H:%M"),
                q.content,
                "pas de réponse" if a.answered is False else "jugée pas utile",
                a.rating_comment or "",
            ])
    return _csv(rows, "docpme-questions-sans-reponse.csv")
