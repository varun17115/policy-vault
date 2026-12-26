import base64
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import uuid as uuid_lib

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.api.v1.policies import _can_access_all, _user_name
from app.core.config import get_settings
from app.core.permissions import Perm
from app.db.session import get_db
from app.models.auth import User
from app.models.operations import CustomerIdentityDocument
from app.services.audit_service import record_audit

router = APIRouter(prefix="/vault", tags=["PAN & Aadhaar Vault"])

ALLOWED_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def _get_fernet() -> Fernet:
    key_bytes = hashlib.sha256(get_settings().SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def _vault_root() -> Path:
    root = (get_settings().resolved_storage_path.parent / "vault").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _mask_identifier(doc_type: str, raw_id: str | None) -> str | None:
    if not raw_id:
        return None
    cleaned = re.sub(r"[\s\-]", "", raw_id.strip().upper())
    if not cleaned:
        return None
    if doc_type == "AADHAAR_CARD":
        last4 = cleaned[-4:] if len(cleaned) >= 4 else cleaned
        return f"XXXX-XXXX-{last4}"
    if doc_type == "PAN_CARD" and len(cleaned) >= 10:
        return f"{cleaned[:3]}XX{cleaned[5:9]}{cleaned[-1]}"
    if len(cleaned) > 4:
        return ("X" * (len(cleaned) - 4)) + cleaned[-4:]
    return "XXXX"


def _save_encrypted(data: bytes, doc_uuid: str) -> str:
    now = datetime.now(timezone.utc)
    rel = Path(f"{now.year:04d}") / f"{now.month:02d}" / f"{doc_uuid}.enc"
    root = _vault_root()
    target = (root / rel).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid vault path")
    target.parent.mkdir(parents=True, exist_ok=True)
    encrypted = _get_fernet().encrypt(data)
    target.write_bytes(encrypted)
    return rel.as_posix()


def _read_decrypted(storage_key: str) -> bytes:
    root = _vault_root()
    target = (root / storage_key).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vault file not found")
    return _get_fernet().decrypt(target.read_bytes())


def _to_out(db: Session, d: CustomerIdentityDocument) -> dict:
    return {
        "uuid": d.uuid,
        "holder_name": d.holder_name,
        "holder_mobile": d.holder_mobile,
        "notes": d.notes,
        "document_type": d.document_type,
        "masked_identifier": d.masked_identifier,
        "original_filename": d.original_filename,
        "mime_type": d.mime_type,
        "file_size_bytes": d.file_size_bytes,
        "is_encrypted": d.is_encrypted,
        "version_number": d.version_number,
        "uploaded_by_name": _user_name(db, d.uploaded_by),
        "created_at": d.created_at,
    }


@router.get("/documents", response_model=dict)
def list_vault_documents(
    q: str | None = Query(None, max_length=120),
    document_type: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_permissions(Perm.VAULT_READ)),
    db: Session = Depends(get_db),
) -> dict:
    can_all = _can_access_all(current_user)
    stmt = select(CustomerIdentityDocument).where(CustomerIdentityDocument.deleted_at.is_(None))
    if not can_all:
        stmt = stmt.where(CustomerIdentityDocument.uploaded_by == current_user.id)
    if document_type:
        stmt = stmt.where(CustomerIdentityDocument.document_type == document_type)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CustomerIdentityDocument.holder_name.ilike(like),
                CustomerIdentityDocument.holder_mobile.ilike(like),
                CustomerIdentityDocument.masked_identifier.ilike(like),
                CustomerIdentityDocument.original_filename.ilike(like),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    docs = db.scalars(
        stmt.order_by(CustomerIdentityDocument.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {"items": [_to_out(db, d) for d in docs], "total": total, "page": page, "page_size": page_size}


@router.post("/documents", status_code=status.HTTP_201_CREATED, response_model=dict)
async def upload_vault_document(
    request: Request,
    holder_name: str = Form(..., min_length=2, max_length=200),
    document_type: str = Form(..., pattern="^(PAN_CARD|AADHAAR_CARD|OTHER_ID)$"),
    holder_mobile: str | None = Form(None),
    identifier: str | None = Form(None),
    notes: str | None = Form(None),
    replaces_document_uuid: str | None = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_permissions(Perm.VAULT_UPLOAD)),
    db: Session = Depends(get_db),
) -> dict:
    fname = file.filename or "id_doc.pdf"
    ext = Path(fname).suffix.lower()
    if ext not in ALLOWED_MIME:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF, PNG, JPG files allowed")

    raw = await file.read()
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be non-empty and <= 15 MB")

    replaces_id = None
    next_ver = 1
    if replaces_document_uuid:
        prev = db.scalar(
            select(CustomerIdentityDocument).where(
                CustomerIdentityDocument.uuid == replaces_document_uuid,
                CustomerIdentityDocument.deleted_at.is_(None),
            )
        )
        if prev:
            replaces_id = prev.id
            next_ver = prev.version_number + 1

    doc_uuid = str(uuid_lib.uuid4())
    storage_key = _save_encrypted(raw, doc_uuid)
    masked = _mask_identifier(document_type, identifier)

    doc = CustomerIdentityDocument(
        uuid=doc_uuid,
        policyholder_id=None,
        holder_name=holder_name.strip(),
        holder_mobile=holder_mobile.strip() if holder_mobile else None,
        notes=notes.strip() if notes else None,
        document_type=document_type,
        masked_identifier=masked,
        original_filename=fname[:255],
        storage_key=storage_key,
        sha256_hash=hashlib.sha256(raw).hexdigest(),
        mime_type=ALLOWED_MIME[ext],
        file_size_bytes=len(raw),
        is_encrypted=True,
        version_number=next_ver,
        replaces_document_id=replaces_id,
        uploaded_by=current_user.id,
    )
    db.add(doc)
    db.flush()

    record_audit(
        db,
        action="VAULT_DOCUMENT_UPLOADED",
        resource_type="customer_identity_document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        metadata={"document_type": document_type, "masked_identifier": masked, "version": next_ver},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(doc)
    return _to_out(db, doc)


@router.get("/documents/{doc_uuid}/download")
def download_vault_document(
    doc_uuid: str,
    request: Request,
    inline: bool = Query(False),
    current_user: User = Depends(require_permissions(Perm.VAULT_DOWNLOAD)),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.scalar(
        select(CustomerIdentityDocument).where(
            CustomerIdentityDocument.uuid == doc_uuid,
            CustomerIdentityDocument.deleted_at.is_(None),
        )
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vault document not found")
    if not _can_access_all(current_user) and doc.uploaded_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    raw_bytes = _read_decrypted(doc.storage_key)
    record_audit(
        db,
        action="VAULT_DOCUMENT_ACCESSED",
        resource_type="customer_identity_document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        metadata={"document_type": doc.document_type, "inline": inline},
        ip_address=get_client_ip(request),
        commit=True,
    )
    disp = "inline" if inline else "attachment"
    safe_name = doc.original_filename.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=raw_bytes,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/documents/{doc_uuid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vault_document(
    doc_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.DOCUMENTS_DELETE)),
    db: Session = Depends(get_db),
) -> None:
    doc = db.scalar(
        select(CustomerIdentityDocument).where(
            CustomerIdentityDocument.uuid == doc_uuid,
            CustomerIdentityDocument.deleted_at.is_(None),
        )
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vault document not found")
    doc.deleted_at = datetime.now(timezone.utc)
    record_audit(
        db,
        action="VAULT_DOCUMENT_DELETED",
        resource_type="customer_identity_document",
        resource_id=doc.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
