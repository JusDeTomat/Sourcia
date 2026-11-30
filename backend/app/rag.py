"""Chaîne de réponse : reformulation éventuelle → recherche hybride → génération sourcée."""

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from . import llm
from .config import get_settings
from .models import Chunk, Document
from .search import index, tokenize

NOT_FOUND = "Je n'ai pas trouvé cette information dans vos documents."

SYSTEM_PROMPT = """Tu es DocPME, l'assistant documentaire interne de {company}.
Tu réponds aux questions des salariés en français, uniquement à partir des extraits de documents fournis.

Règles strictes :
- N'utilise aucune connaissance extérieure aux extraits. N'invente jamais.
- Après chaque information, cite l'extrait utilisé avec son numéro entre crochets, par exemple [1] ou [2][3].
- Si les extraits ne permettent pas de répondre, réponds exactement : « {not_found} » et rien d'autre.
- Si l'information n'est que partielle, donne ce que disent les extraits et précise ce qui manque.
- Sois clair et concis : phrases courtes, listes à puces pour les étapes, **gras** pour les valeurs importantes."""


@dataclass
class Source:
    n: int
    chunk_id: int
    document_id: int
    document: str
    extension: str
    page: int | None
    section: str | None
    text: str

    def as_dict(self) -> dict:
        return {
            "n": self.n,
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "document": self.document,
            "extension": self.extension,
            "page": self.page,
            "section": self.section,
            "text": self.text,
        }

    @property
    def label(self) -> str:
        loc = f"p. {self.page}" if self.page else (self.section or "")
        return f"{self.document}" + (f" — {loc}" if loc else "")


@dataclass
class Retrieval:
    query: str
    sources: list[Source] = field(default_factory=list)
    relevant: bool = False


async def standalone_question(question: str, history: list[dict]) -> str:
    """Transforme une question de suivi (« et pour la gamme Y ? ») en question autonome."""
    if not history:
        return question
    last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    if not get_settings().llm_enabled:
        return f"{last_user} {question}" if len(question.split()) < 8 else question
    convo = "\n".join(f"{'Salarié' if m['role'] == 'user' else 'Assistant'} : {m['content'][:500]}" for m in history[-4:])
    try:
        rewritten = await llm.complete(
            [
                {
                    "role": "system",
                    "content": "Reformule la dernière question du salarié en une question autonome et complète, "
                    "en français, sans y répondre. Renvoie uniquement la question.",
                },
                {"role": "user", "content": f"{convo}\nSalarié : {question}"},
            ],
            max_tokens=120,
        )
        return rewritten.strip("« »\"") or question
    except Exception:  # noqa: BLE001
        return f"{last_user} {question}"


async def retrieve(db: Session, query: str, allowed: set[int] | None = None) -> Retrieval:
    s = get_settings()
    qvec = await llm.embed_query(query)
    hits = index.search(query, qvec, k=s.top_k, allowed=allowed)
    result = Retrieval(query=query)
    if not hits:
        return result

    chunks = {c.id: c for c in db.query(Chunk).filter(Chunk.id.in_([h.chunk_id for h in hits]))}
    docs = {d.id: d for d in db.query(Document).filter(Document.id.in_({h.document_id for h in hits}))}
    for h in hits:
        c, d = chunks.get(h.chunk_id), docs.get(h.document_id)
        if not c or not d or d.status != "ready":
            continue
        result.sources.append(
            Source(len(result.sources) + 1, c.id, d.id, d.name, d.extension, c.page, c.section, c.text)
        )

    best_cov = max((h.keyword_coverage for h in hits), default=0)
    best_sim = max((h.similarity or 0 for h in hits), default=0)
    if s.llm_enabled:
        # Le LLM tranche ; on ne refuse d'emblée que si rien ne ressemble à la question.
        result.relevant = best_cov >= 0.25 or best_sim >= s.min_similarity
    else:
        result.relevant = best_cov >= 0.3 or best_sim >= max(s.min_similarity, 0.6)
    return result


def build_messages(question: str, history: list[dict], sources: list[Source]) -> list[dict]:
    s = get_settings()
    extracts = "\n\n".join(f"[{src.n}] {src.label}\n{src.text}" for src in sources)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(company=s.company_name, not_found=NOT_FOUND)}
    ]
    for m in history[-6:]:
        messages.append({"role": m["role"], "content": m["content"][:1500]})
    messages.append(
        {"role": "user", "content": f"Extraits des documents :\n\n{extracts}\n\nQuestion : {question}"}
    )
    return messages


def _best_lines(text: str, query: str, limit: int = 2) -> tuple[list[str], int]:
    """Lignes (ou phrases) du passage qui contiennent le plus de termes de la question."""
    terms = set(tokenize(query))
    units = []
    for line in text.split("\n"):
        units.extend(re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý0-9])", line) if len(line) > 300 else [line])
    scored = [(len(terms & set(tokenize(u))), i, u.strip()) for i, u in enumerate(units) if u.strip()]
    best = sorted(scored, key=lambda x: (-x[0], x[1]))[:limit]
    top = best[0][0] if best else 0
    return [u for _, _, u in sorted((x for x in best if x[0] > 0), key=lambda x: x[1])], top


def extractive_answer(sources: list[Source], query: str = "") -> str:
    """Réponse sans LLM : on présente les lignes les plus pertinentes des meilleurs passages."""
    lines = ["Voici ce que j'ai trouvé dans vos documents :", ""]
    shown = 0
    for src in sources:
        best, score = _best_lines(src.text, query)
        if not best or (shown and score < 2):
            continue
        for line in best:
            excerpt = line if len(line) < 350 else line[:350].rsplit(" ", 1)[0] + "…"
            lines.append(f"- {excerpt} [{src.n}]")
        shown += 1
        if shown == 2:
            break
    if not shown:
        return NOT_FOUND
    return "\n".join(lines)


def cited_numbers(answer: str) -> list[int]:
    return sorted({int(n) for n in re.findall(r"\[(\d{1,2})\]", answer)})


def is_refusal(answer: str) -> bool:
    return "n'ai pas trouvé cette information" in answer.replace("’", "'").lower()


async def answer_stream(question: str, history: list[dict], sources: list[Source], usage: dict) -> AsyncIterator[str]:
    if not get_settings().llm_enabled:
        yield extractive_answer(sources, question)
        return
    async for delta in llm.stream(build_messages(question, history, sources), usage):
        yield delta
