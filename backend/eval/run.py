"""Measures retrieval and answer quality on the evaluation corpus.

    cd backend && uv run python -m eval.run            # summary
    cd backend && uv run python -m eval.run -v         # with every failure
    cd backend && uv run python -m eval.run --holdout  # questions never used for tuning
    cd backend && uv run python -m eval.run --typos    # questions with spelling mistakes

Runs in a throwaway data folder, in search mode (no LLM), so the numbers measure Sourcia's own retrieval and
extractive answers. Metrics:
- doc@1 / doc@3: the expected document is the first / among the first three sources;
- passage: one of the retrieved passages contains every expected string;
- answer: the answer shown to the user contains every expected string (and is not a refusal);
- refusal: negative questions are refused, positive ones are not.
"""

import asyncio
import os
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="sourcia-eval-"))
os.environ.update(SOURCIA_DATA_DIR=str(DATA), SOURCIA_LANGUAGE=os.environ.get("EVAL_LANGUAGE", "en"))
# By default the bench measures search mode. To measure a real AI service, set for example
# EVAL_LLM_BASE_URL=http://localhost:11434/v1 EVAL_LLM_MODEL=qwen2.5:7b EVAL_EMBEDDING_MODEL=bge-m3
# (EVAL_LLM_MODEL empty = embeddings only, answers stay extractive).
os.environ.update(
    SOURCIA_LLM_BASE_URL=os.environ.get("EVAL_LLM_BASE_URL", ""),
    SOURCIA_LLM_MODEL=os.environ.get("EVAL_LLM_MODEL", ""),
    SOURCIA_EMBEDDING_MODEL=os.environ.get("EVAL_EMBEDDING_MODEL", ""),
    SOURCIA_LLM_API_KEY=os.environ.get("EVAL_LLM_API_KEY", ""),
)

from app import rag, sync  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.ingest import worker  # noqa: E402
from app.models import Document, Folder  # noqa: E402
from app.search import index, normalize  # noqa: E402


def contains_all(text: str, expected: list[str]) -> bool:
    t = normalize(text)
    return all(normalize(e) in t for e in expected)


def setup(corpus_module) -> None:
    init_db()
    root = DATA / "corpus" / "Company documents"
    corpus_module.build(root)
    with SessionLocal() as db:
        folder = Folder(path=str(root))
        db.add(folder)
        db.commit()
        folder_id = folder.id
    sync.scan(folder_id)
    with SessionLocal() as db:
        ids = [d.id for d in db.query(Document).filter_by(status="pending")]
    for i in ids:
        worker.process(i)
    while worker.backfill_embeddings():  # vectors, when an embedding model is set
        pass
    with SessionLocal() as db:
        errors = [(d.name, d.error) for d in db.query(Document).filter_by(status="error")]
        index.load(db)
    if errors:
        print("Indexing errors:", errors)


async def ask(question: str):
    with SessionLocal() as db:
        retrieval = await rag.retrieve(db, question)
    if not (retrieval.relevant and retrieval.sources):
        return retrieval, rag.t("not_found")
    answer = ""
    async for delta in rag.answer_stream(question, [], retrieval.sources, {}):
        answer += delta
    return retrieval, answer


def main(verbose: bool, questions, corpus_module) -> dict:
    setup(corpus_module)
    stats = defaultdict(lambda: defaultdict(int))
    failures = []
    started = time.monotonic()
    for item in questions:
        retrieval, answer = asyncio.run(ask(item["q"]))
        refused = rag.is_refusal(answer)
        names = [s.document for s in retrieval.sources]
        s = stats[item["kind"]]
        s["n"] += 1
        if item["doc"] is None:
            ok = refused
            s["refusal"] += ok
            if not ok:
                failures.append((item, "answered a negative question", names, answer))
            continue
        rank = names.index(item["doc"]) + 1 if item["doc"] in names else None
        s["doc@1"] += rank == 1
        s["doc@3"] += bool(rank and rank <= 3)
        passage = any(contains_all(src.text, item["expect"]) for src in retrieval.sources)
        s["passage"] += passage
        good = not refused and contains_all(answer, item["expect"])
        s["answer"] += good
        s["refusal"] += not refused
        if not good:
            why = (
                "refused"
                if refused
                else ("wrong document" if not rank else "passage missing" if not passage else "answer misses the fact")
            )
            failures.append((item, why, names, answer))

    total = defaultdict(int)
    print(f"\n{'kind':<11}{'n':>4}{'doc@1':>8}{'doc@3':>8}{'passage':>9}{'answer':>8}{'refusal':>9}")
    for kind, s in stats.items():
        for k, v in s.items():
            total[k] += v
        _row(kind, s)
    _row("ALL", total, stats["negative"]["n"])
    positives = total["n"] - stats["negative"]["n"]
    score = (total["answer"] + stats["negative"]["refusal"]) / total["n"]
    print(f"\nOverall score (correct answers + correct refusals): {score:.0%}   ({time.monotonic() - started:.1f} s)")
    if verbose:
        for item, why, names, answer in failures:
            print(
                f"\n✗ [{item['kind']}] {item['q']}\n  {why}; expected {item['doc']} {item['expect']}\n  sources: {names[:4]}"
            )
            print("  answer: " + " ".join(answer.split())[:220])
    return {"score": score, "positives": positives}


def _row(kind: str, s: dict, negatives: int = 0) -> None:
    n = s["n"]
    pos = n - negatives if kind == "ALL" else (0 if kind == "negative" else n)
    cell = lambda k, d: f"{s[k] / d:.0%}" if d else "-"  # noqa: E731
    print(
        f"{kind:<11}{n:>4}{cell('doc@1', pos):>8}{cell('doc@3', pos):>8}{cell('passage', pos):>9}{cell('answer', pos):>8}{cell('refusal', n):>9}"
    )


if __name__ == "__main__":
    from eval import corpus, holdout, questions, typos

    chosen = holdout.Q if "--holdout" in sys.argv else typos.Q if "--typos" in sys.argv else questions.Q
    result = main("-v" in sys.argv, chosen, corpus)
    print(f"SCORE={result['score']:.4f}")
