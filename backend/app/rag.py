"""Answer pipeline: optional follow-up rewriting → hybrid search → grounded, cited generation."""

import re
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from . import llm
from .config import get_settings
from .i18n import all_translations, t
from .models import Chunk, Document
from .search import index, normalize, query_terms, tokenize

# Questions whose answer is a number, a date or a duration.
NUMBER_QUESTION = re.compile(
    r"\b(how (much|many|long|often|fast|soon)|when|what time|which date|price|cost|rate|delay|deadline|"
    r"combien|quand|quelle heure|quelle date|prix|tarif|cout|delai|duree)\b"
)

# Minimum weighted share of the question's topic words that the best passage must contain (see SearchIndex.coverage).
# Calibrated on the evaluation set (backend/eval): below it, the documents most likely do not answer the question.
MIN_COVERAGE = 0.33
MIN_COVERAGE_LLM = 0.2  # with an LLM, borderline passages are sent and the model refuses if they do not answer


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
        from .ingest.extract import CODE

        if self.page and self.extension in CODE:  # for source code, `page` is the first line
            loc = " — ".join(x for x in (self.section, t("line_short", n=self.page)) if x)
        else:
            loc = t("page_short", n=self.page) if self.page else (self.section or "")
        return f"{self.document}" + (f" — {loc}" if loc else "")


@dataclass
class Retrieval:
    query: str
    sources: list[Source] = field(default_factory=list)
    relevant: bool = False


async def standalone_question(question: str, history: list[dict]) -> str:
    """Turns a follow-up question ("and for range Y?") into a standalone question."""
    if not history:
        return question
    last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    if not get_settings().llm_enabled:
        return f"{last_user} {question}" if len(question.split()) < 8 else question
    employee = t("employee")
    convo = "\n".join(f"{employee if m['role'] == 'user' else 'Assistant'}: {m['content'][:500]}" for m in history[-4:])
    try:
        rewritten = await llm.complete(
            [
                {"role": "system", "content": t("rewrite_prompt")},
                {"role": "user", "content": f"{convo}\n{employee}: {question}"},
            ],
            max_tokens=120,
        )
        return rewritten.strip('\u00ab\u00bb "') or question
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
        # The LLM decides; refuse upfront only when nothing resembles the question.
        result.relevant = best_cov >= MIN_COVERAGE_LLM or best_sim >= s.min_similarity
    else:
        result.relevant = best_cov >= MIN_COVERAGE or best_sim >= max(s.min_similarity, 0.6)
    return result


def build_messages(question: str, history: list[dict], sources: list[Source], scoped: bool = False) -> list[dict]:
    """`scoped`: the question is limited to documents or folders chosen by the user."""
    s = get_settings()
    extracts = "\n\n".join(f"[{src.n}] {src.label}\n{src.text}" for src in sources)
    messages = [
        {
            "role": "system",
            "content": t(
                "system_prompt",
                company=s.company_name or t("default_company"),
                not_found=t("not_found_scope" if scoped else "not_found"),
            ),
        }
    ]
    messages += [{"role": m["role"], "content": m["content"][:1500]} for m in history[-6:]]
    messages.append({"role": "user", "content": f"{t('excerpts')}:\n\n{extracts}\n\n{t('question')}: {question}"})
    return messages


def _units(text: str) -> list[str]:
    """Answer candidates: each line, or for long lines every pair of consecutive sentences.
    Table rows ("Header : value | ...") are kept whole."""
    out = []
    for line in (ln.strip() for ln in text.split("\n")):
        if not line:
            continue
        if " | " in line or len(line) < 220:
            out.append(line)
            continue
        sentences = [p for p in re.split(r"(?<=[a-z0-9)%][.!?;])\s+(?=[A-Z\u00c0-\u00dd0-9])", line) if p.strip()]
        if len(sentences) == 1:
            out.append(line)
        out.extend(" ".join(sentences[i : i + 2]) for i in range(len(sentences) - 1))
    return out


