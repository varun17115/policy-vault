from dataclasses import dataclass, field
import io
import re

import numpy as np
import pdfplumber
import pymupdf
import pytesseract
from PIL import Image

from app.core.config import get_settings
from app.services.ocr.inspector import PDFInspectionReport, inspect_pdf
from app.services.ocr.preprocessor import preprocess_page_image


@dataclass
class PageText:
    page_number: int
    text: str
    blocks: list[str] = field(default_factory=list)
    tables: list[list[list[str | None]]] = field(default_factory=list)
    is_ocr: bool = False
    confidence: float = 0.98


@dataclass
class ExtractedDocumentText:
    pages: list[PageText]
    full_text: str
    engine_used: str
    is_scanned: bool
    page_count: int
    inspection: PDFInspectionReport


def _meaningful_char_count(text: str) -> int:
    return len(re.sub(r"[^A-Za-z0-9]", "", text or ""))


_rapid_ocr = None


def _get_rapid_ocr():
    global _rapid_ocr
    if _rapid_ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _rapid_ocr = RapidOCR()
    return _rapid_ocr


def _run_ocr_on_image(img_bgr: np.ndarray) -> tuple[str, float, str]:
    # Try RapidOCR first (works cross-platform without external binary), then Tesseract fallback
    try:
        engine = _get_rapid_ocr()
        result, _ = engine(img_bgr)
        if result:
            lines = [item[1] for item in result if item and len(item) >= 2 and item[1]]
            confs = [float(item[2]) for item in result if item and len(item) >= 3]
            if lines:
                avg_c = sum(confs) / len(confs) if confs else 0.75
                return "\n".join(lines), round(avg_c, 4), "rapidocr"
    except Exception:
        pass

    settings = get_settings()
    if settings.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

    processed = preprocess_page_image(img_bgr)
    pil_img = Image.fromarray(processed)
    data = pytesseract.image_to_data(pil_img, output_type=pytesseract.Output.DICT)
    confs: list[float] = []
    for text, conf in zip(data.get("text", []), data.get("conf", [])):
        if (text or "").strip():
            try:
                c = float(conf)
                if c >= 0:
                    confs.append(c / 100.0)
            except (TypeError, ValueError):
                pass
    raw_text = pytesseract.image_to_string(pil_img)
    avg_conf = sum(confs) / len(confs) if confs else 0.55
    return raw_text, round(avg_conf, 4), "tesseract"


def extract_document_text(pdf_bytes: bytes) -> ExtractedDocumentText:
    inspection = inspect_pdf(pdf_bytes)
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")

    plumber_texts: list[str] = []
    plumber_tables: list[list[list[list[str | None]]]] = []
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdoc:
            for p in pdoc.pages:
                plumber_texts.append(p.extract_text() or "")
                try:
                    plumber_tables.append(p.extract_tables() or [])
                except Exception:
                    plumber_tables.append([])
    except Exception:
        plumber_texts = [""] * doc.page_count
        plumber_tables = [[] for _ in range(doc.page_count)]

    pages: list[PageText] = []
    used_ocr = False
    used_native = False

    try:
        for idx in range(doc.page_count):
            page = doc[idx]
            insp = inspection.pages[idx]
            fitz_text = page.get_text("text") or ""
            raw_blocks = [
                b[4].strip()
                for b in sorted(page.get_text("blocks"), key=lambda x: (round(x[1], 1), round(x[0], 1)))
                if len(b) > 4 and isinstance(b[4], str) and b[4].strip()
            ]
            p_text = plumber_texts[idx] if idx < len(plumber_texts) else ""
            p_tables = plumber_tables[idx] if idx < len(plumber_tables) else []

            native_text = (
                p_text
                if _meaningful_char_count(p_text) >= _meaningful_char_count(fitz_text) * 0.85
                else fitz_text
            )
            # Normalize soft-hyphens (\xad) so hyphenated policy numbers/dates match cleanly
            native_text = native_text.replace("\xad", "-")

            if not insp.needs_ocr and _meaningful_char_count(native_text) >= 40:
                used_native = True
                pages.append(
                    PageText(
                        page_number=idx + 1,
                        text=native_text.strip(),
                        blocks=[b.replace("\xad", "-") for b in raw_blocks],
                        tables=p_tables,
                        is_ocr=False,
                        confidence=0.98,
                    )
                )
            else:
                used_ocr = True
                pix = page.get_pixmap(dpi=300, alpha=False)
                img_arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                img_bgr = img_arr[:, :, ::-1].copy() if pix.n == 3 else img_arr.copy()
                try:
                    ocr_text, ocr_conf, _ = _run_ocr_on_image(img_bgr)
                except Exception:
                    ocr_text, ocr_conf = native_text.strip(), 0.25
                pages.append(
                    PageText(
                        page_number=idx + 1,
                        text=ocr_text.strip(),
                        blocks=[ocr_text.strip()] if ocr_text.strip() else [],
                        tables=p_tables,
                        is_ocr=True,
                        confidence=ocr_conf,
                    )
                )
    finally:
        page_count = doc.page_count
        doc.close()

    if used_ocr and used_native:
        engine_used = "hybrid_pymupdf_tesseract"
    elif used_ocr:
        engine_used = "opencv_tesseract"
    else:
        engine_used = "pymupdf_pdfplumber"

    full_text = "\n\n--- PAGE BREAK ---\n\n".join(p.text for p in pages if p.text)
    return ExtractedDocumentText(
        pages=pages,
        full_text=full_text,
        engine_used=engine_used,
        is_scanned=used_ocr and not used_native,
        page_count=page_count,
        inspection=inspection,
    )
