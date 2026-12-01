"""Text recognition (OCR) for scanned PDFs and images, on the computer.

macOS: Apple's Vision framework (built in, offline). Elsewhere: Tesseract, when installed (`apt install
tesseract-ocr tesseract-ocr-fra`, included in the Docker image), through PyMuPDF.
"""

import logging
import shutil
import sys
from functools import cache

log = logging.getLogger("sourcia.ocr")

LANGUAGES = ["fr-FR", "en-US"]  # Vision
TESSERACT_LANGUAGES = "fra+eng"
DPI = 200  # PDF pages are rendered at this resolution before recognition


@cache
def engine() -> str | None:
    """The OCR engine of this computer: "vision", "tesseract" or None."""
    if sys.platform == "darwin":
        try:
            import Vision  # noqa: F401

            return "vision"
        except ImportError:
            pass
    if shutil.which("tesseract"):
        try:
            import pymupdf

            if pymupdf.get_tessdata():
                return "tesseract"
        except Exception:  # noqa: BLE001 (no usable language data)
            pass
    return None


def _paragraphs(lines: list[tuple[float, float, str]]) -> list[str]:
    """Lines (top, height, text), top to bottom, grouped into paragraphs where the vertical gap is large."""
    paragraphs: list[list[str]] = []
    previous_bottom = None
    for top, height, text in sorted(lines, key=lambda line: line[0]):
        if previous_bottom is None or top - previous_bottom > 0.8 * height:
            paragraphs.append([])
        paragraphs[-1].append(text)
        previous_bottom = top + height
    return [" ".join(p) for p in paragraphs]


def _vision(image: bytes) -> list[str]:
    import objc

    with objc.autorelease_pool():  # the worker thread has no run loop to free Cocoa objects
        return _vision_lines(image)


def _vision_lines(image: bytes) -> list[str]:
    import Vision
    from Foundation import NSData

    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setRecognitionLanguages_(LANGUAGES)
    request.setUsesLanguageCorrection_(True)
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(
        NSData.dataWithBytes_length_(image, len(image)), None
    )
    ok, error = handler.performRequests_error_([request], None)
    if not ok:
        raise RuntimeError(str(error))
    lines = []
    for observation in request.results() or []:
        candidates = observation.topCandidates_(1)
        if candidates:
            box = observation.boundingBox()  # normalised, origin at the bottom left
            top = 1 - (box.origin.y + box.size.height)
            lines.append((top, box.size.height, str(candidates[0].string())))
    return _paragraphs(lines)


def _tesseract(page) -> list[str]:
    textpage = page.get_textpage_ocr(language=TESSERACT_LANGUAGES, dpi=DPI, full=True)
    return [b[4] for b in page.get_text("blocks", textpage=textpage, sort=True) if b[4].strip()]


def pdf_page(page) -> list[str]:
    """Paragraphs of a PyMuPDF page that has no text layer."""
    if engine() == "vision":
        return _vision(page.get_pixmap(dpi=DPI).tobytes("png"))
    return _tesseract(page)


def image(data: bytes, extension: str) -> list[str]:
    """Paragraphs of an image file (scan, photo of a document, screenshot)."""
    if engine() == "vision":
        return _vision(data)  # every format of ImageIO, HEIC included
    import pymupdf

    with pymupdf.open(stream=data, filetype=extension) as img, pymupdf.open("pdf", img.convert_to_pdf()) as pdf:
        return [p for page in pdf for p in _tesseract(page)]
