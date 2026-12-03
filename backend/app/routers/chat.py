import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from fastapi import APIRouter, Depends, HTTPException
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
    return [
        {"id": c.id, "title": c.title, "pinned": c.pinned, "updated_at": c.updated_at, "generating": c.id in running}
        for c in convs
    ]


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: int, db: Session = Depends(get_db)):
    conv = _conversation(db, conv_id)
    return {
        "id": conv.id,
        "title": conv.title,
        "messages": [message_out(m) for m in conv.messages],
        "generating": conv.id in running,  # an answer is being written: follow it with /stream
    }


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


@dataclass
class Generation:
    """An answer being written. It runs in the background, independently of the page that asked: leaving the
    conversation does not stop it, and the page follows it again when it comes back (see follow())."""

    conversation_id: int
    events: list[tuple[str, object]] = field(default_factory=list)  # everything sent so far, to replay
    listeners: set[asyncio.Queue] = field(default_factory=set)
    stopped: bool = False  # the Stop button
    task: asyncio.Task | None = None

    def emit(self, event: str, data) -> None:
        self.events.append((event, data))
        for queue in list(self.listeners):
            queue.put_nowait((event, data))


running: dict[int, Generation] = {}  # conversation id -> answer being written


async def follow(gen: Generation) -> AsyncIterator[str]:
    """The events of an answer: those already sent, then the next ones until the answer is saved."""
    queue: asyncio.Queue = asyncio.Queue()
    replay = list(gen.events)
    gen.listeners.add(queue)  # (no await between the copy and the subscription: no event is lost or doubled)
    try:
        for event, data in replay:
            yield _sse(event, data)
            if event == "done":
                return
        while True:
            event, data = await queue.get()
            yield _sse(event, data)
            if event == "done":
                return
    finally:
        gen.listeners.discard(queue)


async def _generate(gen: Generation, question: str, history: list[dict], allowed, title: str, user_msg_id: int) -> None:
    conv_id = gen.conversation_id
    started = time.monotonic()
    gen.emit("meta", {"conversation_id": conv_id, "title": title, "user_message_id": user_msg_id})
    answer, sources, usage, failed = "", [], {"prompt": 0, "completion": 0}, False
    kind = smalltalk.intent(question)
    try:
        if kind:
            # "Hello", "what can you do?": not a question about the documents.
            with SessionLocal() as s:
                answer = smalltalk.answer(kind, s)
            gen.emit("token", answer)
        else:
            query = await rag.standalone_question(question, history)
            with SessionLocal() as s:
                retrieval = await rag.retrieve(s, query, allowed)
            if retrieval.relevant and retrieval.sources:
                sources = retrieval.sources
                gen.emit("sources", [src.as_dict() for src in sources])
                async for delta in rag.answer_stream(question, history, sources, usage, scoped=allowed is not None):
                    answer += delta
                    gen.emit("token", delta)
                    if gen.stopped:
                        break
            else:
                answer = t("not_found") if allowed is None else t("not_found_scope")
                gen.emit("token", answer)
            if rag.is_refusal(answer):
                # Never a dead end: what to try instead.
                with SessionLocal() as s:
                    help_text = "\n\n" + smalltalk.not_found_help([src.document for src in retrieval.sources])
                answer += help_text
                gen.emit("token", help_text)
    except Exception:
        log.exception("Error while generating the answer")
        failed = True
        answer = answer or t("service_unavailable")
        gen.emit("error", answer)

    try:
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
            conv = s.get(Conversation, conv_id)
            if conv:
                conv.updated_at = now()
            s.commit()
            gen.emit("done", message_out(msg))
    finally:
        running.pop(conv_id, None)


def _stream(gen: Generation) -> StreamingResponse:
    return StreamingResponse(
        follow(gen), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post("/chat")
async def ask(body: AskIn, db: Session = Depends(get_db)):
    if not index.ready:
        raise HTTPException(503, t("index_loading"))
    question = body.question.strip()
    if body.conversation_id:
        conv = _conversation(db, body.conversation_id)
        if conv.id in running:
            raise HTTPException(409, t("answer_in_progress"))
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

    gen = Generation(conv.id)
    running[conv.id] = gen
    # The answer is written in the background: the page that asked only follows it.
    gen.task = asyncio.create_task(_generate(gen, question, history, allowed, conv.title, user_msg.id))
    return _stream(gen)


@router.get("/conversations/{conv_id}/stream")
async def follow_answer(conv_id: int):
    """Follows again the answer being written (the page came back to the conversation)."""
    gen = running.get(conv_id)
    if not gen:
        raise HTTPException(404, t("no_answer_in_progress"))
    return _stream(gen)


@router.post("/conversations/{conv_id}/stop")
def stop_answer(conv_id: int):
    """The Stop button: the answer ends where it is, and is saved."""
    if gen := running.get(conv_id):
        gen.stopped = True
    return {"ok": True}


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
