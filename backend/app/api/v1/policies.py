from datetime import date, datetime, timedelta, timezone
import json
import uuid as uuid_lib
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_client_ip, get_current_user, require_permissions
from app.core.permissions import Perm, RoleName
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.auth import User
from app.models.document import (
    Document,
    DocumentExtraction,
    DocumentProcessingJob,
    DocumentVersion,
    ExtractionFieldConfidence,
    ExtractionFieldHistory,
)
from app.models.policy import Policy, Policyholder, Vehicle
from app.models.reference import InsuranceCategory, Insurer
from app.repositories.user_repository import extract_roles_and_permissions
from app.schemas.policies import (
    ActivityOwnershipOut,
    ManualPolicyCreateRequest,
    PolicyDetailOut,
    PolicyListItem,
    PolicyUpdateRequest,
    PolicyholderOut,
    RejectPolicyRequest,
    VehicleOut,
)
from app.services.audit_service import record_audit
from app.services.pdf_service import validate_pdf_upload
from app.services.storage_service import get_storage_backend

router = APIRouter(prefix="/policies", tags=["Policies"])


def _can_access_all(user: User) -> bool:
    roles, perms = extract_roles_and_permissions(user)
    return RoleName.ADMIN.value in roles or Perm.DOCUMENTS_READ_ALL.value in perms


def _user_name(db: Session, user_id: int | None) -> str | None:
    if not user_id:
        return None
    u = db.scalar(select(User).where(User.id == user_id))
    return u.full_name if u else None


def _to_list_item(db: Session, p: Policy) -> PolicyListItem:
    uploader_id = p.document.uploaded_by if p.document else p.manually_created_by_user_id
    return PolicyListItem(
        uuid=p.uuid,
        document_uuid=p.document.uuid if p.document else None,
        record_type=p.record_type,
        creation_source=p.creation_source,
        is_draft=p.is_draft,
        policy_number=p.policy_number,
        quote_number=p.quote_number,
        product_name=p.product_name,
        policy_status=p.policy_status,
        insurer_name=p.insurer.name if p.insurer else None,
        category_name=p.category.name if p.category else None,
        category_code=p.category.code if p.category else None,
        policyholder_name=p.policyholder.full_name if p.policyholder else None,
        mobile_number=p.policyholder.mobile_number if p.policyholder else None,
        vehicle_reg=p.vehicle.registration_number if p.vehicle else None,
        start_date=p.start_date,
        expiry_date=p.expiry_date,
        net_premium=p.net_premium,
        total_premium=p.total_premium,
        processing_status=p.document.processing_status if p.document else ("DRAFT" if p.is_draft else "MANUAL_ENTRY"),
        is_verified=p.is_verified,
        uploaded_by_name=_user_name(db, uploader_id),
        created_at=p.created_at,
    )


