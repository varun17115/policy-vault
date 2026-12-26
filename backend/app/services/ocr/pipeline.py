from dataclasses import dataclass
from typing import Any

from app.services.ocr.classifier import ClassificationResult, classify_document
from app.services.ocr.extractors.base import FieldMatch
from app.services.ocr.extractors.health_life import extract_health_life_other_fields
from app.services.ocr.extractors.motor import extract_motor_fields
from app.services.ocr.layout_parser import LayoutCandidate, extract_layout_candidates
from app.services.ocr.text_extractor import ExtractedDocumentText, extract_document_text
from app.services.ocr.validator import ValidationResult, validate_extracted_fields


@dataclass
class OCRPipelineResult:
    text_result: ExtractedDocumentText
    classification: ClassificationResult
    fields: dict[str, FieldMatch]
    validation: ValidationResult
    structured_json: dict[str, Any]


def run_ocr_pipeline(pdf_bytes: bytes) -> OCRPipelineResult:
    text_result = extract_document_text(pdf_bytes)
    classification = classify_document(text_result.full_text)

    pages_tuples: list[tuple[int, str]] = []
    all_candidates: list[LayoutCandidate] = []
    page_roles: dict[int, str] = {}

    for p in text_result.pages:
        pages_tuples.append((p.page_number, p.text))
        role, cands = extract_layout_candidates(
            page_number=p.page_number,
            text=p.text,
            tables=p.tables,
        )
        page_roles[p.page_number] = role
        all_candidates.extend(cands)

    if classification.category_code in ("MOTOR", "CAR", "TWO_WHEELER", "COMMERCIAL_VEHICLE"):
        fields = extract_motor_fields(pages_tuples, candidates=all_candidates, page_roles=page_roles)
    else:
        fields = extract_health_life_other_fields(pages_tuples, candidates=all_candidates, page_roles=page_roles)

    avg_text_conf = (
        sum(p.confidence for p in text_result.pages) / len(text_result.pages)
        if text_result.pages
        else 0.0
    )

    validation = validate_extracted_fields(
        fields=fields,
        document_type=classification.document_type,
        category_code=classification.category_code,
        classification_confidence=classification.confidence,
        text_confidence=avg_text_conf,
    )

    structured_json: dict[str, Any] = {
        "insurer_code": classification.insurer_code,
        "insurer_name": classification.insurer_name,
        "document_type": classification.document_type,
        "document_subtype": classification.document_subtype,
        "category_code": classification.category_code,
        "page_roles": page_roles,
        "fields": {k: fm.value for k, fm in fields.items()},
        "validation_warnings": validation.warnings,
    }

    return OCRPipelineResult(
        text_result=text_result,
        classification=classification,
        fields=fields,
        validation=validation,
        structured_json=structured_json,
    )
