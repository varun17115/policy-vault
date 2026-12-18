from dataclasses import dataclass
import re
import pymupdf


@dataclass
class PageInspection:
    page_number: int
    selectable_chars: int
    meaningful_chars: int
    image_count: int
    rotation: int
    width: float
    height: float
    needs_ocr: bool
    quality_score: float


@dataclass
class PDFInspectionReport:
    page_count: int
    metadata: dict[str, str]
    pages: list[PageInspection]
    has_scanned_pages: bool
    has_native_pages: bool


def inspect_pdf(pdf_bytes: bytes) -> PDFInspectionReport:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages: list[PageInspection] = []
    try:
        meta = {k: str(v) for k, v in (doc.metadata or {}).items() if v}
        for idx in range(doc.page_count):
            page = doc[idx]
            raw_text = page.get_text("text") or ""
            meaningful = len(re.sub(r"[^A-Za-z0-9]", "", raw_text))
            images = page.get_images(full=False)
            needs_ocr = meaningful < 40
            quality = 0.95 if not needs_ocr else (0.55 if len(images) > 0 else 0.30)
            pages.append(
                PageInspection(
                    page_number=idx + 1,
                    selectable_chars=len(raw_text.strip()),
                    meaningful_chars=meaningful,
                    image_count=len(images),
                    rotation=page.rotation,
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                    needs_ocr=needs_ocr,
                    quality_score=quality,
                )
            )
        return PDFInspectionReport(
            page_count=doc.page_count,
            metadata=meta,
            pages=pages,
            has_scanned_pages=any(p.needs_ocr for p in pages),
            has_native_pages=any(not p.needs_ocr for p in pages),
        )
    finally:
        doc.close()
