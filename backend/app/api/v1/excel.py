import json
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_client_ip, require_permissions
from app.api.v1.policies import _can_access_all, _user_name
from app.core.permissions import Perm
from app.db.session import get_db
from app.models.auth import User
from app.models.document import Document
from app.models.operations import ExcelImportBatch, ExcelImportRow
from app.models.policy import Policy, Policyholder, Vehicle
from app.models.reference import InsuranceCategory, Insurer
from app.services.audit_service import record_audit
from app.services.excel_service import (
    build_policies_workbook,
    build_reconciliation_workbook,
    parse_excel_date,
    parse_excel_decimal,
    read_excel_rows,
)

router = APIRouter(prefix="/excel", tags=["Excel Import & Export"])

STANDARD_FIELDS = [
    "policy_number",
    "insurer_name",
    "policyholder_name",
    "vehicle_reg",
    "start_date",
    "expiry_date",
    "total_premium",
]


class ExportRequest(BaseModel):
    policy_uuids: list[str] | None = None
    q: str | None = None
    insurer_code: str | None = None
    category_code: str | None = None
    record_type: str | None = None
    processing_status: str | None = None


@router.post("/preview", response_model=dict)
async def preview_excel(
    file: UploadFile = File(...),
    current_user: User = Depends(require_permissions(Perm.EXCEL_IMPORT)),
) -> dict:
    raw = await file.read()
    try:
        headers, rows = read_excel_rows(file.filename or "upload.xlsx", raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unable to parse Excel file.")

    return {
        "filename": file.filename,
        "headers": headers,
        "total_rows": len(rows),
        "sample_rows": rows[:5],
        "standard_fields": STANDARD_FIELDS,
    }


@router.post("/import", response_model=dict, status_code=status.HTTP_201_CREATED)
async def import_and_reconcile_excel(
    request: Request,
    file: UploadFile = File(...),
    column_mapping: str = Form(...),
    default_insurer_code: str | None = Form(None),
    current_user: User = Depends(require_permissions(Perm.EXCEL_IMPORT)),
    db: Session = Depends(get_db),
) -> dict:
    try:
        mapping: dict[str, str] = json.loads(column_mapping)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid column_mapping JSON")

    raw = await file.read()
    try:
        _, rows = read_excel_rows(file.filename or "import.xlsx", raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    insurers_by_name = {i.name.lower(): i for i in db.scalars(select(Insurer)).all()}
    insurers_by_code = {i.code.lower(): i for i in insurers_by_name.values()}
    default_ins = insurers_by_code.get(default_insurer_code.lower()) if default_insurer_code else None

    batch = ExcelImportBatch(
        original_filename=(file.filename or "import.xlsx")[:255],
        uploaded_by=current_user.id,
        total_rows=len(rows),
        processing_status="PROCESSING",
        column_mapping_json=mapping,
    )
    db.add(batch)
    db.flush()

    seen_keys: set[tuple[int | None, str]] = set()
    counts = {
        "valid": 0,
        "invalid": 0,
        "duplicate": 0,
        "matched": 0,
        "missing_pdf": 0,
        "mismatch": 0,
        "processed": 0,
    }

    for idx, raw_row in enumerate(rows, start=1):
        def _val(std_key: str) -> Any:
            col = mapping.get(std_key)
            return raw_row.get(col) if col else None

        pol_no_raw = _val("policy_number")
        pol_no = str(pol_no_raw).strip() if pol_no_raw is not None and str(pol_no_raw).strip() else None
        holder = str(_val("policyholder_name")).strip() if _val("policyholder_name") else None
        reg_raw = _val("vehicle_reg")
        reg = str(reg_raw).replace(" ", "").replace("-", "").upper() if reg_raw else None
        ins_raw = str(_val("insurer_name")).strip() if _val("insurer_name") else None
        ins_obj = (
            insurers_by_code.get(ins_raw.lower()) or insurers_by_name.get(ins_raw.lower())
            if ins_raw
            else default_ins
        )
        start_dt = parse_excel_date(_val("start_date"))
        expiry_dt = parse_excel_date(_val("expiry_date"))
        prem_val = parse_excel_decimal(_val("total_premium"))

        if not pol_no:
            counts["invalid"] += 1
            db.add(
                ExcelImportRow(
                    batch_id=batch.id,
                    row_number=idx,
                    insurer_id=ins_obj.id if ins_obj else None,
                    policyholder_name=holder,
                    vehicle_reg=reg,
                    tracker_status="INVALID",
                    raw_data_json=raw_row,
                    error_message="Missing required policy_number",
                )
            )
            continue

        counts["valid"] += 1
        dedup_key = (ins_obj.id if ins_obj else None, pol_no.upper())
        if dedup_key in seen_keys:
            counts["duplicate"] += 1
            db.add(
                ExcelImportRow(
                    batch_id=batch.id,
                    row_number=idx,
                    insurer_id=ins_obj.id if ins_obj else None,
                    policy_number=pol_no,
                    policyholder_name=holder,
                    vehicle_reg=reg,
                    tracker_status="DUPLICATE",
                    raw_data_json=raw_row,
                    error_message="Duplicate policy number within Excel file",
                )
            )
            continue
        seen_keys.add(dedup_key)

        # Match existing policy in DB by insurer + policy_number (or policy_number if insurer unset)
        pol_stmt = (
            select(Policy)
            .options(joinedload(Policy.policyholder), joinedload(Policy.vehicle), joinedload(Policy.document))
            .where(Policy.policy_number == pol_no, Policy.deleted_at.is_(None))
        )
        if ins_obj:
            pol_stmt = pol_stmt.where(Policy.insurer_id == ins_obj.id)
        existing_pol = db.scalar(pol_stmt)

        if not existing_pol or existing_pol.document_id is None:
            counts["missing_pdf"] += 1
            counts["processed"] += 1
            db.add(
                ExcelImportRow(
                    batch_id=batch.id,
                    row_number=idx,
                    insurer_id=ins_obj.id if ins_obj else None,
                    matched_policy_id=existing_pol.id if existing_pol else None,
                    policy_number=pol_no,
                    policyholder_name=holder,
                    vehicle_reg=reg,
                    tracker_status="MISSING_PDF",
                    raw_data_json=raw_row,
                    error_message="Policy PDF not uploaded or not linked in database",
                )
            )
            continue

        # Check for data mismatches against DB policy
        mismatches: dict[str, dict[str, Any]] = {}
        if holder and existing_pol.policyholder and holder.lower() not in existing_pol.policyholder.full_name.lower() and existing_pol.policyholder.full_name.lower() not in holder.lower():
            mismatches["policyholder_name"] = {"excel": holder, "db": existing_pol.policyholder.full_name}
        if reg and existing_pol.vehicle and existing_pol.vehicle.registration_number and reg != existing_pol.vehicle.registration_number.upper():
            mismatches["vehicle_reg"] = {"excel": reg, "db": existing_pol.vehicle.registration_number}
        if prem_val is not None and existing_pol.total_premium is not None and abs(prem_val - float(existing_pol.total_premium)) > 1.0:
            mismatches["total_premium"] = {"excel": prem_val, "db": float(existing_pol.total_premium)}
        if start_dt and existing_pol.start_date and start_dt != existing_pol.start_date:
            mismatches["start_date"] = {"excel": start_dt.isoformat(), "db": existing_pol.start_date.isoformat()}
        if expiry_dt and existing_pol.expiry_date and expiry_dt != existing_pol.expiry_date:
            mismatches["expiry_date"] = {"excel": expiry_dt.isoformat(), "db": existing_pol.expiry_date.isoformat()}

        counts["processed"] += 1
        if mismatches:
            counts["mismatch"] += 1
            db.add(
                ExcelImportRow(
                    batch_id=batch.id,
                    row_number=idx,
                    insurer_id=ins_obj.id if ins_obj else existing_pol.insurer_id,
                    matched_policy_id=existing_pol.id,
                    policy_number=pol_no,
                    policyholder_name=holder,
                    vehicle_reg=reg,
                    tracker_status="DATA_MISMATCH",
                    raw_data_json=raw_row,
                    mismatch_details_json=mismatches,
                    error_message=f"Mismatched fields: {', '.join(mismatches.keys())}",
                )
            )
        else:
            counts["matched"] += 1
            db.add(
                ExcelImportRow(
                    batch_id=batch.id,
                    row_number=idx,
                    insurer_id=ins_obj.id if ins_obj else existing_pol.insurer_id,
                    matched_policy_id=existing_pol.id,
                    policy_number=pol_no,
                    policyholder_name=holder,
                    vehicle_reg=reg,
                    tracker_status="MATCHED",
                    raw_data_json=raw_row,
                )
            )

    batch.valid_rows = counts["valid"]
    batch.invalid_rows = counts["invalid"]
    batch.duplicate_rows = counts["duplicate"]
    batch.matched_rows = counts["matched"]
    batch.missing_pdf_rows = counts["missing_pdf"]
    batch.mismatch_rows = counts["mismatch"]
    batch.processed_rows = counts["processed"]
    batch.processing_status = "COMPLETED"
    batch.reconciliation_summary_json = counts

    record_audit(
        db,
        action="EXCEL_IMPORT_RECONCILED",
        resource_type="excel_batch",
        resource_id=batch.uuid,
        user_id=current_user.id,
        metadata={"filename": batch.original_filename, **counts},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return get_excel_batch(batch_uuid=batch.uuid, current_user=current_user, db=db)


@router.get("/batches", response_model=dict)
def list_excel_batches(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_permissions(Perm.EXCEL_IMPORT)),
    db: Session = Depends(get_db),
) -> dict:
    can_all = _can_access_all(current_user)
    stmt = select(ExcelImportBatch)
    if not can_all:
        stmt = stmt.where(ExcelImportBatch.uploaded_by == current_user.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ExcelImportBatch.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [
            {
                "uuid": b.uuid,
                "original_filename": b.original_filename,
                "uploaded_by_name": _user_name(db, b.uploaded_by),
                "total_rows": b.total_rows,
                "valid_rows": b.valid_rows,
                "invalid_rows": b.invalid_rows,
                "duplicate_rows": b.duplicate_rows,
                "matched_rows": b.matched_rows,
                "missing_pdf_rows": b.missing_pdf_rows,
                "mismatch_rows": b.mismatch_rows,
                "processed_rows": b.processed_rows,
                "processing_status": b.processing_status,
                "created_at": b.created_at,
            }
            for b in rows
        ],
        "total": total,
    }


@router.get("/batches/{batch_uuid}", response_model=dict)
def get_excel_batch(
    batch_uuid: str,
    tracker_status: str | None = Query(None),
    current_user: User = Depends(require_permissions(Perm.EXCEL_IMPORT)),
    db: Session = Depends(get_db),
) -> dict:
    batch = db.scalar(select(ExcelImportBatch).where(ExcelImportBatch.uuid == batch_uuid))
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import batch not found")
    if not _can_access_all(current_user) and batch.uploaded_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    row_stmt = select(ExcelImportRow).where(ExcelImportRow.batch_id == batch.id)
    if tracker_status:
        row_stmt = row_stmt.where(ExcelImportRow.tracker_status == tracker_status)
    rows = db.scalars(row_stmt.order_by(ExcelImportRow.row_number.asc())).all()

    return {
        "uuid": batch.uuid,
        "original_filename": batch.original_filename,
        "uploaded_by_name": _user_name(db, batch.uploaded_by),
        "total_rows": batch.total_rows,
        "valid_rows": batch.valid_rows,
        "invalid_rows": batch.invalid_rows,
        "duplicate_rows": batch.duplicate_rows,
        "matched_rows": batch.matched_rows,
        "missing_pdf_rows": batch.missing_pdf_rows,
        "mismatch_rows": batch.mismatch_rows,
        "processed_rows": batch.processed_rows,
        "processing_status": batch.processing_status,
        "created_at": batch.created_at,
        "rows": [
            {
                "row_number": r.row_number,
                "policy_number": r.policy_number,
                "policyholder_name": r.policyholder_name,
                "vehicle_reg": r.vehicle_reg,
                "tracker_status": r.tracker_status,
                "mismatch_details": r.mismatch_details_json,
                "error_message": r.error_message,
            }
            for r in rows
        ],
    }


@router.get("/batches/{batch_uuid}/download-reconciliation")
def download_reconciliation_excel(
    batch_uuid: str,
    failed_only: bool = Query(False),
    current_user: User = Depends(require_permissions(Perm.EXCEL_IMPORT)),
    db: Session = Depends(get_db),
) -> Response:
    batch = db.scalar(select(ExcelImportBatch).where(ExcelImportBatch.uuid == batch_uuid))
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import batch not found")
    if not _can_access_all(current_user) and batch.uploaded_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    stmt = select(ExcelImportRow).where(ExcelImportRow.batch_id == batch.id)
    if failed_only:
        stmt = stmt.where(ExcelImportRow.tracker_status != "MATCHED")
    rows = db.scalars(stmt.order_by(ExcelImportRow.row_number.asc())).all()

    payload = [
        {
            "row_number": r.row_number,
            "tracker_status": r.tracker_status,
            "policy_number": r.policy_number,
            "policyholder_name": r.policyholder_name,
            "vehicle_reg": r.vehicle_reg,
            "details": json.dumps(r.mismatch_details_json) if r.mismatch_details_json else (r.error_message or ""),
        }
        for r in rows
    ]
    xlsx_bytes = build_reconciliation_workbook(payload)
    fname = f"reconciliation_{batch.uuid[:8]}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/export")
def export_policies_excel(
    payload: ExportRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.EXCEL_EXPORT)),
    db: Session = Depends(get_db),
) -> Response:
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
    if payload.policy_uuids:
        stmt = stmt.where(Policy.uuid.in_(payload.policy_uuids))
    if payload.insurer_code:
        stmt = stmt.where(Insurer.code == payload.insurer_code)
    if payload.category_code:
        stmt = stmt.where(InsuranceCategory.code == payload.category_code)
    if payload.record_type:
        stmt = stmt.where(Policy.record_type == payload.record_type)
    if payload.processing_status:
        stmt = stmt.where(Document.processing_status == payload.processing_status)
    if payload.q and payload.q.strip():
        like = f"%{payload.q.strip()}%"
        stmt = stmt.where(
            or_(
                Policy.policy_number.ilike(like),
                Policy.quote_number.ilike(like),
                Policyholder.full_name.ilike(like),
                Policyholder.mobile_number.ilike(like),
                Vehicle.registration_number.ilike(like),
                Vehicle.engine_number.ilike(like),
                Vehicle.chassis_number.ilike(like),
            )
        )

    policies = db.scalars(stmt.order_by(Policy.created_at.desc())).unique().all()
    export_rows = []
    for p in policies:
        uploader_id = p.document.uploaded_by if p.document else p.manually_created_by_user_id
        export_rows.append(
            {
                "policy_number": p.policy_number or p.quote_number,
                "policyholder_name": p.policyholder.full_name if p.policyholder else None,
                "mobile_number": p.policyholder.mobile_number if p.policyholder else None,
                "vehicle_reg": p.vehicle.registration_number if p.vehicle else None,
                "engine_number": p.vehicle.engine_number if p.vehicle else None,
                "chassis_number": p.vehicle.chassis_number if p.vehicle else None,
                "insurer_name": p.insurer.name if p.insurer else None,
                "category_name": p.category.name if p.category else None,
                "start_date": p.start_date,
                "expiry_date": p.expiry_date,
                "total_premium": p.total_premium,
                "policy_status": p.policy_status or (p.document.processing_status if p.document else "MANUAL_ENTRY"),
                "uploaded_by_name": _user_name(db, uploader_id),
                "created_at": p.created_at.replace(tzinfo=None) if p.created_at else None,
            }
        )

    xlsx_bytes = build_policies_workbook(export_rows)
    record_audit(
        db,
        action="POLICIES_EXPORTED_EXCEL",
        resource_type="policy",
        user_id=current_user.id,
        metadata={"exported_count": len(export_rows)},
        ip_address=get_client_ip(request),
        commit=True,
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="policies_export.xlsx"'},
    )
