"""Text extraction, keeping the page (PDF, slide) or the section (heading, sheet) of every block."""

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser
from xml.etree import ElementTree

from ..i18n import t
from . import ocr

DOCUMENTS = {"pdf", "docx", "xlsx", "pptx", "odt", "ods", "rtf", "txt", "md", "csv", "tsv", "html", "htm"}
# Source code and configuration, read as plain text.
CODE = {
    "lua",
    "py",
    "js",
    "jsx",
    "mjs",
    "cjs",
    "ts",
    "tsx",
    "vue",
    "svelte",
    "java",
    "kt",
    "kts",
    "scala",
    "go",
    "rs",
    "c",
    "h",
    "cc",
    "cpp",
    "hpp",
    "cs",
    "swift",
    "m",
    "rb",
    "php",
    "pl",
    "r",
    "sql",
    "sh",
    "bash",
    "zsh",
    "ps1",
    "bat",
    "json",
    "yaml",
    "yml",
    "toml",
    "ini",
    "cfg",
    "conf",
    "xml",
    "css",
    "scss",
    "gd",
    "dart",
    "ex",
    "exs",
}
# Images: scans, photos of documents, screenshots, read by OCR.
IMAGES = {"png", "jpg", "jpeg", "tif", "tiff", "heic", "webp", "bmp"}
SUPPORTED = DOCUMENTS | CODE | IMAGES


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
        if ext in ("csv", "tsv"):
            return _csv(data, "\t" if ext == "tsv" else None), 0
        if ext in ("html", "htm"):
            return _html(data), 0
        if ext == "pptx":
            return _pptx(data)
        if ext == "odt":
            return _odt(data), 0
        if ext == "ods":
            return _ods(data), 0
        if ext == "rtf":
            return _rtf(data), 0
        if ext in CODE:
            return _code(data), 0
        if ext in IMAGES:
            return _image(data, ext), 0
    except ExtractionError:
        raise
    except Exception as exc:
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
            paragraphs = _paragraphs(page.get_text("text", sort=True))
            # A scanned page has no text layer (or just a page number): read it by OCR.
            if sum(len(p) for p in paragraphs) < 30 and page.get_images() and ocr.engine():
                paragraphs = [p for text in ocr.pdf_page(page) for p in _paragraphs(text)] or paragraphs
            blocks += [Block(para, page=i) for para in paragraphs]
    if not blocks:
        raise ExtractionError(t("pdf_no_text" if ocr.engine() else "pdf_no_text_no_ocr"))
    return blocks, pages


def _image(data: bytes, ext: str) -> list[Block]:
    if not ocr.engine():
        raise ExtractionError(t("ocr_unavailable"))
    blocks = [Block(p) for text in ocr.image(data, ext) for p in _paragraphs(text)]
    if not blocks:
        raise ExtractionError(t("image_no_text"))
    return blocks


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


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _code(data: bytes) -> list[Block]:
    """Source code and configuration: paragraphs separated by blank lines, line breaks kept."""
    if b"\x00" in data[:4096]:
        raise ExtractionError(t("empty_file"))  # binary content with a text extension
    text = _decode(data).replace("\r\n", "\n")
    blocks = [Block(p.strip("\n")) for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not blocks:
        raise ExtractionError(t("empty_file"))
    return blocks


def _csv(data: bytes, delimiter: str | None) -> list[Block]:
    text = _decode(data)
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
    rows = [
        [c.strip() for c in row]
        for row in csv.reader(io.StringIO(text), delimiter=delimiter)
        if any(c.strip() for c in row)
    ]
    blocks = [Block(line) for line in _table_lines(rows)]
    if not blocks:
        raise ExtractionError(t("empty_file"))
    return blocks


class _HTMLText(HTMLParser):
    BLOCK_TAGS = frozenset(
        ("p", "div", "li", "tr", "br", "section", "article", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "pre")
    )

    def __init__(self) -> None:
        super().__init__()
        self.blocks: list[Block] = []
        self.section: str | None = None
        self.buf: list[str] = []
        self.skip = 0
        self.heading = False

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if not text:
            return
        if self.heading:
            self.section = text[:255]
        self.blocks.append(Block(text, section=self.section))

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        elif tag in self.BLOCK_TAGS:
            self._flush()
            self.heading = tag in ("h1", "h2", "h3", "h4", "h5", "h6")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK_TAGS:
            self._flush()
            self.heading = False

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def _html(data: bytes) -> list[Block]:
    parser = _HTMLText()
    parser.feed(_decode(data))
    parser._flush()
    if not parser.blocks:
        raise ExtractionError(t("empty_document"))
    return parser.blocks


def _xml_text(element, tag: str) -> str:
    return "".join(e.text or "" for e in element.iter(tag)).strip()


def _pptx(data: bytes) -> tuple[list[Block], int]:
    """PowerPoint: one page per slide, one block per paragraph of text."""
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        slides = sorted(
            (n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)),
        )
        blocks = []
        for number, name in enumerate(slides, start=1):
            root = ElementTree.fromstring(z.read(name))
            for para in root.iter(f"{a}p"):
                text = _xml_text(para, f"{a}t")
                if text:
                    blocks.append(Block(text, page=number))
    if not blocks:
        raise ExtractionError(t("empty_document"))
    return blocks, len(slides)


