from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_client_ip, require_permissions
from app.api.v1.policies import _can_access_all, _user_name
from app.core.permissions import Perm
from app.db.session import SessionLocal, get_db
from app.models.auth import User
from app.models.operations import Reminder
from app.models.policy import Policy, Policyholder
from app.repositories.user_repository import get_user_by_uuid
from app.services.audit_service import record_audit

router = APIRouter(prefix="/reminders", tags=["Reminders"])


class ReminderCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = None
    reminder_type: str = Field(
        default="CUSTOM",
        pattern="^(POLICY_EXPIRY|RENEWAL_FOLLOW_UP|PENDING_DOC_COLLECTION|POLICY_VERIFICATION|CUSTOMER_FOLLOW_UP|CUSTOM)$",
    )
    policy_uuid: str | None = None
    policyholder_uuid: str | None = None
    assigned_to_uuid: str | None = None
    due_at: datetime
    priority: str = Field(default="MEDIUM", pattern="^(LOW|MEDIUM|HIGH|URGENT)$")


class ReminderUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    due_at: datetime | None = None
    priority: str | None = Field(default=None, pattern="^(LOW|MEDIUM|HIGH|URGENT)$")
    status: str | None = Field(default=None, pattern="^(PENDING|COMPLETED|OVERDUE|CANCELLED)$")
    assigned_to_uuid: str | None = None


def generate_expiry_reminders_sync(db: Session, days_list: list[int] | None = None) -> int:
    """Idempotently generate 30, 15, and 7-day policy expiry reminders without duplicates."""
    thresholds = days_list or [30, 15, 7]
    today = date.today()
    created = 0

    for days in thresholds:
        target_date = today + timedelta(days=days)
        policies = db.scalars(
            select(Policy)
            .options(joinedload(Policy.policyholder), joinedload(Policy.document))
            .where(
                Policy.deleted_at.is_(None),
                Policy.expiry_date == target_date,
            )
        ).all()
        for pol in policies:
            exists = db.scalar(
                select(Reminder).where(
                    Reminder.policy_id == pol.id,
                    Reminder.reminder_type == "POLICY_EXPIRY",
                    Reminder.days_before_expiry == days,
                    Reminder.deleted_at.is_(None),
                )
            )
            if exists:
                continue

            assigned_id = (
                pol.document.uploaded_by
                if pol.document
                else pol.manually_created_by_user_id
            )
            pol_label = pol.policy_number or pol.quote_number or pol.uuid[:8]
            holder_name = pol.policyholder.full_name if pol.policyholder else "Customer"
            db.add(
                Reminder(
                    title=f"Policy {pol_label} expiring in {days} days ({holder_name})",
                    description=f"Auto-generated expiry reminder ({days} days before {pol.expiry_date.isoformat()}).",
                    reminder_type="POLICY_EXPIRY",
                    policy_id=pol.id,
                    policyholder_id=pol.policyholder_id,
                    assigned_to_user_id=assigned_id,
                    due_at=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9),
                    priority="HIGH" if days <= 7 else "MEDIUM",
                    status="PENDING",
                    days_before_expiry=days,
                )
            )
            created += 1

    if created:
        db.commit()
    return created


def _run_expiry_generation_bg(days_list: list[int]) -> None:
    with SessionLocal() as db:
        generate_expiry_reminders_sync(db, days_list)


def _refresh_overdue(db: Session) -> None:
    now = datetime.now(timezone.utc)
    db.execute(
        update(Reminder)
        .where(Reminder.status == "PENDING", Reminder.due_at < now, Reminder.deleted_at.is_(None))
        .values(status="OVERDUE")
    )
    db.commit()


def _to_out(db: Session, r: Reminder) -> dict:
    pol = db.scalar(select(Policy).where(Policy.id == r.policy_id)) if r.policy_id else None
    ph = db.scalar(select(Policyholder).where(Policyholder.id == r.policyholder_id)) if r.policyholder_id else None
    return {
        "uuid": r.uuid,
        "title": r.title,
        "description": r.description,
        "reminder_type": r.reminder_type,
        "policy_uuid": pol.uuid if pol else None,
        "policy_number": (pol.policy_number or pol.quote_number) if pol else None,
        "policyholder_uuid": ph.uuid if ph else None,
        "policyholder_name": ph.full_name if ph else None,
        "assigned_to_name": _user_name(db, r.assigned_to_user_id),
        "created_by_name": _user_name(db, r.created_by_user_id) or "System",
        "due_at": r.due_at,
        "priority": r.priority,
        "status": r.status,
        "days_before_expiry": r.days_before_expiry,
        "completed_at": r.completed_at,
        "created_at": r.created_at,
    }