@router.get("/meta", response_model=dict)
def get_policy_metadata(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    insurers = db.scalars(select(Insurer).where(Insurer.is_active.is_(True)).order_by(Insurer.name)).all()
    categories = db.scalars(select(InsuranceCategory).order_by(InsuranceCategory.name)).all()
    return {
        "insurers": [{"code": i.code, "name": i.name} for i in insurers],
        "categories": [{"code": c.code, "name": c.name} for c in categories],
    }


@router.post("/manual", response_model=PolicyDetailOut, status_code=status.HTTP_201_CREATED)
async def create_manual_policy(
    request: Request,
    data: str = Form(...),
    file: UploadFile | None = File(None),
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_UPLOAD)),
    db: Session = Depends(get_db),
) -> PolicyDetailOut:
    try:
        payload = ManualPolicyCreateRequest(**json.loads(data))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Invalid policy payload: {exc}")

    insurer = db.scalar(select(Insurer).where(Insurer.code == payload.insurer_code))
    if not insurer:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid insurer code")

    category = db.scalar(select(InsuranceCategory).where(InsuranceCategory.code == payload.category_code))
    if not category:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category code")

    if payload.start_date and payload.expiry_date and payload.expiry_date < payload.start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Expiry date cannot be earlier than start date")

    # Duplicate policy check (policy_number + insurer)
    if payload.policy_number and payload.policy_number.strip():
        dup = db.scalar(
            select(Policy).where(
                Policy.insurer_id == insurer.id,
                Policy.policy_number == payload.policy_number.strip(),
                Policy.deleted_at.is_(None),
            )
        )
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": f"A policy with number {payload.policy_number.strip()} already exists for {insurer.name}.",
                    "existing_policy_uuid": dup.uuid,
                },
            )

    doc: Document | None = None
    if file is not None and file.filename:
        raw = await file.read()
        validated = validate_pdf_upload(filename=file.filename, content_type=file.content_type, data=raw)
        doc_uuid = str(uuid_lib.uuid4())
        storage_key = get_storage_backend().save_pdf(validated.data, document_uuid=doc_uuid)
        doc = Document(
            uuid=doc_uuid,
            original_filename=file.filename[:255],
            storage_key=storage_key,
            sha256_hash=validated.sha256_hash,
            mime_type="application/pdf",
            file_size_bytes=validated.file_size_bytes,
            page_count=validated.page_count,
            is_scanned=validated.is_scanned_hint,
            document_type=payload.record_type,
            processing_status="MANUAL_ENTRY",
            processing_method="manual_entry",
            document_source="MANUAL_ATTACHMENT",
            uploaded_by=current_user.id,
        )
        db.add(doc)
        db.flush()
        db.add(
            DocumentVersion(
                document_id=doc.id,
                version_number=1,
                storage_key=storage_key,
                sha256_hash=validated.sha256_hash,
                created_by=current_user.id,
            )
        )

    ph = Policyholder(
        full_name=payload.policyholder_name.strip(),
        mobile_number=payload.mobile_number,
        email=payload.email,
        address=payload.address,
        dob=payload.dob,
    )
    db.add(ph)
    db.flush()

    vehicle: Vehicle | None = None
    if payload.category_code in ("MOTOR", "CAR", "TWO_WHEELER", "COMMERCIAL_VEHICLE") or any(
        [payload.registration_number, payload.engine_number, payload.chassis_number, payload.vehicle_make]
    ):
        norm_reg = (
            payload.registration_number.replace(" ", "").replace("-", "").upper()
            if payload.registration_number
            else None
        )
        vehicle = Vehicle(
            registration_number=norm_reg,
            engine_number=payload.engine_number,
            chassis_number=payload.chassis_number,
            make=payload.vehicle_make,
            model=payload.vehicle_model,
            variant=payload.variant,
            fuel_type=payload.fuel_type,
            manufacturing_year=payload.manufacturing_year,
            registration_date=payload.registration_date,
            registration_city=payload.registration_city,
            registration_state=payload.registration_state,
            seating_capacity=payload.seating_capacity,
            cubic_capacity=payload.cubic_capacity,
        )
        db.add(vehicle)
        db.flush()

    pol = Policy(
        document_id=doc.id if doc else None,
        insurer_id=insurer.id,
        category_id=category.id,
        policyholder_id=ph.id,
        vehicle_id=vehicle.id if vehicle else None,
        record_type=payload.record_type,
        creation_source="MANUAL_ENTRY",
        manually_created_by_user_id=current_user.id,
        last_modified_by_user_id=current_user.id,
        policy_number=payload.policy_number.strip() if payload.policy_number else None,
        quote_number=payload.quote_number.strip() if payload.quote_number else None,
        product_name=payload.product_name,
        policy_status=payload.policy_status,
        issue_date=payload.issue_date,
        start_date=payload.start_date,
        expiry_date=payload.expiry_date,
        net_premium=payload.net_premium,
        gst_amount=payload.gst_amount,
        total_premium=payload.total_premium,
        idv=payload.idv,
        description=payload.description,
        internal_remarks=payload.internal_remarks,
        notes=payload.notes,
        category_specific_data=payload.category_specific_data,
        is_verified=False,
        is_draft=payload.is_draft,
    )
    db.add(pol)
    db.flush()

    record_audit(
        db,
        action="MANUAL_POLICY_CREATED",
        resource_type="policy",
        resource_id=pol.uuid,
        user_id=current_user.id,
        metadata={"policy_number": pol.policy_number, "has_pdf": doc is not None, "is_draft": pol.is_draft},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return get_policy_detail(policy_uuid=pol.uuid, current_user=current_user, db=db)


@router.get("", response_model=dict)
def list_policies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = Query(None, max_length=150),
    record_type: str | None = Query(None),
    creation_source: str | None = Query(None),
    insurer_code: str | None = Query(None),
    category_code: str | None = Query(None),
    processing_status: str | None = Query(None),
    policy_status: str | None = Query(None),
    start_from: date | None = Query(None),
    start_to: date | None = Query(None),
    expiry_from: date | None = Query(None),
    expiry_to: date | None = Query(None),
    uploaded_by_uuid: str | None = Query(None),
    expiring_within_days: int | None = Query(None, ge=1, le=365),
    sort_by: str = Query("created_at", pattern="^(created_at|start_date|expiry_date|total_premium|policy_number)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    current_user: User = Depends(require_permissions(Perm.POLICIES_READ)),
    db: Session = Depends(get_db),
) -> dict:
    can_all = _can_access_all(current_user)
    stmt = (
        select(Policy)
        .outerjoin(Document, Policy.document_id == Document.id)
        .outerjoin(Policyholder, Policy.policyholder_id == Policyholder.id)
        .outerjoin(Vehicle, Policy.vehicle_id == Vehicle.id)
        .outerjoin(Insurer, Policy.insurer_id == Insurer.id)
        .outerjoin(InsuranceCategory, Policy.category_id == InsuranceCategory.id)
        .options(
            joinedload(Policy.document),
            joinedload(Policy.insurer),
            joinedload(Policy.category),
            joinedload(Policy.policyholder),
            joinedload(Policy.vehicle),
        )
        .where(
            Policy.deleted_at.is_(None),
            or_(Policy.document_id.is_(None), Document.deleted_at.is_(None)),
        )
    )
    if not can_all:
        stmt = stmt.where(
            or_(
                Document.uploaded_by == current_user.id,
                Policy.manually_created_by_user_id == current_user.id,
            )
        )
    if q and q.strip():
        term = q.strip()
        norm_term = term.replace(" ", "").replace("-", "").upper()
        like = f"%{term}%"
        like_norm = f"%{norm_term}%"
        stmt = stmt.where(
            or_(
                Policy.policy_number.ilike(like),
                Policy.quote_number.ilike(like),
                Policyholder.full_name.ilike(like),
                Policyholder.mobile_number.ilike(like),
                Vehicle.registration_number.ilike(like_norm),
                Vehicle.engine_number.ilike(like),
                Vehicle.chassis_number.ilike(like),
                Insurer.name.ilike(like),
            )
        )
    if record_type:
        stmt = stmt.where(Policy.record_type == record_type)
    if creation_source:
        stmt = stmt.where(Policy.creation_source == creation_source)
    if processing_status:
        stmt = stmt.where(Document.processing_status == processing_status)
    if policy_status:
        stmt = stmt.where(Policy.policy_status == policy_status)
    if insurer_code:
        stmt = stmt.where(Insurer.code == insurer_code)
    if category_code:
        stmt = stmt.where(InsuranceCategory.code == category_code)
    if start_from:
        stmt = stmt.where(Policy.start_date >= start_from)
    if start_to:
        stmt = stmt.where(Policy.start_date <= start_to)
    if expiry_from:
        stmt = stmt.where(Policy.expiry_date >= expiry_from)
    if expiry_to:
        stmt = stmt.where(Policy.expiry_date <= expiry_to)
    if uploaded_by_uuid:
        u_obj = db.scalar(select(User).where(User.uuid == uploaded_by_uuid))
        if u_obj:
            stmt = stmt.where(or_(Document.uploaded_by == u_obj.id, Policy.manually_created_by_user_id == u_obj.id))
    if expiring_within_days is not None:
        today = date.today()
        stmt = stmt.where(
            Policy.expiry_date >= today,
            Policy.expiry_date <= today + timedelta(days=expiring_within_days),
        )

    sort_col_map = {
        "created_at": Policy.created_at,
        "start_date": Policy.start_date,
        "expiry_date": Policy.expiry_date,
        "total_premium": Policy.total_premium,
        "policy_number": Policy.policy_number,
    }
    col = sort_col_map[sort_by]
    order_expr = col.asc() if sort_dir == "asc" else col.desc()

    count_stmt = select(func.count()).select_from(stmt.with_only_columns(Policy.id).subquery())
    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(order_expr).offset((page - 1) * page_size).limit(page_size)
    ).unique().all()

    return {
        "items": [_to_list_item(db, p) for p in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def _get_authorized_policy(db: Session, policy_uuid: str, user: User) -> Policy:
    pol = db.scalar(
        select(Policy)
        .options(
            joinedload(Policy.document),
            joinedload(Policy.insurer),
            joinedload(Policy.category),
            joinedload(Policy.policyholder),
            joinedload(Policy.vehicle),
        )
        .where(Policy.uuid == policy_uuid, Policy.deleted_at.is_(None))
    )
    if not pol or (pol.document and pol.document.deleted_at is not None):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    if not _can_access_all(user):
        owner_id = pol.document.uploaded_by if pol.document else pol.manually_created_by_user_id
        if owner_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this policy")
    return pol


@router.get("/{policy_uuid}", response_model=PolicyDetailOut)
def get_policy_detail(
    policy_uuid: str,
    current_user: User = Depends(require_permissions(Perm.POLICIES_READ)),
    db: Session = Depends(get_db),
) -> PolicyDetailOut:
    pol = _get_authorized_policy(db, policy_uuid, current_user)
    base = _to_list_item(db, pol)
    ext = None
    if pol.document_id:
        ext = db.scalar(
            select(DocumentExtraction)
            .options(joinedload(DocumentExtraction.field_confidences))
            .where(DocumentExtraction.document_id == pol.document_id, DocumentExtraction.is_current.is_(True))
        )

    ownership = ActivityOwnershipOut(
        uploaded_by_name=_user_name(db, pol.document.uploaded_by) if pol.document else None,
        uploaded_at=pol.document.created_at if pol.document else None,
        processing_method=pol.document.processing_method if pol.document else None,
        ocr_processed_by=ext.processed_by if ext else None,
        ocr_processed_at=pol.document.last_processed_at if pol.document else None,
        manually_created_by_name=_user_name(db, pol.manually_created_by_user_id),
        last_modified_by_name=_user_name(db, pol.last_modified_by_user_id),
        last_modified_at=pol.updated_at,
        verified_by_name=_user_name(db, pol.verified_by_user_id or (pol.document.verified_by if pol.document else None)),
        verified_at=pol.verified_at or (pol.document.verified_at if pol.document else None),
        creation_source=pol.creation_source,
        processing_status=pol.document.processing_status if pol.document else ("DRAFT" if pol.is_draft else "MANUAL_ENTRY"),
        has_document=pol.document is not None,
    )

    return PolicyDetailOut(
        **base.model_dump(),
        insurer_code=pol.insurer.code if pol.insurer else None,
        issue_date=pol.issue_date,
        renewal_date=pol.renewal_date,
        gst_amount=pol.gst_amount,
        payment_frequency=pol.payment_frequency,
        idv=pol.idv,
        description=pol.description,
        internal_remarks=pol.internal_remarks,
        notes=pol.notes,
        category_specific_data=pol.category_specific_data,
        policyholder=PolicyholderOut(
            uuid=pol.policyholder.uuid,
            full_name=pol.policyholder.full_name,
            mobile_number=pol.policyholder.mobile_number,
            email=pol.policyholder.email,
            address=pol.policyholder.address,
            dob=pol.policyholder.dob,
            customer_code=pol.policyholder.customer_code,
        )
        if pol.policyholder
        else None,
        vehicle=VehicleOut(
            uuid=pol.vehicle.uuid,
            registration_number=pol.vehicle.registration_number,
            engine_number=pol.vehicle.engine_number,
            chassis_number=pol.vehicle.chassis_number,
            make=pol.vehicle.make,
            model=pol.vehicle.model,
            variant=pol.vehicle.variant,
            fuel_type=pol.vehicle.fuel_type,
            manufacturing_year=pol.vehicle.manufacturing_year,
            registration_date=pol.vehicle.registration_date,
            registration_city=pol.vehicle.registration_city,
            registration_state=pol.vehicle.registration_state,
            seating_capacity=pol.vehicle.seating_capacity,
            cubic_capacity=pol.vehicle.cubic_capacity,
        )
        if pol.vehicle
        else None,
        overall_confidence=ext.overall_confidence if ext else None,
        engine_used=ext.engine_used if ext else None,
        original_filename=pol.document.original_filename if pol.document else None,
        page_count=pol.document.page_count if pol.document else 0,
        is_scanned=pol.document.is_scanned if pol.document else False,
        field_confidences=[
            {
                "field_name": f.field_name,
                "field_value": f.field_value,
                "confidence": f.confidence,
                "source_page": f.source_page,
                "source_snippet": f.source_snippet,
                "extraction_method": f.extraction_method,
                "verification_status": f.verification_status,
                "is_corrected": f.is_corrected,
            }
            for f in (ext.field_confidences if ext else [])
        ],
        validation_warnings=(ext.extracted_json or {}).get("validation_warnings", []) if ext else [],
        activity_ownership=ownership,
    )


@router.get("/{policy_uuid}/timeline", response_model=dict)
def get_policy_timeline(
    policy_uuid: str,
    current_user: User = Depends(require_permissions(Perm.POLICIES_READ)),
    db: Session = Depends(get_db),
) -> dict:
    pol = _get_authorized_policy(db, policy_uuid, current_user)
    events: list[dict] = []

    resource_ids = [pol.uuid]
    if pol.document:
        resource_ids.append(pol.document.uuid)

    logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.resource_id.in_(resource_ids))
        .order_by(AuditLog.created_at.desc())
    ).all()
    for l in logs:
        actor = "System (OCR Worker)" if l.actor_type == "SYSTEM" else (_user_name(db, l.user_id) or "System")
        events.append(
            {
                "timestamp": l.created_at,
                "actor": actor,
                "actor_type": l.actor_type,
                "action": l.action,
                "resource_type": l.resource_type,
                "details": l.changes_json or l.metadata_json,
            }
        )

    hist_rows = db.scalars(
        select(ExtractionFieldHistory)
        .where(ExtractionFieldHistory.policy_id == pol.id)
        .order_by(ExtractionFieldHistory.changed_at.desc())
    ).all()
    for h in hist_rows:
        events.append(
            {
                "timestamp": h.changed_at,
                "actor": _user_name(db, h.changed_by_user_id) or "System",
                "actor_type": "USER",
                "action": f"FIELD_CORRECTED:{h.field_name}",
                "resource_type": "extraction_field",
                "details": {
                    "field": h.field_name,
                    "previous": h.previous_value,
                    "new": h.new_value,
                },
            }
        )

    events.sort(key=lambda e: e["timestamp"], reverse=True)
    return {"policy_uuid": pol.uuid, "events": events}


