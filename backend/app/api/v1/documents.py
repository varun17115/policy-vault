from datetime import datetime, timezone
import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_client_ip, get_current_user, require_permissions
from app.core.config import get_settings
from app.core.permissions import Perm, RoleName
from app.core.security import create_signed_download_token, decode_signed_download_token
from app.db.session import get_db
from app.models.auth import User
from app.models.document import Document, DocumentExtraction, DocumentProcessingJob, ExtractionFieldHistory
from app.models.policy import Policy
from app.repositories.user_repository import extract_roles_and_permissions, get_user_by_uuid
from app.schemas.documents import (
    DocumentDetailOut,
    DocumentListItem,
    DocumentUploadItem,
    DocumentUploadResponse,
    ExtractionOut,
    FieldConfidenceOut,
)
from app.services.audit_service import record_audit
from app.services.document_service import ingest_pdf_document
from app.services.storage_service import get_storage_backend
from app.workers.document_tasks import process_document_task

router = APIRouter(prefix="/documents", tags=["Documents"])


def _can_access_all_docs(user: User) -> bool:
    roles, perms = extract_roles_and_permissions(user)
    return RoleName.ADMIN.value in roles or Perm.DOCUMENTS_READ_ALL.value in perms


def _enqueue_ocr(doc_id: int, job_id: int, background_tasks: BackgroundTasks) -> None:
    settings = get_settings()
    if settings.CELERY_TASK_ALWAYS_EAGER:
        background_tasks.add_task(process_document_task, doc_id, job_id)
    else:
        process_document_task.delay(doc_id, job_id)


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_documents(
    request: Request,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_UPLOAD)),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files provided")

    uploaded: list[DocumentUploadItem] = []
    errors: list[dict[str, str]] = []
    ip = get_client_ip(request)

    for f in files:
        try:
            raw = await f.read()
            doc, job, is_dup = ingest_pdf_document(
                db,
                filename=f.filename or "document.pdf",
                content_type=f.content_type,
                data=raw,
                uploaded_by_id=current_user.id,
                ip_address=ip,
            )
            if not is_dup and job:
                _enqueue_ocr(doc.id, job.id, background_tasks)
            uploaded.append(
                DocumentUploadItem(
                    document_uuid=doc.uuid,
                    original_filename=doc.original_filename,
                    sha256_hash=doc.sha256_hash,
                    file_size_bytes=doc.file_size_bytes,
                    page_count=doc.page_count,
                    processing_status=doc.processing_status,
                    job_uuid=job.uuid if job else None,
                    is_duplicate=is_dup,
                )
            )
        except HTTPException as exc:
            errors.append({"filename": f.filename or "unknown", "error": str(exc.detail)})
        except Exception:
            errors.append({"filename": f.filename or "unknown", "error": "Failed to process uploaded file"})

    return DocumentUploadResponse(uploaded=uploaded, errors=errors)


