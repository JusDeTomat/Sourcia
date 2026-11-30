"""Outils en ligne de commande.

    python -m app.cli ask "Quelle est la procédure de retour ?"
    python -m app.cli eval questions.csv      # jeu de test : colonnes question;attendu
    python -m app.cli reindex                 # réindexe tous les documents

Pour `eval`, la colonne « attendu » contient des mots-clés séparés par « | » qui doivent apparaître
dans la réponse, ou « REFUS » si l'assistant doit répondre qu'il n'a pas trouvé l'information.
"""

import asyncio
import csv
import sys
import time

from . import rag
from .db import SessionLocal, init_db
from .ingest import worker
from .models import Document
from .search import index, normalize


async def _ask(question: str) -> tuple[str, list[rag.Source], float]:
    started = time.monotonic()
    with SessionLocal() as db:
        retrieval = await rag.retrieve(db, question)
    if not (retrieval.relevant and retrieval.sources):
        return rag.NOT_FOUND, [], time.monotonic() - started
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
    answer, sources, t = asyncio.run(_ask(question))
    print(answer, "\n")
    for s in sources:
        print(f"  [{s.n}] {s.label}")
    print(f"\n({t:.1f} s)")


def cmd_eval(path: str) -> None:
    _load()
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    ok = 0
    for row in rows:
        q, expected = row["question"], row.get("attendu", "").strip()
        answer, _, t = asyncio.run(_ask(q))
        if expected.upper() == "REFUS":
            good = rag.is_refusal(answer)
        else:
            good = not rag.is_refusal(answer) and all(
                normalize(k.strip()) in normalize(answer) for k in expected.split("|") if k.strip()
            )
        ok += good
        print(f"{'✓' if good else '✗'} ({t:4.1f} s) {q}")
    print(f"\n{ok}/{len(rows)} bonnes réponses ({ok / max(len(rows), 1):.0%})")


def cmd_reindex() -> None:
    init_db()
    with SessionLocal() as db:
        ids = [d.id for d in db.query(Document)]
    for i in ids:
        worker.process(i)
        print(".", end="", flush=True)
    print(f"\n{len(ids)} documents réindexés.")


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
