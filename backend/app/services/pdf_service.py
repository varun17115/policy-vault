import hashlib
from dataclasses import dataclass

import fitz  # PyMuPDF
from fastapi import HTTPException, status

from app.core.config import get_settings

PDF_MAGIC = b"%PDF-"


@dataclass
class ValidatedPDF:
    data: bytes
    sha256_hash: str
    file_size_bytes: int
    page_count: int
    is_scanned_hint: bool


def validate_pdf_upload(
    *,
    filename: str,
    content_type: str | None,
    data: bytes,
) -> ValidatedPDF:
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    if not filename or not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf files are supported.",
        )

    if content_type and content_type.lower() not in (
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type: {content_type}",
        )

    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    # Do not trust browser MIME type; verify actual PDF signature
    if not data.lstrip()[:8].startswith(PDF_MAGIC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file signature.",
        )

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed or corrupted PDF file.",
        )

    try:
        if doc.is_encrypted or doc.needs_pass:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Encrypted or password-protected PDFs are not supported.",
            )
        page_count = doc.page_count
        if page_count < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF contains no pages.",
            )

        # Quick check whether native text is present on first page(s)
        total_chars = 0
        for idx in range(min(page_count, 3)):
            total_chars += len(doc[idx].get_text("text").strip())
        is_scanned_hint = total_chars < 40
    finally:
        doc.close()

    sha256_hash = hashlib.sha256(data).hexdigest()
    return ValidatedPDF(
        data=data,
        sha256_hash=sha256_hash,
        file_size_bytes=len(data),
        page_count=page_count,
        is_scanned_hint=is_scanned_hint,
    )