@router.patch("/{policy_uuid}", response_model=PolicyDetailOut)
def update_policy(
    policy_uuid: str,
    payload: PolicyUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.POLICIES_EDIT)),
    db: Session = Depends(get_db),
) -> PolicyDetailOut:
    pol = _get_authorized_policy(db, policy_uuid, current_user)
    data = payload.model_dump(exclude_unset=True)
    changes: dict[str, dict[str, str | None]] = {}

    def _track(field_name: str, old_val: object, new_val: object) -> None:
        old_s = str(old_val) if old_val is not None else None
        new_s = str(new_val) if new_val is not None else None
        if old_s != new_s:
            changes[field_name] = {"previous": old_s, "new": new_s}
            db.add(
                ExtractionFieldHistory(
                    document_id=pol.document_id,
                    policy_id=pol.id,
                    field_name=field_name,
                    previous_value=old_s,
                    new_value=new_s,
                    changed_by_user_id=current_user.id,
                    change_source="MANUAL_CORRECTION",
                )
            )

    if "insurer_code" in data and data["insurer_code"]:
        ins = db.scalar(select(Insurer).where(Insurer.code == data["insurer_code"]))
        if ins:
            pol.insurer_id = ins.id
    if "category_code" in data and data["category_code"]:
        cat = db.scalar(select(InsuranceCategory).where(InsuranceCategory.code == data["category_code"]))
        if cat:
            pol.category_id = cat.id

    for attr in (
        "record_type",
        "policy_number",
        "quote_number",
        "product_name",
        "policy_status",
        "issue_date",
        "start_date",
        "expiry_date",
        "renewal_date",
        "net_premium",
        "gst_amount",
        "total_premium",
        "payment_frequency",
        "idv",
        "description",
        "internal_remarks",
        "notes",
        "category_specific_data",
    ):
        if attr in data:
            _track(attr, getattr(pol, attr), data[attr])
            setattr(pol, attr, data[attr])

    if pol.document and "record_type" in data and data["record_type"]:
        pol.document.document_type = data["record_type"]

    ph_keys = {"policyholder_name", "mobile_number", "email", "address"}
    if any(k in data for k in ph_keys):
        if not pol.policyholder:
            pol.policyholder = Policyholder(full_name=data.get("policyholder_name") or "Unknown")
            db.add(pol.policyholder)
            db.flush()
        if "policyholder_name" in data and data["policyholder_name"]:
            _track("policyholder_name", pol.policyholder.full_name, data["policyholder_name"])
            pol.policyholder.full_name = data["policyholder_name"]
        if "mobile_number" in data:
            _track("mobile_number", pol.policyholder.mobile_number, data["mobile_number"])
            pol.policyholder.mobile_number = data["mobile_number"]
        if "email" in data:
            _track("email", pol.policyholder.email, data["email"])
            pol.policyholder.email = data["email"]
        if "address" in data:
            _track("address", pol.policyholder.address, data["address"])
            pol.policyholder.address = data["address"]

    veh_map = {
        "registration_number": "registration_number",
        "engine_number": "engine_number",
        "chassis_number": "chassis_number",
        "vehicle_make": "make",
        "vehicle_model": "model",
        "variant": "variant",
        "fuel_type": "fuel_type",
        "manufacturing_year": "manufacturing_year",
        "registration_date": "registration_date",
        "registration_city": "registration_city",
        "registration_state": "registration_state",
        "seating_capacity": "seating_capacity",
        "cubic_capacity": "cubic_capacity",
    }
    if any(k in data for k in veh_map):
        if not pol.vehicle:
            pol.vehicle = Vehicle()
            db.add(pol.vehicle)
            db.flush()
        for src_k, dst_attr in veh_map.items():
            if src_k in data:
                _track(src_k, getattr(pol.vehicle, dst_attr), data[src_k])
                setattr(pol.vehicle, dst_attr, data[src_k])

    pol.last_modified_by_user_id = current_user.id

    if pol.document_id:
        prev_ext = db.scalar(
            select(DocumentExtraction)
            .options(joinedload(DocumentExtraction.field_confidences))
            .where(DocumentExtraction.document_id == pol.document_id, DocumentExtraction.is_current.is_(True))
        )
        if prev_ext:
            for fc in prev_ext.field_confidences:
                if fc.field_name in changes:
                    fc.is_corrected = True
                    fc.verification_status = "CORRECTED"
                    fc.field_value = changes[fc.field_name]["new"]

    record_audit(
        db,
        action="POLICY_UPDATED",
        resource_type="policy",
        resource_id=pol.uuid,
        user_id=current_user.id,
        metadata={"updated_fields": list(changes.keys()), "note": data.get("correction_note")},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return get_policy_detail(policy_uuid=policy_uuid, current_user=current_user, db=db)


@router.post("/{policy_uuid}/verify", response_model=PolicyDetailOut)
def verify_policy(
    policy_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.POLICIES_VERIFY)),
    db: Session = Depends(get_db),
) -> PolicyDetailOut:
    pol = _get_authorized_policy(db, policy_uuid, current_user)
    now = datetime.now(timezone.utc)
    pol.is_verified = True
    pol.verified_by_user_id = current_user.id
    pol.verified_at = now
    pol.last_modified_by_user_id = current_user.id
    if pol.document:
        pol.document.processing_status = "VERIFIED"
        pol.document.verified_by = current_user.id
        pol.document.verified_at = now

    record_audit(
        db,
        action="POLICY_VERIFIED",
        resource_type="policy",
        resource_id=pol.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return get_policy_detail(policy_uuid=policy_uuid, current_user=current_user, db=db)


@router.post("/{policy_uuid}/reject", response_model=PolicyDetailOut)
def reject_policy(
    policy_uuid: str,
    payload: RejectPolicyRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.POLICIES_VERIFY)),
    db: Session = Depends(get_db),
) -> PolicyDetailOut:
    pol = _get_authorized_policy(db, policy_uuid, current_user)
    pol.is_verified = False
    pol.verified_by_user_id = None
    pol.verified_at = None
    pol.last_modified_by_user_id = current_user.id
    if pol.document:
        pol.document.processing_status = "REJECTED"

    record_audit(
        db,
        action="POLICY_REJECTED",
        resource_type="policy",
        resource_id=pol.uuid,
        user_id=current_user.id,
        metadata={"reason": payload.reason},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return get_policy_detail(policy_uuid=policy_uuid, current_user=current_user, db=db)


@router.delete("/{policy_uuid}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_policy(
    policy_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_DELETE)),
    db: Session = Depends(get_db),
) -> None:
    pol = _get_authorized_policy(db, policy_uuid, current_user)
    now = datetime.now(timezone.utc)
    pol.deleted_at = now
    pol.last_modified_by_user_id = current_user.id
    if pol.document:
        pol.document.deleted_at = now
    record_audit(
        db,
        action="POLICY_DELETED",
        resource_type="policy",
        resource_id=pol.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()


@router.post("/{policy_uuid}/attach-pdf", response_model=PolicyDetailOut)
async def attach_manual_pdf(
    policy_uuid: str,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_UPLOAD)),
    db: Session = Depends(get_db),
) -> PolicyDetailOut:
    """Attach a PDF (e.g. handwritten/scanned) to a policy manually without running OCR."""
    pol = _get_authorized_policy(db, policy_uuid, current_user)
    if pol.document_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This policy already has an attached PDF document.",
        )

    raw = await file.read()
    validated = validate_pdf_upload(
        filename=file.filename or "document.pdf",
        content_type=file.content_type,
        data=raw,
    )
    doc_uuid = str(uuid_lib.uuid4())
    storage_key = get_storage_backend().save_pdf(validated.data, document_uuid=doc_uuid)
    doc = Document(
        uuid=doc_uuid,
        original_filename=(file.filename or "document.pdf")[:255],
        storage_key=storage_key,
        sha256_hash=validated.sha256_hash,
        mime_type="application/pdf",
        file_size_bytes=validated.file_size_bytes,
        page_count=validated.page_count,
        is_scanned=validated.is_scanned_hint,
        document_type=pol.record_type,
        processing_status="MANUAL_ENTRY",
        processing_method="manual_entry",
        document_source="MANUAL_ATTACHMENT",
        uploaded_by=current_user.id,
    )
    db.add(doc)
    db.flush()
    db.add(
        DocumentVersion(
            document_id=doc.id,
            version_number=1,
            storage_key=storage_key,
            sha256_hash=validated.sha256_hash,
            created_by=current_user.id,
        )
    )
    pol.document_id = doc.id
    pol.document = doc
    pol.last_modified_by_user_id = current_user.id

    record_audit(
        db,
        action="MANUAL_PDF_ATTACHED",
        resource_type="policy",
        resource_id=pol.uuid,
        user_id=current_user.id,
        metadata={"document_uuid": doc.uuid, "filename": doc.original_filename, "ocr_skipped": True},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return get_policy_detail(policy_uuid=policy_uuid, current_user=current_user, db=db)
