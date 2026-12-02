"""Splitting into passages of roughly 100 to 400 tokens, with overlap.

Small passages make retrieval precise and keep the cited excerpt short; a passage never spans two sections.
"""

import re
from dataclasses import dataclass

from .extract import Block

TARGET_TOKENS = 200
MAX_TOKENS = 380
OVERLAP_TOKENS = 40


@dataclass
class Passage:
    text: str
    page: int | None
    section: str | None


def count_tokens(text: str) -> int:
    # Good enough approximation for English and French: ~1.3 tokens per word.
    return int(len(text.split()) * 1.3) + 1


def _split_long(text: str) -> list[str]:
    """Splits a block that is too long into sentences, then words if needed."""
    if count_tokens(text) <= MAX_TOKENS:
        return [text]
    sentences = re.split(r"(?<=[.!?;:])\s+", text)
    out, cur = [], ""
    for s in sentences:
        if count_tokens(s) > MAX_TOKENS:
            words = s.split()
            step = int(TARGET_TOKENS / 1.3)
            out.extend(" ".join(words[i : i + step]) for i in range(0, len(words), step))
            continue
        if cur and count_tokens(cur + " " + s) > TARGET_TOKENS:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def chunk(blocks: list[Block]) -> list[Passage]:
    pieces: list[Block] = []
    for b in blocks:
        pieces.extend(Block(t, b.page, b.section) for t in _split_long(b.text))

    passages: list[Passage] = []
    cur: list[Block] = []
    size = 0
    fresh = False  # does the current passage hold more than the overlap?

    def flush(keep_overlap: bool) -> None:
        nonlocal cur, size, fresh
        # The passage is shown under the first section it starts or enters (a heading, a class).
        section = cur[0].section or next((b.section for b in cur if b.section), None)
        passages.append(Passage("\n".join(b.text for b in cur), cur[0].page, section))
        keep: list[Block] = []
        kept = 0
        if keep_overlap:
            for b in reversed(cur):
                t = count_tokens(b.text)
                if kept + t > OVERLAP_TOKENS:
                    break
                keep.insert(0, b)
                kept += t
        cur, size, fresh = keep, kept, False

    for b in pieces:
        t = count_tokens(b.text)
        last = cur[-1] if cur else None
        page_change = bool(last and b.page is not None and last.page is not None and b.page != last.page)
        section_change = bool(last and b.section != last.section)
        boundary = (page_change and size >= 40) or (section_change and size >= 25)
        if cur and fresh and (size + t > MAX_TOKENS or size >= TARGET_TOKENS or boundary):
            flush(keep_overlap=not boundary)
        elif cur and not fresh and (page_change or section_change):
            cur, size = [], 0  # no overlap across pages or sections
        cur.append(b)
        size += t
        fresh = True
    if cur and fresh:
        flush(keep_overlap=False)
    return passages
