from datetime import datetime
from typing import Any
from pydantic import BaseModel


class DocumentUploadItem(BaseModel):
    document_uuid: str
    original_filename: str
    sha256_hash: str
    file_size_bytes: int
    page_count: int
    processing_status: str
    job_uuid: str | None = None
    is_duplicate: bool = False


class DocumentUploadResponse(BaseModel):
    uploaded: list[DocumentUploadItem]
    errors: list[dict[str, str]]


class FieldConfidenceOut(BaseModel):
    field_name: str
    field_value: str | None
    confidence: float
    source_page: int | None
    source_snippet: str | None = None
    extraction_method: str | None = None
    verification_status: str = "PENDING"
    is_corrected: bool


class ExtractionOut(BaseModel):
    version: int
    engine_used: str
    overall_confidence: float
    extracted_json: dict[str, Any]
    raw_text: str | None = None
    correction_note: str | None = None
    created_at: datetime
    fields: list[FieldConfidenceOut] = []


class DocumentListItem(BaseModel):
    uuid: str
    original_filename: str
    file_size_bytes: int
    page_count: int
    is_scanned: bool
    document_type: str
    processing_status: str
    is_archived: bool
    is_deleted: bool
    uploaded_by_name: str | None = None
    uploaded_by_uuid: str | None = None
    created_at: datetime
    policy_uuid: str | None = None
    policy_number: str | None = None
    quote_number: str | None = None
    insurer_name: str | None = None
    category_name: str | None = None
    policyholder_name: str | None = None
    vehicle_reg: str | None = None


class DocumentDetailOut(DocumentListItem):
    sha256_hash: str
    verified_at: datetime | None = None
    current_extraction: ExtractionOut | None = None
    extraction_history_count: int = 0
