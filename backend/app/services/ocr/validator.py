from dataclasses import dataclass
from datetime import date
import re

from app.core.config import get_settings
from app.services.ocr.extractors.base import FieldMatch


@dataclass
class ValidationResult:
    overall_confidence: float
    needs_review: bool
    warnings: list[str]


def validate_extracted_fields(
    *,
    fields: dict[str, FieldMatch],
    document_type: str,
    category_code: str,
    classification_confidence: float,
    text_confidence: float,
) -> ValidationResult:
    settings = get_settings()
    warnings: list[str] = []

    if document_type == "QUOTATION" and not fields.get("quote_number"):
        warnings.append("Missing quote number on quotation document")
    elif document_type == "ISSUED_POLICY" and not fields.get("policy_number"):
        warnings.append("Missing policy number on issued policy")
    elif not fields.get("policy_number") and not fields.get("quote_number"):
        warnings.append("Missing both policy number and quote number")

    if not fields.get("policyholder_name"):
        warnings.append("Missing policyholder / proposer name")

    # Date consistency check
    start_str = fields.get("start_date").value if fields.get("start_date") else None
    expiry_str = fields.get("expiry_date").value if fields.get("expiry_date") else None
    if start_str and expiry_str:
        try:
            s_dt = date.fromisoformat(str(start_str))
            e_dt = date.fromisoformat(str(expiry_str))
            if e_dt < s_dt:
                warnings.append("Expiry date is earlier than start date")
        except ValueError:
            warnings.append("Invalid start or expiry date format")

    # Premium consistency check
    net_p = fields.get("net_premium").value if fields.get("net_premium") else None
    tot_p = fields.get("total_premium").value if fields.get("total_premium") else None
    if isinstance(net_p, (int, float)) and isinstance(tot_p, (int, float)) and tot_p < net_p:
        warnings.append("Total premium is less than net premium")

    if classification_confidence < 0.75 or document_type == "OTHER":
        warnings.append("Uncertain document classification")

    # Vehicle registration, engine & chassis checks for motor categories
    if category_code in ("MOTOR", "CAR", "TWO_WHEELER", "COMMERCIAL_VEHICLE"):
        reg = fields.get("registration_number").value if fields.get("registration_number") else None
        if reg and not re.match(r"^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{3,4}$", str(reg)):
            warnings.append(f"Unusual vehicle registration format: {reg}")
        eng = fields.get("engine_number").value if fields.get("engine_number") else None
        if eng and len(str(eng)) < 5:
            warnings.append(f"Suspicious engine number length: {eng}")
        chs = fields.get("chassis_number").value if fields.get("chassis_number") else None
        if chs and len(str(chs)) < 10:
            warnings.append(f"Suspicious chassis number length: {chs}")

    field_confs = [fm.confidence for fm in fields.values()]
    avg_field_conf = sum(field_confs) / len(field_confs) if field_confs else 0.0
    overall = round(
        0.3 * text_confidence + 0.25 * classification_confidence + 0.45 * avg_field_conf,
        4,
    )
    needs_review = overall < settings.OCR_CONFIDENCE_THRESHOLD or len(warnings) > 0
    return ValidationResult(
        overall_confidence=overall,
        needs_review=needs_review,
        warnings=warnings,
    )