@router.get("", response_model=dict)
def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    document_type: str | None = Query(None),
    include_deleted: bool = Query(False),
    mine_only: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    can_all = _can_access_all_docs(current_user)
    stmt = select(Document)
    if not can_all or mine_only:
        stmt = stmt.where(Document.uploaded_by == current_user.id)
    if not (include_deleted and can_all):
        stmt = stmt.where(Document.deleted_at.is_(None))
    if status_filter:
        stmt = stmt.where(Document.processing_status == status_filter)
    if document_type:
        stmt = stmt.where(Document.document_type == document_type)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    docs = db.scalars(
        stmt.order_by(Document.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items: list[DocumentListItem] = []
    for d in docs:
        uploader = db.scalar(select(User).where(User.id == d.uploaded_by))
        pol = db.scalar(
            select(Policy)
            .options(
                joinedload(Policy.insurer),
                joinedload(Policy.category),
                joinedload(Policy.policyholder),
                joinedload(Policy.vehicle),
            )
            .where(Policy.document_id == d.id)
        )
        items.append(
            DocumentListItem(
                uuid=d.uuid,
                original_filename=d.original_filename,
                file_size_bytes=d.file_size_bytes,
                page_count=d.page_count,
                is_scanned=d.is_scanned,
                document_type=d.document_type,
                processing_status=d.processing_status,
                is_archived=d.is_archived,
                is_deleted=d.is_deleted,
                uploaded_by_name=uploader.full_name if uploader else None,
                uploaded_by_uuid=uploader.uuid if uploader else None,
                created_at=d.created_at,
                policy_uuid=pol.uuid if pol else None,
                policy_number=pol.policy_number if pol else None,
                quote_number=pol.quote_number if pol else None,
                insurer_name=pol.insurer.name if pol and pol.insurer else None,
                category_name=pol.category.name if pol and pol.category else None,
                policyholder_name=pol.policyholder.full_name if pol and pol.policyholder else None,
                vehicle_reg=pol.vehicle.registration_number if pol and pol.vehicle else None,
            )
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _get_authorized_document(db: Session, doc_uuid: str, user: User, *, allow_deleted: bool = False) -> Document:
    stmt = select(Document).where(Document.uuid == doc_uuid)
    if not allow_deleted:
        stmt = stmt.where(Document.deleted_at.is_(None))
    doc = db.scalar(stmt)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if not _can_access_all_docs(user) and doc.uploaded_by != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this document")
    return doc


@router.get("/download-signed")
def download_document_signed(
    token: str = Query(...),
    request: Request = None,
    db: Session = Depends(get_db),
) -> Response:
    try:
        payload = decode_signed_download_token(token)
        doc_uuid = payload["doc"]
        user_uuid = payload["uid"]
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Download URL has expired")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid download token")

    user = get_user_by_uuid(db, user_uuid)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable")

    doc = _get_authorized_document(db, doc_uuid, user)
    pdf_bytes = get_storage_backend().read_bytes(doc.storage_key)
    record_audit(
        db,
        action="DOCUMENT_DOWNLOADED",
        resource_type="document",
        resource_id=doc.uuid,
        user_id=user.id,
        metadata={"filename": doc.original_filename, "via": "signed_url"},
        ip_address=get_client_ip(request) if request else None,
        commit=True,
    )
    safe_name = doc.original_filename.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{doc_uuid}", response_model=DocumentDetailOut)
def get_document_detail(
    doc_uuid: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    doc = _get_authorized_document(db, doc_uuid, current_user)
    uploader = db.scalar(select(User).where(User.id == doc.uploaded_by))
    pol = db.scalar(
        select(Policy)
        .options(
            joinedload(Policy.insurer),
            joinedload(Policy.category),
            joinedload(Policy.policyholder),
            joinedload(Policy.vehicle),
        )
        .where(Policy.document_id == doc.id)
    )
    current_ext = db.scalar(
        select(DocumentExtraction)
        .options(joinedload(DocumentExtraction.field_confidences))
        .where(DocumentExtraction.document_id == doc.id, DocumentExtraction.is_current.is_(True))
    )
    hist_count = db.scalar(
        select(func.count(DocumentExtraction.id)).where(DocumentExtraction.document_id == doc.id)
    ) or 0

    ext_out = None
    if current_ext:
        ext_out = ExtractionOut(
            version=current_ext.version,
            engine_used=current_ext.engine_used,
            overall_confidence=current_ext.overall_confidence,
            extracted_json=current_ext.extracted_json,
            raw_text=current_ext.raw_text,
            correction_note=current_ext.correction_note,
            created_at=current_ext.created_at,
            fields=[
                FieldConfidenceOut(
                    field_name=f.field_name,
                    field_value=f.field_value,
                    confidence=f.confidence,
                    source_page=f.source_page,
                    source_snippet=f.source_snippet,
                    extraction_method=f.extraction_method,
                    verification_status=f.verification_status,
                    is_corrected=f.is_corrected,
                )
                for f in current_ext.field_confidences
            ],
        )

    return DocumentDetailOut(
        uuid=doc.uuid,
        original_filename=doc.original_filename,
        sha256_hash=doc.sha256_hash,
        file_size_bytes=doc.file_size_bytes,
        page_count=doc.page_count,
        is_scanned=doc.is_scanned,
        document_type=doc.document_type,
        processing_status=doc.processing_status,
        is_archived=doc.is_archived,
        is_deleted=doc.is_deleted,
        uploaded_by_name=uploader.full_name if uploader else None,
        uploaded_by_uuid=uploader.uuid if uploader else None,
        created_at=doc.created_at,
        verified_at=doc.verified_at,
        policy_uuid=pol.uuid if pol else None,
        policy_number=pol.policy_number if pol else None,
        quote_number=pol.quote_number if pol else None,
        insurer_name=pol.insurer.name if pol and pol.insurer else None,
        category_name=pol.category.name if pol and pol.category else None,
        policyholder_name=pol.policyholder.full_name if pol and pol.policyholder else None,
        vehicle_reg=pol.vehicle.registration_number if pol and pol.vehicle else None,
        current_extraction=ext_out,
        extraction_history_count=hist_count,
    )


@router.get("/{doc_uuid}/download")
def download_document(
    doc_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_DOWNLOAD)),
    db: Session = Depends(get_db),
) -> Response:
    doc = _get_authorized_document(db, doc_uuid, current_user)
    storage = get_storage_backend()
    pdf_bytes = storage.read_bytes(doc.storage_key)
    record_audit(
        db,
        action="DOCUMENT_DOWNLOADED",
        resource_type="document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        metadata={"filename": doc.original_filename},
        ip_address=get_client_ip(request),
        commit=True,
    )
    safe_name = doc.original_filename.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{doc_uuid}", status_code=status.HTTP_204_NO_CONTENT)
def soft_delete_document(
    doc_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_DELETE)),
    db: Session = Depends(get_db),
) -> None:
    doc = _get_authorized_document(db, doc_uuid, current_user)
    now = datetime.now(timezone.utc)
    doc.deleted_at = now
    pol = db.scalar(select(Policy).where(Policy.document_id == doc.id))
    if pol:
        pol.deleted_at = now
    record_audit(
        db,
        action="DOCUMENT_DELETED",
        resource_type="document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()


@router.post("/{doc_uuid}/restore", status_code=status.HTTP_200_OK)
def restore_document(
    doc_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_RESTORE)),
    db: Session = Depends(get_db),
) -> dict:
    doc = _get_authorized_document(db, doc_uuid, current_user, allow_deleted=True)
    doc.deleted_at = None
    pol = db.scalar(select(Policy).where(Policy.document_id == doc.id))
    if pol:
        pol.deleted_at = None
    record_audit(
        db,
        action="DOCUMENT_RESTORED",
        resource_type="document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"status": "restored", "uuid": doc.uuid}


@router.post("/{doc_uuid}/archive", status_code=status.HTTP_200_OK)
def toggle_archive_document(
    doc_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_ARCHIVE)),
    db: Session = Depends(get_db),
) -> dict:
    doc = _get_authorized_document(db, doc_uuid, current_user)
    doc.is_archived = not doc.is_archived
    record_audit(
        db,
        action="DOCUMENT_ARCHIVED" if doc.is_archived else "DOCUMENT_UNARCHIVED",
        resource_type="document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"uuid": doc.uuid, "is_archived": doc.is_archived}


@router.post("/{doc_uuid}/download-token", response_model=dict)
def create_download_url(
    doc_uuid: str,
    expires_seconds: int = Query(60, ge=10, le=600),
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_DOWNLOAD)),
    db: Session = Depends(get_db),
) -> dict:
    doc = _get_authorized_document(db, doc_uuid, current_user)
    token = create_signed_download_token(
        document_uuid=doc.uuid,
        user_uuid=current_user.uuid,
        expires_seconds=expires_seconds,
    )
    return {
        "url": f"/api/v1/documents/download-signed?token={token}",
        "expires_in": expires_seconds,
    }


