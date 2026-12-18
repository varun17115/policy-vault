from datetime import date, datetime, timezone
from decimal import Decimal
import uuid as uuid_lib

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.document import (
    Document,
    DocumentExtraction,
    DocumentProcessingJob,
    DocumentVersion,
    ExtractionFieldConfidence,
)
from app.models.policy import Policy, Policyholder, Vehicle
from app.models.reference import InsuranceCategory, Insurer
from app.services.audit_service import record_audit
from app.services.ocr.pipeline import run_ocr_pipeline
from app.services.pdf_service import validate_pdf_upload
from app.services.storage_service import get_storage_backend


def _parse_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _parse_decimal(val: float | int | str | None) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except Exception:
        return None


def ingest_pdf_document(
    db: Session,
    *,
    filename: str,
    content_type: str | None,
    data: bytes,
    uploaded_by_id: int,
    ip_address: str | None = None,
) -> tuple[Document, DocumentProcessingJob, bool]:
    validated = validate_pdf_upload(filename=filename, content_type=content_type, data=data)

    # Duplicate check by SHA-256 on non-deleted documents
    existing = db.scalar(
        select(Document).where(
            Document.sha256_hash == validated.sha256_hash,
            Document.deleted_at.is_(None),
        )
    )
    if existing:
        return existing, existing.processing_jobs[-1] if existing.processing_jobs else None, True

    doc_uuid = str(uuid_lib.uuid4())
    storage = get_storage_backend()
    storage_key = storage.save_pdf(validated.data, document_uuid=doc_uuid)

    doc = Document(
        uuid=doc_uuid,
        original_filename=filename[:255],
        storage_key=storage_key,
        sha256_hash=validated.sha256_hash,
        mime_type="application/pdf",
        file_size_bytes=validated.file_size_bytes,
        page_count=validated.page_count,
        is_scanned=validated.is_scanned_hint,
        document_type="OTHER",
        processing_status="QUEUED",
        uploaded_by=uploaded_by_id,
    )
    db.add(doc)
    db.flush()

    version = DocumentVersion(
        document_id=doc.id,
        version_number=1,
        storage_key=storage_key,
        sha256_hash=validated.sha256_hash,
        created_by=uploaded_by_id,
    )
    db.add(version)

    job = DocumentProcessingJob(
        document_id=doc.id,
        status="QUEUED",
        attempts=0,
    )
    db.add(job)
    record_audit(
        db,
        action="DOCUMENT_UPLOADED",
        resource_type="document",
        resource_id=doc.uuid,
        user_id=uploaded_by_id,
        metadata={"filename": filename[:255], "size_bytes": validated.file_size_bytes, "pages": validated.page_count},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(doc)
    db.refresh(job)
    return doc, job, False


def _upsert_policyholder(db: Session, fields: dict[str, object], *, overwrite: bool = False) -> Policyholder | None:
    name = fields.get("policyholder_name")
    if not name:
        return None
    mobile = fields.get("mobile_number")
    email = fields.get("email")

    existing = None
    if mobile:
        existing = db.scalar(
            select(Policyholder).where(
                Policyholder.mobile_number == str(mobile),
                Policyholder.deleted_at.is_(None),
            )
        )
    if not existing:
        existing = db.scalar(
            select(Policyholder).where(
                Policyholder.full_name == str(name),
                Policyholder.deleted_at.is_(None),
            )
        )
    if existing:
        if overwrite:
            existing.full_name = str(name)[:200]
        if email and (overwrite or not existing.email):
            existing.email = str(email)[:255]
        if fields.get("address") and (overwrite or not existing.address):
            existing.address = str(fields.get("address"))
        return existing

    ph = Policyholder(
        full_name=str(name)[:200],
        mobile_number=str(mobile)[:25] if mobile else None,
        email=str(email)[:255] if email else None,
        address=str(fields.get("address")) if fields.get("address") else None,
    )
    db.add(ph)
    db.flush()
    return ph


def _upsert_vehicle(db: Session, fields: dict[str, object], *, overwrite: bool = False) -> Vehicle | None:
    reg = fields.get("registration_number")
    chassis = fields.get("chassis_number")
    engine = fields.get("engine_number")
    if not (reg or chassis or engine):
        return None

    existing = None
    if reg:
        existing = db.scalar(
            select(Vehicle).where(
                Vehicle.registration_number == str(reg),
                Vehicle.deleted_at.is_(None),
            )
        )
    if not existing and chassis:
        existing = db.scalar(
            select(Vehicle).where(
                Vehicle.chassis_number == str(chassis),
                Vehicle.deleted_at.is_(None),
            )
        )

    if existing:
        # Enrich missing fields (or overwrite stale OCR values on reprocess)
        for attr, key in [
            ("registration_number", "registration_number"),
            ("engine_number", "engine_number"),
            ("chassis_number", "chassis_number"),
            ("make", "vehicle_make"),
            ("model", "vehicle_model"),
            ("variant", "variant"),
            ("fuel_type", "fuel_type"),
            ("registration_city", "registration_city"),
            ("registration_state", "registration_state"),
        ]:
            if fields.get(key) and (overwrite or not getattr(existing, attr)):
                setattr(existing, attr, str(fields[key]))
        return existing

    v = Vehicle(
        registration_number=str(reg)[:40] if reg else None,
        engine_number=str(engine)[:80] if engine else None,
        chassis_number=str(chassis)[:80] if chassis else None,
        make=str(fields["vehicle_make"])[:100] if fields.get("vehicle_make") else None,
        model=str(fields["vehicle_model"])[:150] if fields.get("vehicle_model") else None,
        variant=str(fields["variant"])[:150] if fields.get("variant") else None,
        fuel_type=str(fields["fuel_type"])[:40] if fields.get("fuel_type") else None,
        manufacturing_year=int(fields["manufacturing_year"]) if fields.get("manufacturing_year") else None,
        registration_date=_parse_date(fields.get("registration_date")),
        registration_city=str(fields["registration_city"])[:100] if fields.get("registration_city") else None,
        registration_state=str(fields["registration_state"])[:100] if fields.get("registration_state") else None,
        seating_capacity=int(fields["seating_capacity"]) if fields.get("seating_capacity") else None,
        cubic_capacity=int(fields["cubic_capacity"]) if fields.get("cubic_capacity") else None,
    )
    db.add(v)
    db.flush()
    return v


def process_document_ocr(db: Session, *, document_id: int) -> DocumentExtraction:
    doc = db.scalar(select(Document).where(Document.id == document_id))
    if not doc:
        raise ValueError(f"Document {document_id} not found")

    doc.processing_status = "PROCESSING"
    db.commit()

    storage = get_storage_backend()
    pdf_bytes = storage.read_bytes(doc.storage_key)

    try:
        result = run_ocr_pipeline(pdf_bytes)
    except Exception:
        doc.processing_status = "FAILED"
        db.commit()
        raise

    now = datetime.now(timezone.utc)
    doc.is_scanned = result.text_result.is_scanned
    doc.page_count = result.text_result.page_count
    doc.document_type = result.classification.document_type
    doc.processing_method = result.text_result.engine_used
    doc.last_processed_at = now
    doc.processing_status = "NEEDS_REVIEW" if result.validation.needs_review else "EXTRACTED"

    # Mark previous extractions not current
    db.execute(
        update(DocumentExtraction)
        .where(DocumentExtraction.document_id == doc.id, DocumentExtraction.is_current.is_(True))
        .values(is_current=False)
    )
    next_version = (
        db.scalar(
            select(DocumentExtraction.version)
            .where(DocumentExtraction.document_id == doc.id)
            .order_by(DocumentExtraction.version.desc())
        )
        or 0
    ) + 1

    extraction = DocumentExtraction(
        document_id=doc.id,
        version=next_version,
        engine_used=result.text_result.engine_used,
        raw_text=result.text_result.full_text,
        extracted_json=result.structured_json,
        overall_confidence=result.validation.overall_confidence,
        is_current=True,
        processed_by="System (OCR Worker)",
        processing_attempt=next_version,
    )
    db.add(extraction)
    db.flush()

    for fname, fm in result.fields.items():
        db.add(
            ExtractionFieldConfidence(
                extraction_id=extraction.id,
                field_name=fname,
                field_value=str(fm.value) if fm.value is not None else None,
                confidence=fm.confidence,
                source_page=fm.source_page,
                source_snippet=fm.source_snippet,
                extraction_method=fm.extraction_method,
                verification_status="FLAGGED" if fm.confidence < 0.70 else "PENDING",
                is_corrected=False,
            )
        )

    # Create or update Policy record
    flat_fields = {k: fm.value for k, fm in result.fields.items()}
    insurer = None
    if result.classification.insurer_code:
        insurer = db.scalar(select(Insurer).where(Insurer.code == result.classification.insurer_code))
    category = db.scalar(
        select(InsuranceCategory).where(InsuranceCategory.code == result.classification.category_code)
    )

    allow_overwrite = doc.verified_at is None
    policyholder = _upsert_policyholder(db, flat_fields, overwrite=allow_overwrite)
    vehicle = _upsert_vehicle(db, flat_fields, overwrite=allow_overwrite)

    category_specific: dict[str, object] = {}
    for k in ("sum_insured", "nominee_name"):
        if k in flat_fields:
            category_specific[k] = flat_fields[k]

    policy = db.scalar(select(Policy).where(Policy.document_id == doc.id))
    if not policy:
        policy = Policy(document_id=doc.id, creation_source="OCR_EXTRACTED")
        db.add(policy)
    elif not policy.creation_source:
        policy.creation_source = "OCR_EXTRACTED"

    policy.insurer_id = insurer.id if insurer else None
    policy.category_id = category.id if category else None
    policy.policyholder_id = policyholder.id if policyholder else None
    policy.vehicle_id = vehicle.id if vehicle else None
    policy.record_type = result.classification.document_type
    policy.policy_number = str(flat_fields["policy_number"])[:100] if flat_fields.get("policy_number") else None
    policy.quote_number = str(flat_fields["quote_number"])[:100] if flat_fields.get("quote_number") else None
    policy.product_name = str(flat_fields["product_name"])[:200] if flat_fields.get("product_name") else None
    policy.issue_date = _parse_date(flat_fields.get("issue_date"))
    policy.start_date = _parse_date(flat_fields.get("start_date"))
    policy.expiry_date = _parse_date(flat_fields.get("expiry_date"))
    policy.net_premium = _parse_decimal(flat_fields.get("net_premium"))
    policy.gst_amount = _parse_decimal(flat_fields.get("gst_amount"))
    policy.total_premium = _parse_decimal(flat_fields.get("total_premium"))
    policy.idv = _parse_decimal(flat_fields.get("idv"))
    policy.category_specific_data = category_specific or None

    # Record system OCR audit entry
    db.flush()
    from app.models.audit import AuditLog
    db.add(
        AuditLog(
            user_id=None,
            actor_type="SYSTEM",
            action="OCR_PROCESSING_COMPLETED",
            resource_type="document",
            resource_id=doc.uuid,
            metadata_json={
                "engine": result.text_result.engine_used,
                "attempt": next_version,
                "confidence": result.validation.overall_confidence,
                "status": doc.processing_status,
            },
        )
    )

    db.commit()
    db.refresh(extraction)
    return extraction