ODF_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
ODF_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"


def _odf_root(data: bytes):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return ElementTree.fromstring(z.read("content.xml"))


def _odf_text(element) -> str:
    return re.sub(r"\s+", " ", "".join(element.itertext())).strip()


def _odt(data: bytes) -> list[Block]:
    """LibreOffice / OpenDocument text."""
    blocks: list[Block] = []
    section = None
    for el in _odf_root(data).iter():
        if el.tag == f"{ODF_TEXT}h":
            section = _odf_text(el)[:255] or section
            if section:
                blocks.append(Block(section, section=section))
        elif el.tag == f"{ODF_TEXT}p":
            text = _odf_text(el)
            if text:
                blocks.append(Block(text, section=section))
    if not blocks:
        raise ExtractionError(t("empty_document"))
    return blocks


def _ods(data: bytes) -> list[Block]:
    """LibreOffice / OpenDocument spreadsheet: same row format as Excel."""
    blocks: list[Block] = []
    for table in _odf_root(data).iter(f"{ODF_TABLE}table"):
        name = table.get(f"{ODF_TABLE}name") or ""
        rows = []
        for row in table.iter(f"{ODF_TABLE}table-row"):
            cells = []
            for cell in row.iter(f"{ODF_TABLE}table-cell"):
                repeat = min(int(cell.get(f"{ODF_TABLE}number-columns-repeated", "1")), 50)
                cells.extend([_odf_text(cell)] * repeat)
            while cells and not cells[-1]:
                cells.pop()
            if any(cells):
                rows.append(cells)
        blocks.extend(Block(line, section=t("sheet", name=name)) for line in _table_lines(rows))
    if not blocks:
        raise ExtractionError(t("empty_workbook"))
    return blocks


def _rtf(data: bytes) -> list[Block]:
    """Rich Text Format: control words and destinations removed, paragraphs kept."""
    text = data.decode("latin-1")
    text = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]).decode("cp1252", "replace"), text)
    text = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), text)
    # Drop destinations such as {\fonttbl ...}, {\colortbl ...}, {\*\generator ...}.
    for _ in range(5):
        text = re.sub(r"\{\\(\*|fonttbl|colortbl|stylesheet|info|pict)[^{}]*\}", "", text)
    text = re.sub(r"\\(par|line)\b ?", "\n", text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
    text = text.replace("{", "").replace("}", "").replace("\\", "")
    blocks = [Block(p) for p in _join_lines([ln for ln in text.split("\n") if ln.strip()])]
    if not blocks:
        raise ExtractionError(t("empty_file"))
    return blocks
