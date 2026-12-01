"""Command-line tools.

    python -m app.cli ask "What is the return procedure?"
    python -m app.cli eval questions.csv      # test set: question;expected columns
    python -m app.cli reindex                 # reindexes every document

For `eval`, the "expected" column holds keywords separated by "|" that must appear in the answer,
or "REFUSAL" when the assistant must say it could not find the information.
"""

import asyncio
import csv
import sys
import time

from . import rag
from .db import SessionLocal, init_db
from .i18n import t
from .ingest import worker
from .models import Document
from .search import index, normalize


async def _ask(question: str) -> tuple[str, list[rag.Source], float]:
    started = time.monotonic()
    with SessionLocal() as db:
        retrieval = await rag.retrieve(db, question)
    if not (retrieval.relevant and retrieval.sources):
        return t("not_found"), [], time.monotonic() - started
    answer = ""
    async for delta in rag.answer_stream(question, [], retrieval.sources, {}):
        answer += delta
    return answer, retrieval.sources, time.monotonic() - started


def _load() -> None:
    init_db()
    with SessionLocal() as db:
        index.load(db)


def cmd_ask(question: str) -> None:
    _load()
    answer, sources, elapsed = asyncio.run(_ask(question))
    print(answer, "\n")
    for s in sources:
        print(f"  [{s.n}] {s.label}")
    print(f"\n({elapsed:.1f} s)")


def cmd_eval(path: str) -> None:
    _load()
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    ok = 0
    for row in rows:
        q, expected = row["question"], row.get("expected", "").strip()
        answer, _, elapsed = asyncio.run(_ask(q))
        if expected.upper() == "REFUSAL":
            good = rag.is_refusal(answer)
        else:
            good = not rag.is_refusal(answer) and all(
                normalize(k.strip()) in normalize(answer) for k in expected.split("|") if k.strip()
            )
        ok += good
        print(f"{'OK ' if good else 'BAD'} ({elapsed:4.1f} s) {q}")
    print(f"\n{ok}/{len(rows)} correct answers ({ok / max(len(rows), 1):.0%})")


def cmd_reindex() -> None:
    init_db()
    with SessionLocal() as db:
        ids = [d.id for d in db.query(Document)]
    for i in ids:
        worker.process(i)
        print(".", end="", flush=True)
    while worker.backfill_embeddings():
        print("~", end="", flush=True)
    print(f"\n{len(ids)} documents reindexed.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
    elif sys.argv[1] == "ask":
        cmd_ask(" ".join(sys.argv[2:]))
    elif sys.argv[1] == "eval":
        cmd_eval(sys.argv[2])
    elif sys.argv[1] == "reindex":
        cmd_reindex()
    else:
        print(__doc__)