@router.get("/{doc_uuid}/extractions", response_model=dict)
def list_extraction_history(
    doc_uuid: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    doc = _get_authorized_document(db, doc_uuid, current_user)
    attempts = db.scalars(
        select(DocumentExtraction)
        .where(DocumentExtraction.document_id == doc.id)
        .order_by(DocumentExtraction.version.desc())
    ).all()
    corrections = db.scalars(
        select(ExtractionFieldHistory)
        .where(ExtractionFieldHistory.document_id == doc.id)
        .order_by(ExtractionFieldHistory.changed_at.desc())
    ).all()
    return {
        "document_uuid": doc.uuid,
        "attempts": [
            {
                "version": a.version,
                "engine_used": a.engine_used,
                "processed_by": a.processed_by,
                "processing_attempt": a.processing_attempt,
                "overall_confidence": a.overall_confidence,
                "is_current": a.is_current,
                "correction_note": a.correction_note,
                "created_at": a.created_at,
            }
            for a in attempts
        ],
        "corrections": [
            {
                "field_name": c.field_name,
                "previous_value": c.previous_value,
                "new_value": c.new_value,
                "change_source": c.change_source,
                "changed_at": c.changed_at,
            }
            for c in corrections
        ],
    }


@router.post("/{doc_uuid}/reprocess", status_code=status.HTTP_202_ACCEPTED)
def reprocess_document(
    doc_uuid: str,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_UPLOAD)),
    db: Session = Depends(get_db),
) -> dict:
    doc = _get_authorized_document(db, doc_uuid, current_user)
    if doc.processing_status in ("QUEUED", "PROCESSING"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is already queued or currently processing.",
        )

    doc.processing_status = "QUEUED"
    job = DocumentProcessingJob(document_id=doc.id, status="QUEUED", attempts=0)
    db.add(job)
    record_audit(
        db,
        action="DOCUMENT_REPROCESS_TRIGGERED",
        resource_type="document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(job)
    _enqueue_ocr(doc.id, job.id, background_tasks)
    return {"status": "QUEUED", "document_uuid": doc.uuid, "job_uuid": job.uuid}