def best_sentences(sources: list[Source], query: str, limit: int = 2) -> list[tuple[Source, str]]:
    """The lines or sentences of the retrieved passages that answer the question best."""
    qterms = index.expand(query_terms(query))
    wants_number = bool(NUMBER_QUESTION.search(normalize(query)))
    candidates = []
    for rank, src in enumerate(sources):
        # Words of the document title and section heading are context shared by all its sentences
        # ("company car" in "Company vehicle policy"): the best sentence is the one answering the rest.
        context = Counter(tokenize(f"{src.document.rsplit('.', 1)[0]} {src.section or ''}"))
        units = _units(src.text)
        for pos, unit in enumerate(units):
            score = index.coverage(qterms, Counter(tokenize(unit)) + context)
            if len(unit.split()) <= 5 and not re.search(r"\d", unit):
                # A heading alone does not answer: what follows it does.
                if pos + 1 < len(units):
                    unit = f"{unit}: {units[pos + 1]}" if not unit.endswith(":") else f"{unit} {units[pos + 1]}"
                else:
                    score *= 0.5
            if wants_number and re.search(r"\d", unit):
                score *= 1.3
            candidates.append((score * (1 - 0.04 * rank), rank, pos, unit, src))
    if not candidates:
        return []
    best = max(c[0] for c in candidates)
    if best <= 0:
        return []
    chosen = []
    for c in sorted(candidates, key=lambda c: (-c[0], c[1], c[2])):
        if c[0] < 0.75 * best or len(chosen) == limit:
            break
        if any(c[3] in d[3] or d[3] in c[3] for d in chosen):
            continue  # overlapping sentence pairs
        chosen.append(c)
    return [(c[4], c[3]) for c in sorted(chosen, key=lambda c: (c[1], c[2]))]


NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def focus(passage: str, answer: str, limit: int = 4) -> list[str]:
    """The sentences (or lines) of a passage that an answer relies on: the preview highlights only them,
    not the whole passage. Empty when nothing stands out (the whole passage is then shown)."""
    said = set(tokenize(answer))
    numbers = set(NUMBER.findall(answer))
    scored = []
    for pos, unit in enumerate(_units(passage)):
        terms = set(tokenize(unit))
        if not terms:
            continue
        shared = terms & said
        figures = set(NUMBER.findall(unit)) & numbers  # a price, a delay: the strongest sign of use
        if len(shared) < 2 and not figures:
            continue
        scored.append(((len(shared) + 2 * len(figures)) / len(terms) ** 0.5, pos, unit))
    if not scored:
        return []
    best = max(s for s, _, _ in scored)
    chosen = sorted((c for c in scored if c[0] >= 0.6 * best), key=lambda c: -c[0])[:limit]
    return [unit for _, _, unit in sorted(chosen, key=lambda c: c[1])]


def extractive_answer(sources: list[Source], query: str = "") -> str:
    """Answer without an LLM: the sentences of the retrieved passages that best match the question."""
    chosen = best_sentences(sources, query)
    if not chosen:
        return t("not_found")
    lines = [t("extractive_intro"), ""]
    for src, sentence in chosen:
        sentence = re.sub(r"^\s*[-*\u2022]\s+", "", sentence)  # the answer already lists it as a bullet
        excerpt = sentence if len(sentence) < 400 else sentence[:400].rsplit(" ", 1)[0] + "…"
        lines.append(f"- {excerpt} [{src.n}]")
    return "\n".join(lines)


def cited_numbers(answer: str) -> list[int]:
    return sorted({int(n) for n in re.findall(r"\[(\d{1,2})\]", answer)})


# A small local model often says "not found" in its own words ("… are not mentioned in the documents provided"):
# a negation right before a word about the information missing, in an answer of one short sentence.
PARAPHRASED_REFUSAL = re.compile(
    r"\b(pas|aucunement|nulle part|not|no)\s+(\w+\s+){0,2}"
    r"(mentionn|précis|indiqu|fourni|trouv|spécifi|détaill|évoqu|abord|mention|specif|indicat|provid|found|detail)"
    r"|\baucune? (information|mention|précision|indication|donnée)"
    r"|\b(does|do) ?(not|n't) (mention|specify|say|contain|provide)",
)
SHORT_REFUSAL = 220  # characters, citations left out: a longer answer gives information besides what is missing


def is_refusal(answer: str) -> bool:
    """The answer is the "not found" sentence: it opens the answer, or says it in other words in a short answer.
    A partial answer that says what is missing further on is still an answer (its sources are kept)."""
    text = answer.replace("\u2019", "'").lower().lstrip(" \n\t«\"'*_>")
    refusals = all_translations("not_found") + all_translations("not_found_scope")
    # Compare on the beginning of the sentence, which the model may follow with punctuation or a quote.
    if any(text.startswith(r.replace("\u2019", "'").lower()[:35]) for r in refusals):
        return True
    bare = re.sub(r"\s*\[\d{1,2}\]", "", text).strip()
    one_sentence = len(re.split(r"(?<=[.!?])\s+", bare)) == 1
    return one_sentence and len(bare) <= SHORT_REFUSAL and bool(PARAPHRASED_REFUSAL.search(bare))


async def answer_stream(
    question: str, history: list[dict], sources: list[Source], usage: dict, scoped: bool = False
) -> AsyncIterator[str]:
    if not get_settings().llm_enabled:
        yield extractive_answer(sources, question)
        return
    async for delta in llm.stream(build_messages(question, history, sources, scoped), usage):
        yield delta
