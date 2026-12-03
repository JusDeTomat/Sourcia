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
        if ext == "md":
            return _markdown(data), 0
        if ext == "txt":
            return _text(data, markdown=False), 0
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
            return _code(data, ext), 0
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


_MD_INLINE = [
    (re.compile(r"!\[([^\]]*)\]\([^)]*\)"), r"\1"),  # image: its description
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),  # link: its text
    (re.compile(r"<(https?://[^>\s]+)>"), r"\1"),
    (re.compile(r"</?[a-zA-Z][^>]*>"), " "),  # HTML tags
    (re.compile(r"(\*\*|__|~~|`+)"), ""),
    (re.compile(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])"), r"\1"),
    (re.compile(r"(?<!\w)_(?=\S)([^_]+?)(?<=\S)_(?!\w)"), r"\1"),
    (re.compile(r"^\s{0,3}>\s?"), ""),  # quote
    (re.compile(r"^(\s*[-*+]\s+)\[[ xX]\]\s+"), r"\1"),  # task
]
_MD_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _md_inline(line: str) -> str:
    for pattern, repl in _MD_INLINE:
        line = pattern.sub(repl, line)
    return line


def _markdown(data: bytes) -> list[Block]:
    """Markdown read for its text: the syntax (links, emphasis, table pipes, front matter) is left out, the
    headings give the sections, each table row is read with its column names, code blocks are kept as is."""
    text = _decode(data).replace("\r\n", "\n")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)  # front matter
    lines = text.split("\n")
    blocks: list[Block] = []
    section: str | None = None
    para: list[str] = []

    def flush() -> None:
        blocks.extend(Block(b, section=section) for b in _join_lines(para) if b)
        para.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        fence = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if fence:
            flush()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence.group(1)):
                code.append(lines[i])
                i += 1
            if "\n".join(code).strip():
                blocks.append(Block("\n".join(code).strip(), section=section))
        elif m := re.match(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$", line):
            flush()
            section = _md_inline(m.group(1)).strip()[:255] or section
            blocks.append(Block(section, section=section))
        elif "|" in line and i + 1 < len(lines) and _MD_TABLE_SEPARATOR.match(lines[i + 1]):
            flush()
            head = [_md_inline(c).strip() for c in line.strip().strip("|").split("|")]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                row = [_md_inline(c).strip() for c in lines[i].strip().strip("|").split("|")]
                pairs = [f"{h}: {v}" if h else v for h, v in zip(head, row, strict=False) if v]
                if pairs:
                    blocks.append(Block(" · ".join(pairs), section=section))
                i += 1
            continue
        elif not line.strip() or re.match(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$", line):
            flush()
        else:
            para.append(_md_inline(line))
        i += 1
    flush()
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


# Definitions that open a section in source code: "class Invoice", "def total", "function render"…
_DEFINITION = re.compile(
    r"^(?P<indent>\s*)(?:export\s+)?(?:default\s+)?(?:pub(?:\([\w:]+\))?\s+)?"
    r"(?:(?:public|private|protected|internal|static|final|abstract|async|override|open|inline|suspend|sealed|data|"
    r"partial|virtual|unsafe|extern|const|local)\s+)*"
    r"(?P<kind>class|interface|struct|enum|trait|impl|object|module|record|protocol|extension|def|defp|defmodule|fn|"
    r"func|function|fun|sub|procedure|macro)\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_$][\w$.:<>]*)"
)
# const render = (props) => …  /  render: function (…)
_ARROW = re.compile(
    r"^(?P<indent>\s*)(?:export\s+)?(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[\w$]+)\s*=>"
)
_SQL = re.compile(
    r"^(?P<indent>\s*)create\s+(?:or\s+replace\s+)?(?P<kind>table|view|function|procedure|trigger|index)\s+(?:if\s+not\s+exists\s+)?(?P<name>[\w.\"`]+)",
    re.I,
)
_CONFIG_SECTION = re.compile(r"^(?P<indent>)\[\[?(?P<name>[^\]]+)\]\]?\s*$")  # [section] of INI / TOML
_FUNCTIONS = {"def", "defp", "fn", "func", "fun", "function", "sub", "procedure", "macro"}
_CONFIG = {"ini", "cfg", "conf", "toml"}
_CODE_BLOCK_TOKENS = 220  # a long function is cut into pieces of about this size, at line boundaries


def _definition(line: str, ext: str) -> tuple[int, str] | None:
    """(indentation, label) when the line opens a definition."""
    for pattern in (_DEFINITION, _ARROW, _SQL) if ext not in _CONFIG else (_CONFIG_SECTION,):
        if m := pattern.match(line):
            name = re.sub(r"<.*$", "", m.group("name")).strip('"`:')
            kind = (m.groupdict().get("kind") or "").lower()
            if pattern is _CONFIG_SECTION:
                label = name
            elif pattern is _ARROW or kind in _FUNCTIONS:
                label = f"{name}()"
            else:
                label = f"{kind} {name}"  # class Invoice, table invoices…
            return len(m.group("indent").expandtabs(4)), label
    return None


def _code(data: bytes, ext: str = "") -> list[Block]:
    """Source code and configuration, line breaks kept. Each piece knows its definition (the section,
    "class Invoice › total()") and its first line (kept in `page`: shown as "line 42" for code)."""
    if b"\x00" in data[:4096]:
        raise ExtractionError(t("empty_file"))  # binary content with a text extension
    from .chunk import count_tokens

    lines = _decode(data).replace("\r\n", "\n").split("\n")
    blocks: list[Block] = []
    stack: list[tuple[int, str]] = []  # open definitions: (indentation, label)
    piece: list[str] = []
    start = 1

    def flush() -> None:
        nonlocal piece
        text = "\n".join(piece).strip("\n")
        if text.strip():
            first = start + next(i for i, ln in enumerate(piece) if ln.strip())
            blocks.append(Block(text, page=first, section=" › ".join(label for _, label in stack) or None))
        piece = []

    for number, line in enumerate(lines, start=1):
        definition = _definition(line, ext)
        indent = len(line) - len(line.lstrip()) if line.strip() else None
        if definition:
            flush()
            start = number
            while stack and stack[-1][0] >= definition[0]:
                stack.pop()
            stack.append(definition)
        elif (
            ext not in _CONFIG
            and indent is not None
            and stack
            and indent <= stack[-1][0]
            and not re.match(r"^\s*[}\])]|^\s*end\b", line)
        ):
            # Back at the level of the definition (Python, YAML…): its body is over.
            flush()
            start = number
            while stack and indent <= stack[-1][0]:
                stack.pop()
        if not piece:
            start = number
        if not line.strip() and piece and count_tokens("\n".join(piece)) >= _CODE_BLOCK_TOKENS // 2:
            flush()  # a blank line in a long piece: a good place to cut
            continue
        piece.append(line)
        if count_tokens("\n".join(piece)) >= _CODE_BLOCK_TOKENS:
            flush()
    flush()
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

    def handle_starttag(self, tag, _attrs):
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
