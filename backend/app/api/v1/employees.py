from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_admin
from app.core.permissions import RoleName
from app.core.security import hash_password
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.auth import RefreshToken, Role, User, UserRole
from app.models.document import Document
from app.repositories.user_repository import extract_roles_and_permissions, get_user_by_uuid
from app.services.audit_service import record_audit

router = APIRouter(prefix="/employees", tags=["Employees"])


class CreateEmployeeRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role_name: str = Field(default=RoleName.EMPLOYEE.value, pattern="^(ADMIN|EMPLOYEE)$")


class UpdateEmployeeRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    is_active: bool | None = None
    role_name: str | None = Field(default=None, pattern="^(ADMIN|EMPLOYEE)$")


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


@router.get("", response_model=dict)
def list_employees(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(User).where(User.deleted_at.is_(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(
        stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    items = []
    for u in users:
        full_u = get_user_by_uuid(db, u.uuid)
        roles, perms = extract_roles_and_permissions(full_u)
        upload_count = db.scalar(
            select(func.count(Document.id)).where(Document.uploaded_by == u.id, Document.deleted_at.is_(None))
        ) or 0
        items.append(
            {
                "uuid": u.uuid,
                "email": u.email,
                "full_name": u.full_name,
                "is_active": u.is_active,
                "roles": roles,
                "permissions": perms,
                "last_login_at": u.last_login_at,
                "created_at": u.created_at,
                "upload_count": upload_count,
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=status.HTTP_201_CREATED, response_model=dict)
def create_employee(
    payload: CreateEmployeeRequest,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")

    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if not role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))

    record_audit(
        db,
        action="EMPLOYEE_CREATED",
        resource_type="user",
        resource_id=user.uuid,
        user_id=current_user.id,
        metadata={"email": email, "role": payload.role_name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {
        "uuid": user.uuid,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "roles": [payload.role_name],
    }


@router.patch("/{user_uuid}", response_model=dict)
def update_employee(
    user_uuid: str,
    payload: UpdateEmployeeRequest,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = get_user_by_uuid(db, user_uuid)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate yourself")
        user.is_active = payload.is_active
        if not payload.is_active:
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=datetime.now(timezone.utc))
            )

    if payload.role_name is not None:
        role = db.scalar(select(Role).where(Role.name == payload.role_name))
        if not role:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role")
        user.user_roles.clear()
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id))

    record_audit(
        db,
        action="EMPLOYEE_UPDATED",
        resource_type="user",
        resource_id=user.uuid,
        user_id=current_user.id,
        metadata=payload.model_dump(exclude_unset=True),
        ip_address=get_client_ip(request),
    )
    db.commit()
    refreshed = get_user_by_uuid(db, user_uuid)
    roles, perms = extract_roles_and_permissions(refreshed)
    return {
        "uuid": refreshed.uuid,
        "email": refreshed.email,
        "full_name": refreshed.full_name,
        "is_active": refreshed.is_active,
        "roles": roles,
        "permissions": perms,
    }


@router.post("/{user_uuid}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_employee_password(
    user_uuid: str,
    payload: ResetPasswordRequest,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    user = get_user_by_uuid(db, user_uuid)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")

    user.password_hash = hash_password(payload.new_password)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    record_audit(
        db,
        action="EMPLOYEE_PASSWORD_RESET",
        resource_type="user",
        resource_id=user.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()


@router.get("/{user_uuid}/activity", response_model=dict)
def get_employee_activity(
    user_uuid: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    user = get_user_by_uuid(db, user_uuid)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")

    logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.user_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(50)
    ).all()
    return {
        "user_uuid": user.uuid,
        "activities": [
            {
                "id": l.id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "metadata": l.metadata_json,
                "ip_address": l.ip_address,
                "created_at": l.created_at,
            }
            for l in logs
        ],
    }


@router.delete("/{user_uuid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_employee(
    user_uuid: str,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    user = get_user_by_uuid(db, user_uuid)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    if user.id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete your own account")

    now = datetime.now(timezone.utc)
    user.is_active = False
    user.deleted_at = now
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit(
        db,
        action="EMPLOYEE_DELETED",
        resource_type="user",
        resource_id=user.uuid,
        user_id=current_user.id,
        metadata={"email": user.email},
        ip_address=get_client_ip(request),
    )
    db.commit()
