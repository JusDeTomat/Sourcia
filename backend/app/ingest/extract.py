"""Text extraction, keeping the page (PDF) or the section (DOCX, XLSX, MD) of every block."""

import io
import re
from dataclasses import dataclass

from ..i18n import t

SUPPORTED = {"pdf", "docx", "xlsx", "txt", "md"}


class ExtractionError(Exception):
    pass


@dataclass
class Block:
    """A paragraph (or a table row) with its location."""

    text: str
    page: int | None = None
    section: str | None = None


def extract(data: bytes, extension: str) -> tuple[list[Block], int]:
    """Returns the text blocks and the page count (0 when not applicable)."""
    ext = extension.lower()
    try:
        if ext == "pdf":
            return _pdf(data)
        if ext == "docx":
            return _docx(data), 0
        if ext == "xlsx":
            return _xlsx(data), 0
        if ext in ("txt", "md"):
            return _text(data, markdown=ext == "md"), 0
    except ExtractionError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ExtractionError(t("corrupt_file", error=exc.__class__.__name__)) from exc
    raise ExtractionError(t("unsupported_format", ext=ext))


def _paragraphs(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\x00", "")
    parts = re.split(r"\n\s*\n", text)
    out = []
    for p in parts:
        p = re.sub(r"[ \t]+", " ", p)
        p = re.sub(r"-\n(\w)", r"\1", p)  # end-of-line hyphenation
        p = re.sub(r"\s*\n\s*", " ", p).strip()
        if p:
            out.append(p)
    return out


def _pdf(data: bytes) -> tuple[list[Block], int]:
    import pymupdf

    blocks: list[Block] = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ExtractionError(t("pdf_password"))
        pages = doc.page_count
        for i, page in enumerate(doc, start=1):
            for para in _paragraphs(page.get_text("text", sort=True)):
                blocks.append(Block(para, page=i))
    if not blocks:
        raise ExtractionError(t("pdf_no_text"))
    return blocks, pages


def _docx(data: bytes) -> list[Block]:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(io.BytesIO(data))
    blocks: list[Block] = []
    section: str | None = None
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, d)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "").lower() if p.style is not None else ""
            if style.startswith(("heading", "title", "titre")):  # English and French Word style names
                section = text[:255]
            blocks.append(Block(text, section=section))
        elif tag == "tbl":
            table = Table(child, d)
            rows = [[c.text.strip() for c in r.cells] for r in table.rows]
            blocks.extend(Block(line, section=section) for line in _table_lines(rows))
    if not blocks:
        raise ExtractionError(t("empty_document"))
    return blocks


def _xlsx(data: bytes) -> list[Block]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    blocks: list[Block] = []
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = ["" if v is None else str(v).strip() for v in row]
            if any(cells):
                rows.append(cells)
        blocks.extend(Block(line, section=t("sheet", name=ws.title)) for line in _table_lines(rows))
    wb.close()
    if not blocks:
        raise ExtractionError(t("empty_workbook"))
    return blocks


def _table_lines(rows: list[list[str]]) -> list[str]:
    """Each row becomes "Header: value | ...", so codes and prices stay readable."""
    if not rows:
        return []
    header = rows[0]
    lines = []
    if len(rows) == 1:
        return [" | ".join(c for c in header if c)]
    for r in rows[1:]:
        pairs = []
        for i, val in enumerate(r):
            if not val:
                continue
            key = header[i] if i < len(header) and header[i] else ""
            pairs.append(f"{key} : {val}" if key else val)
        if pairs:
            lines.append(" | ".join(pairs))
    return lines


LIST_ITEM = re.compile(r"^\s*([-*\u2022]|\d{1,2}[.)])\s+")


def _join_lines(lines: list[str]) -> list[str]:
    """Joins the lines of a paragraph, but keeps each list item ("- ...", "1. ...") as its own block."""
    out: list[str] = []
    for ln in lines:
        ln = ln.strip()
        if out and not LIST_ITEM.match(ln) and not out[-1].endswith(":"):
            out[-1] = f"{out[-1]} {ln}"
        else:
            out.append(ln)
    return [re.sub(r"\s+", " ", b) for b in out]


def _text(data: bytes, markdown: bool) -> list[Block]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    blocks: list[Block] = []
    section: str | None = None
    for para in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [ln for ln in para.split("\n") if ln.strip()]
        if not lines:
            continue
        rest: list[str] = []
        for ln in lines:
            m = re.match(r"^#{1,6}\s+(.*)", ln) if markdown else None
            if m:
                blocks.extend(Block(b, section=section) for b in _join_lines(rest))
                rest = []
                section = m.group(1).strip()[:255]
                blocks.append(Block(section, section=section))
            else:
                rest.append(ln)
        blocks.extend(Block(b, section=section) for b in _join_lines(rest))
    if not blocks:
        raise ExtractionError(t("empty_file"))
    return blocks
