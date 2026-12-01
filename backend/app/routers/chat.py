import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import export, rag, smalltalk
from ..config import get_settings
from ..db import SessionLocal, get_db
from ..i18n import t
from ..models import Conversation, Message, now
from ..search import index
from ..security import require_session
from .search import Scope, allowed_documents

router = APIRouter(prefix="/api", tags=["chat"], dependencies=[Depends(require_session)])
log = logging.getLogger("sourcia.chat")


def message_out(m: Message) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "citations": m.citations or [],
        "scope": m.scope,
        "answered": m.answered,
        "rating": m.rating,
        "rating_comment": m.rating_comment,
        "created_at": m.created_at,
    }


def _conversation(db: Session, conv_id: int) -> Conversation:
    conv = db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, t("conversation_not_found"))
    return conv


@router.get("/conversations")
def list_conversations(db: Session = Depends(get_db)):
    convs = db.query(Conversation).order_by(Conversation.pinned.desc(), Conversation.updated_at.desc()).limit(300)
    return [{"id": c.id, "title": c.title, "pinned": c.pinned, "updated_at": c.updated_at} for c in convs]


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: int, db: Session = Depends(get_db)):
    conv = _conversation(db, conv_id)
    return {"id": conv.id, "title": conv.title, "messages": [message_out(m) for m in conv.messages]}


@router.delete("/conversations/{conv_id}")
def delete_conversation(conv_id: int, db: Session = Depends(get_db)):
    db.delete(_conversation(db, conv_id))
    db.commit()
    return {"ok": True}


@router.get("/conversations/{conv_id}/export.md")
def export_markdown(conv_id: int, db: Session = Depends(get_db)):
    conv = _conversation(db, conv_id)
    return Response(
        export.to_markdown(conv, get_settings().company_name or t("default_company")),
        media_type="text/markdown; charset=utf-8",
    )


@router.get("/conversations/{conv_id}/export.pdf")
def export_pdf(conv_id: int, db: Session = Depends(get_db)):
    conv = _conversation(db, conv_id)
    return Response(
        export.to_pdf(conv, get_settings().company_name or t("default_company")), media_type="application/pdf"
    )


class RenameIn(BaseModel):
    title: str = Field(default="", max_length=255)
    pinned: bool | None = None


@router.patch("/conversations/{conv_id}")
def update_conversation(conv_id: int, body: RenameIn, db: Session = Depends(get_db)):
    conv = _conversation(db, conv_id)
    if body.title.strip():
        conv.title = body.title.strip()
    if body.pinned is not None:
        conv.pinned = body.pinned
    db.commit()
    return {"id": conv.id, "title": conv.title, "pinned": conv.pinned, "updated_at": conv.updated_at}


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    scope: Scope | None = None


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/chat")
async def ask(body: AskIn, request: Request, db: Session = Depends(get_db)):
    if not index.ready:
        raise HTTPException(503, t("index_loading"))
    question = body.question.strip()
    if body.conversation_id:
        conv = _conversation(db, body.conversation_id)
    else:
        conv = Conversation(title=question[:80])
        db.add(conv)
        db.commit()
    history = [{"role": m.role, "content": m.content} for m in conv.messages][-6:]
    scope = body.scope if body.scope and not body.scope.empty else None
    allowed = allowed_documents(db, scope)
    user_msg = Message(
        conversation_id=conv.id, role="user", content=question, scope=scope.model_dump() if scope else None
    )
    db.add(user_msg)
    conv.updated_at = now()
    db.commit()
    conv_id, conv_title, user_msg_id = conv.id, conv.title, user_msg.id

    async def events():
        started = time.monotonic()
        yield _sse("meta", {"conversation_id": conv_id, "title": conv_title, "user_message_id": user_msg_id})
        answer, sources, usage, failed = "", [], {"prompt": 0, "completion": 0}, False
        kind = smalltalk.intent(question)
        try:
            if kind:
                # "Hello", "what can you do?": not a question about the documents.
                with SessionLocal() as s:
                    answer = smalltalk.answer(kind, s)
                yield _sse("token", answer)
            else:
                query = await rag.standalone_question(question, history)
                with SessionLocal() as s:
                    retrieval = await rag.retrieve(s, query, allowed)
                if retrieval.relevant and retrieval.sources:
                    sources = retrieval.sources
                    yield _sse("sources", [src.as_dict() for src in sources])
                    async for delta in rag.answer_stream(question, history, sources, usage):
                        answer += delta
                        yield _sse("token", delta)
                        if await request.is_disconnected():
                            break
                else:
                    answer = t("not_found") if allowed is None else t("not_found_scope")
                    yield _sse("token", answer)
                if rag.is_refusal(answer):
                    # Never a dead end: what to try instead.
                    with SessionLocal() as s:
                        help_text = "\n\n" + smalltalk.not_found_help(s, [src.document for src in retrieval.sources])
                    answer += help_text
                    yield _sse("token", help_text)
        except Exception:
            log.exception("Error while generating the answer")
            failed = True
            answer = answer or t("service_unavailable")
            yield _sse("error", answer)

        refused = not kind and (rag.is_refusal(answer) or not sources)
        cited = rag.cited_numbers(answer)
        used = [s.as_dict() for s in sources if s.n in cited] or ([] if refused else [s.as_dict() for s in sources])
        with SessionLocal() as s:
            msg = Message(
                conversation_id=conv_id,
                role="assistant",
                content=answer,
                citations=[] if refused else used,
                answered=None if failed else not refused,
                latency_ms=int((time.monotonic() - started) * 1000),
                prompt_tokens=usage.get("prompt", 0),
                completion_tokens=usage.get("completion", 0),
            )
            s.add(msg)
            s.commit()
            yield _sse("done", message_out(msg))

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class FeedbackIn(BaseModel):
    useful: bool
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/messages/{msg_id}/feedback")
def feedback(msg_id: int, body: FeedbackIn, db: Session = Depends(get_db)):
    msg = db.get(Message, msg_id)
    if not msg or msg.role != "assistant":
        raise HTTPException(404, t("answer_not_found"))
    msg.rating = 1 if body.useful else -1
    msg.rating_comment = (body.comment or "").strip() or None
    db.commit()
    return message_out(msg)