@router.get("", response_model=dict)
def list_reminders(
    status_filter: str | None = Query(None, alias="status"),
    reminder_type: str | None = Query(None),
    assigned_to_me: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(require_permissions(Perm.REMINDERS_READ)),
    db: Session = Depends(get_db),
) -> dict:
    _refresh_overdue(db)
    can_all = _can_access_all(current_user)
    stmt = select(Reminder).where(Reminder.deleted_at.is_(None))
    if not can_all or assigned_to_me:
        stmt = stmt.where(
            or_(
                Reminder.assigned_to_user_id == current_user.id,
                Reminder.created_by_user_id == current_user.id,
            )
        )
    if status_filter:
        stmt = stmt.where(Reminder.status == status_filter)
    if reminder_type:
        stmt = stmt.where(Reminder.reminder_type == reminder_type)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Reminder.due_at.asc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    pending_count = db.scalar(
        select(func.count(Reminder.id)).where(Reminder.status == "PENDING", Reminder.deleted_at.is_(None))
    ) or 0
    overdue_count = db.scalar(
        select(func.count(Reminder.id)).where(Reminder.status == "OVERDUE", Reminder.deleted_at.is_(None))
    ) or 0

    return {
        "items": [_to_out(db, r) for r in rows],
        "total": total,
        "pending_count": pending_count,
        "overdue_count": overdue_count,
    }


@router.post("", status_code=status.HTTP_201_CREATED, response_model=dict)
def create_reminder(
    payload: ReminderCreateRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.REMINDERS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    pol = db.scalar(select(Policy).where(Policy.uuid == payload.policy_uuid)) if payload.policy_uuid else None
    ph = (
        db.scalar(select(Policyholder).where(Policyholder.uuid == payload.policyholder_uuid))
        if payload.policyholder_uuid
        else None
    )
    assignee = get_user_by_uuid(db, payload.assigned_to_uuid) if payload.assigned_to_uuid else current_user

    r = Reminder(
        title=payload.title.strip(),
        description=payload.description,
        reminder_type=payload.reminder_type,
        policy_id=pol.id if pol else None,
        policyholder_id=ph.id if ph else (pol.policyholder_id if pol else None),
        assigned_to_user_id=assignee.id if assignee else current_user.id,
        created_by_user_id=current_user.id,
        due_at=payload.due_at,
        priority=payload.priority,
        status="PENDING",
    )
    db.add(r)
    db.flush()
    record_audit(
        db,
        action="REMINDER_CREATED",
        resource_type="reminder",
        resource_id=r.uuid,
        user_id=current_user.id,
        metadata={"type": r.reminder_type},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(r)
    return _to_out(db, r)


@router.patch("/{reminder_uuid}", response_model=dict)
def update_reminder(
    reminder_uuid: str,
    payload: ReminderUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.REMINDERS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    r = db.scalar(select(Reminder).where(Reminder.uuid == reminder_uuid, Reminder.deleted_at.is_(None)))
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")
    if not _can_access_all(current_user) and r.assigned_to_user_id != current_user.id and r.created_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    if payload.title is not None:
        r.title = payload.title.strip()
    if payload.description is not None:
        r.description = payload.description
    if payload.due_at is not None:
        r.due_at = payload.due_at
    if payload.priority is not None:
        r.priority = payload.priority
    if payload.assigned_to_uuid is not None:
        assignee = get_user_by_uuid(db, payload.assigned_to_uuid)
        if assignee:
            r.assigned_to_user_id = assignee.id
    if payload.status is not None:
        r.status = payload.status
        r.completed_at = datetime.now(timezone.utc) if payload.status == "COMPLETED" else None

    record_audit(
        db,
        action="REMINDER_UPDATED",
        resource_type="reminder",
        resource_id=r.uuid,
        user_id=current_user.id,
        metadata={"status": r.status},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(r)
    return _to_out(db, r)


@router.delete("/{reminder_uuid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reminder(
    reminder_uuid: str,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.REMINDERS_MANAGE)),
    db: Session = Depends(get_db),
) -> None:
    r = db.scalar(select(Reminder).where(Reminder.uuid == reminder_uuid, Reminder.deleted_at.is_(None)))
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found")
    if not _can_access_all(current_user) and r.created_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    r.deleted_at = datetime.now(timezone.utc)
    record_audit(
        db,
        action="REMINDER_DELETED",
        resource_type="reminder",
        resource_id=r.uuid,
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()


@router.post("/generate-expiry", response_model=dict)
def trigger_expiry_reminder_generation(
    background_tasks: BackgroundTasks,
    days: str = Query("30,15,7"),
    current_user: User = Depends(require_permissions(Perm.REMINDERS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    days_list = [int(x.strip()) for x in days.split(",") if x.strip().isdigit()]
    created_count = generate_expiry_reminders_sync(db, days_list or [30, 15, 7])
    return {"status": "COMPLETED", "created_count": created_count, "thresholds": days_list}
