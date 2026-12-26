from pathlib import Path
import uuid as uuid_lib
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permissions
from app.core.config import get_settings
from app.core.permissions import Perm
from app.db.session import get_db
from app.models.auth import User
from app.models.reference import Insurer
from app.services.audit_service import record_audit

router = APIRouter(prefix="/insurers", tags=["Insurance Company Master"])


class InsurerCreateRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    short_name: str | None = Field(default=None, max_length=80)
    company_code: str = Field(min_length=2, max_length=50)
    aliases: list[str] | None = None
    is_active: bool = True


class InsurerUpdateRequest(BaseModel):
    company_name: str | None = Field(default=None, min_length=2, max_length=200)
    short_name: str | None = Field(default=None, max_length=80)
    company_code: str | None = Field(default=None, min_length=2, max_length=50)
    aliases: list[str] | None = None
    is_active: bool | None = None


def _to_out(ins: Insurer) -> dict:
    return {
        "id": ins.id,
        "company_name": ins.name,
        "short_name": ins.short_name,
        "company_code": ins.code,
        "logo_path": ins.logo_path,
        "aliases": ins.aliases_json or [],
        "status": "ACTIVE" if ins.is_active else "INACTIVE",
        "is_active": ins.is_active,
        "created_at": ins.created_at,
        "updated_at": ins.updated_at,
    }


@router.get("", response_model=dict)
def list_insurers(
    q: str | None = Query(None, max_length=120),
    is_active: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Insurer)
    if is_active is not None:
        stmt = stmt.where(Insurer.is_active.is_(is_active))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Insurer.name.ilike(like),
                Insurer.short_name.ilike(like),
                Insurer.code.ilike(like),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Insurer.name.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": [_to_out(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=status.HTTP_201_CREATED, response_model=dict)
def create_insurer(
    payload: InsurerCreateRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.INSURERS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    code = payload.company_code.strip().upper().replace(" ", "_")
    name = payload.company_name.strip()

    if db.scalar(select(Insurer).where(or_(Insurer.code == code, Insurer.name == name))):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An insurance company with this code or name already exists.",
        )

    ins = Insurer(
        code=code,
        name=name,
        short_name=payload.short_name.strip() if payload.short_name else None,
        aliases_json=payload.aliases or [name],
        is_active=payload.is_active,
    )
    db.add(ins)
    db.flush()
    record_audit(
        db,
        action="INSURER_CREATED",
        resource_type="insurer",
        resource_id=str(ins.id),
        user_id=current_user.id,
        metadata={"code": code, "name": name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(ins)
    return _to_out(ins)


@router.patch("/{insurer_id}", response_model=dict)
def update_insurer(
    insurer_id: int,
    payload: InsurerUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.INSURERS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    ins = db.scalar(select(Insurer).where(Insurer.id == insurer_id))
    if not ins:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance company not found")

    if payload.company_code is not None:
        new_code = payload.company_code.strip().upper().replace(" ", "_")
        dup = db.scalar(select(Insurer).where(Insurer.code == new_code, Insurer.id != insurer_id))
        if dup:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Company code already exists")
        ins.code = new_code

    if payload.company_name is not None:
        new_name = payload.company_name.strip()
        dup = db.scalar(select(Insurer).where(Insurer.name == new_name, Insurer.id != insurer_id))
        if dup:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Company name already exists")
        ins.name = new_name

    if payload.short_name is not None:
        ins.short_name = payload.short_name.strip() or None
    if payload.aliases is not None:
        ins.aliases_json = payload.aliases
    if payload.is_active is not None:
        ins.is_active = payload.is_active

    record_audit(
        db,
        action="INSURER_UPDATED",
        resource_type="insurer",
        resource_id=str(ins.id),
        user_id=current_user.id,
        metadata=payload.model_dump(exclude_unset=True),
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(ins)
    return _to_out(ins)


@router.post("/{insurer_id}/logo", response_model=dict)
async def upload_insurer_logo(
    insurer_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permissions(Perm.INSURERS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    ins = db.scalar(select(Insurer).where(Insurer.id == insurer_id))
    if not ins:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance company not found")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PNG, JPG, or WEBP logos allowed")
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Logo must be under 2 MB")

    logo_dir = get_settings().resolved_storage_path.parent / "logos"
    logo_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{ins.code.lower()}_{uuid_lib.uuid4().hex[:8]}{ext}"
    (logo_dir / fname).write_bytes(raw)
    ins.logo_path = fname
    db.commit()
    return _to_out(ins)


@router.get("/{insurer_id}/logo")
def get_insurer_logo(
    insurer_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    ins = db.scalar(select(Insurer).where(Insurer.id == insurer_id))
    if not ins or not ins.logo_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Logo not found")
    logo_dir = get_settings().resolved_storage_path.parent / "logos"
    target = (logo_dir / ins.logo_path).resolve()
    if not target.is_relative_to(logo_dir.resolve()) or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Logo file not found")
    media = "image/png" if target.suffix == ".png" else "image/jpeg"
    return Response(content=target.read_bytes(), media_type=media)
