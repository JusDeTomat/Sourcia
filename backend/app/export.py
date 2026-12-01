"""Exports a conversation as Markdown or PDF (answers and sources)."""

import html
import io
import re

import pymupdf

from .i18n import t
from .models import Conversation
from .security import aware


def _location(c: dict) -> str:
    return t("page_short", n=c["page"]) if c.get("page") else (c.get("section") or "")


def to_markdown(conv: Conversation, company: str) -> str:
    out = [f"# {conv.title}", "", f"*{t('export_conversation')} — {company} — {aware(conv.created_at):%Y-%m-%d}*", ""]
    for m in conv.messages:
        if m.role == "user":
            out += [f"## {m.content}", ""]
            continue
        out += [m.content, ""]
        if m.citations:
            out.append(f"**{t('export_sources')}**")
            out += [f"{c['n']}. {c['document']}" + (f" — {_location(c)}" if _location(c) else "") for c in m.citations]
            out.append("")
    out.append(f"_{t('export_footer')}_")
    return "\n".join(out)


def _inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return re.sub(r"\[(\d{1,2})\]", r"<sup>[\1]</sup>", text)


def _md_to_html(md: str) -> str:
    parts, items = [], []
    for line in md.split("\n"):
        bullet = re.match(r"\s*[-*•]\s+(.*)", line)
        if bullet:
            items.append(f"<li>{_inline(bullet.group(1))}</li>")
            continue
        if items:
            parts.append("<ul>" + "".join(items) + "</ul>")
            items = []
        if line.strip():
            parts.append(f"<p>{_inline(line.strip())}</p>")
    if items:
        parts.append("<ul>" + "".join(items) + "</ul>")
    return "".join(parts)


CSS = """
body { font-family: sans-serif; font-size: 10.5pt; color: #18181b; line-height: 1.45; }
h1 { font-size: 16pt; margin: 0 0 2pt 0; }
.meta { color: #71717a; font-size: 9pt; margin-bottom: 14pt; }
.q { font-weight: bold; font-size: 11.5pt; margin: 16pt 0 6pt 0; color: #1f3a5f; }
.src { color: #52525b; font-size: 9pt; margin-top: 4pt; }
.foot { color: #a1a1aa; font-size: 8.5pt; margin-top: 20pt; }
"""


def to_pdf(conv: Conversation, company: str) -> bytes:
    body = [
        f"<h1>{html.escape(conv.title)}</h1>",
        f"<div class='meta'>{html.escape(company)} — {aware(conv.created_at):%Y-%m-%d}</div>",
    ]
    for m in conv.messages:
        if m.role == "user":
            body.append(f"<div class='q'>{html.escape(m.content)}</div>")
            continue
        body.append(_md_to_html(m.content))
        if m.citations:
            srcs = "<br/>".join(
                html.escape(f"[{c['n']}] {c['document']}" + (f" — {_location(c)}" if _location(c) else ""))
                for c in m.citations
            )
            body.append(f"<div class='src'>{t('export_sources')}:<br/>{srcs}</div>")
    body.append(f"<div class='foot'>{t('export_footer')}</div>")

    story = pymupdf.Story(html="".join(body), user_css=CSS)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    rect, where = pymupdf.paper_rect("a4"), pymupdf.paper_rect("a4") + (56, 56, -56, -56)  # noqa: RUF005 (Rect arithmetic)
    more = True
    while more:
        dev = writer.begin_page(rect)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()
