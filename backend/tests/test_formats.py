"""More formats (code, CSV, HTML, PowerPoint, OpenDocument, RTF) and folder filtering (noise, secrets, depth)."""

import io
import zipfile

from app.ingest.extract import extract
from app.ingest.files import walk
from app.search import tokenize

from .conftest import H


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buf.getvalue()


def test_code_csv_html_rtf():
    blocks, _ = extract(b"local function spawnEnemy(x)\n  return x\nend\n\n-- second block\n", "lua")
    assert len(blocks) == 2 and "spawnEnemy" in blocks[0].text
    assert {"spawn", "enemy"} <= set(tokenize("spawnEnemy"))
    assert extract(b"Code;Price\nGX-1;10\n", "csv")[0][0].text == "Code : GX-1 | Price : 10"
    html = extract(b"<h2>Leave</h2><p>25 days <b>per year</b></p><script>var x</script>", "html")[0]
    assert html[1].text == "25 days per year" and html[1].section == "Leave"
    assert "Hello world" in extract(rb"{\rtf1\ansi{\fonttbl\f0 Arial;}\f0 Hello world\par}", "rtf")[0][0].text


def test_pptx_and_opendocument():
    a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    slide = lambda text: f'<p:sld xmlns:p="p" {a}><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:sld>'  # noqa: E731
    pptx = _zip({"ppt/slides/slide2.xml": slide("Roadmap 2027"), "ppt/slides/slide1.xml": slide("Welcome")})
    blocks, pages = extract(pptx, "pptx")
    assert pages == 2 and [(b.text, b.page) for b in blocks] == [("Welcome", 1), ("Roadmap 2027", 2)]

    text_ns = 'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    odt = _zip({"content.xml": f"<r {text_ns}><text:h>Safety</text:h><text:p>Wear shoes.</text:p></r>"})
    assert [(b.text, b.section) for b in extract(odt, "odt")[0]] == [("Safety", "Safety"), ("Wear shoes.", "Safety")]
    ns = f'{text_ns} xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"'
    cell = lambda v: f"<table:table-cell><text:p>{v}</text:p></table:table-cell>"  # noqa: E731
    ods = _zip(
        {
            "content.xml": f'<r {ns}><table:table table:name="Stock"><table:table-row>{cell("Ref")}{cell("Qty")}'
            f"</table:table-row><table:table-row>{cell('GX-1')}{cell('4')}</table:table-row></table:table></r>"
        }
    )
    assert extract(ods, "ods")[0][0].text == "Ref : GX-1 | Qty : 4"


def test_walk_goes_deep_and_skips_noise_and_secrets(tmp_path):
    deep = tmp_path / "a" / "b" / "c" / "d" / "e" / "f" / "g"
    deep.mkdir(parents=True)
    (deep / "deep.md").write_text("deep")
    (tmp_path / "game.lua").write_text("print(1)")
    for noise in (
        "node_modules/pkg/readme.md",
        "Player.app/Contents/Resources/license.txt",
        "__MACOSX/._x.md",
        ".git/HEAD.txt",
        "Tool.framework/Versions/A/README.md",
    ):
        (tmp_path / noise).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / noise).write_text("noise")
    for name in (
        "package-lock.json",
        "app.min.js",
        ".env",
        "credentials.json",
        "server.pem",
        "~$draft.docx",
        "video.mp4",
    ):
        (tmp_path / name).write_text("x")
    found = sorted(str(rel) for _, rel in walk(tmp_path, 10**6))
    assert found == ["a/b/c/d/e/f/g/deep.md", "game.lua"]


MARKDOWN = """---
title: Travel policy
---
# Travel **policy**

Book trains via [the portal](https://intra.example/travel), *never* `by car` alone.

| Item | Limit |
|------|------:|
| Hotel | 120 € |

- [ ] Ask your manager
  for long trips

```bash
make run
```
"""


def test_markdown_is_read_without_its_syntax():
    blocks, _ = extract(MARKDOWN.encode(), "md")
    texts = [b.text for b in blocks]
    assert "Book trains via the portal, never by car alone." in texts
    assert "Item: Hotel · Limit: 120 €" in texts  # a table row with its column names
    assert "- Ask your manager for long trips" in texts
    assert "make run" in texts
    assert not any("title:" in t or "**" in t or "](" in t or "|" in t for t in texts)
    assert {b.section for b in blocks[1:]} == {"Travel policy"}


def test_preview_kinds(admin):
    files = [
        ("files", ("guide.md", MARKDOWN.encode(), "text/markdown")),
        ("files", ("prices.csv", b"Product;Price\nPump;1290\n", "text/csv")),
        ("files", ("delay.py", b"def delay():\n    return 5\n", "text/x-python")),
    ]
    admin.post(
        "/api/documents/upload", files=files, data={"paths": ["p/guide.md", "p/prices.csv", "p/delay.py"]}, headers=H
    )
    docs = {d["name"]: d for d in admin.get("/api/documents", params={"q": "p"}).json()["documents"]}
    for name, kind in (("guide.md", "markdown"), ("prices.csv", "plain"), ("delay.py", "code")):
        p = admin.get(f"/api/documents/{docs[name]['id']}/preview").json()
        assert p["kind"] == kind and p["content"] and p["passages"], name
    assert admin.get(f"/api/documents/{docs['guide.md']['id']}/preview").json()["content"] == MARKDOWN


PYTHON = '''"""Invoices."""
TAX = 0.2


class Invoice:
    """An invoice."""

    def total(self):
        return sum(self.lines) * (1 + TAX)


def send(invoice):
    return mailer.send(invoice)
'''


def test_code_is_read_by_definition_with_line_numbers():
    blocks, _ = extract(PYTHON.encode(), "py")
    where = {b.section: b.page for b in blocks}
    assert where == {None: 1, "class Invoice": 5, "class Invoice › total()": 8, "send()": 12}
    assert "    def total(self):\n        return sum(self.lines) * (1 + TAX)" in [b.text for b in blocks]

    ts = "export interface Order {\n  ref: string\n}\n\nexport const delay = (o: Order) => {\n  return 5\n}\n"
    assert [(b.section, b.page) for b in extract(ts.encode(), "ts")[0]] == [("interface Order", 1), ("delay()", 5)]
    toml = "[project]\nname = 'x'\n\n[tool.ruff]\nline-length = 120\n"
    assert [b.section for b in extract(toml.encode(), "toml")[0]] == ["project", "tool.ruff"]
