"""Scanned PDFs and images are read by text recognition (Vision on macOS, Tesseract elsewhere)."""

import pymupdf
import pytest

from app.ingest import ocr
from app.ingest.extract import ExtractionError, extract
from app.search import normalize

pytestmark = pytest.mark.skipif(ocr.engine() is None, reason="no OCR engine on this computer")

TEXT = "Return procedure\n\nDefective products are returned within 30 days with the RMA form."


def _scan() -> bytes:
    """An image of a printed page, as a scanner makes it: no text layer."""
    with pymupdf.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_textbox(pymupdf.Rect(60, 60, 540, 400), TEXT, fontsize=16)
        return page.get_pixmap(dpi=150).tobytes("png")


def test_scanned_pdf():
    with pymupdf.open() as doc:
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=_scan())
        data = doc.tobytes()
    blocks, pages = extract(data, "pdf")
    text = normalize(" ".join(b.text for b in blocks))
    assert pages == 1 and all(b.page == 1 for b in blocks)
    assert "defective products are returned within 30 days" in text and "rma" in text


def test_image():
    text = normalize(" ".join(b.text for b in extract(_scan(), "png")[0]))
    assert "return procedure" in text and "30 days" in text


def test_image_without_text():
    with pymupdf.open() as doc:
        blank = doc.new_page().get_pixmap(dpi=50).tobytes("png")
    with pytest.raises(ExtractionError):
        extract(blank, "png")
