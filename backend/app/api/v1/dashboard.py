from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permissions
from app.core.permissions import Perm, RoleName
from app.db.session import get_db
from app.models.auth import User
from app.models.document import Document
from app.models.policy import Policy
from app.models.reference import InsuranceCategory, Insurer
from app.repositories.user_repository import extract_roles_and_permissions

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _resolve_date_range(
    preset: str, start_date: date | None, end_date: date | None
) -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if preset == "today":
        return today_start, now
    if preset == "7d":
        return today_start - timedelta(days=6), now
    if preset == "this_month":
        return today_start.replace(day=1), now
    if preset == "this_year":
        return today_start.replace(month=1, day=1), now
    if preset == "custom" and start_date and end_date:
        s = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
        e = datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc)
        return s, e
    # Default 30d
    return today_start - timedelta(days=29), now


@router.get("/stats", response_model=dict)
def get_dashboard_stats(
    range_preset: str = Query("30d", pattern="^(today|7d|this_month|30d|this_year|custom)$"),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    current_user: User = Depends(require_permissions(Perm.DASHBOARD_VIEW)),
    db: Session = Depends(get_db),
) -> dict:
    roles, perms = extract_roles_and_permissions(current_user)
    can_all = RoleName.ADMIN.value in roles or Perm.DASHBOARD_VIEW_ALL.value in perms

    range_start, range_end = _resolve_date_range(range_preset, start_date, end_date)
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())
    month_start = today_start.replace(day=1)
    year_start = today_start.replace(month=1, day=1)

    def doc_base():
        q = select(Document).where(Document.deleted_at.is_(None))
        if not can_all:
            q = q.where(Document.uploaded_by == current_user.id)
        return q

    def pol_base():
        q = (
            select(Policy)
            .outerjoin(Document, Policy.document_id == Document.id)
            .where(
                Policy.deleted_at.is_(None),
                or_(Policy.document_id.is_(None), Document.deleted_at.is_(None)),
            )
        )
        if not can_all:
            q = q.where(
                or_(
                    Document.uploaded_by == current_user.id,
                    Policy.manually_created_by_user_id == current_user.id,
                )
            )
        return q

    total_documents = db.scalar(select(func.count()).select_from(doc_base().subquery())) or 0
    total_verified_policies = (
        db.scalar(
            select(func.count()).select_from(
                pol_base()
                .where(Policy.record_type == "ISSUED_POLICY", Policy.is_verified.is_(True))
                .subquery()
            )
        )
        or 0
    )
    total_quotations = (
        db.scalar(
            select(func.count()).select_from(
                pol_base().where(Policy.record_type == "QUOTATION").subquery()
            )
        )
        or 0
    )
    uploaded_today = (
        db.scalar(
            select(func.count()).select_from(doc_base().where(Document.created_at >= today_start).subquery())
        )
        or 0
    )
    uploaded_this_week = (
        db.scalar(
            select(func.count()).select_from(doc_base().where(Document.created_at >= week_start).subquery())
        )
        or 0
    )
    uploaded_this_month = (
        db.scalar(
            select(func.count()).select_from(doc_base().where(Document.created_at >= month_start).subquery())
        )
        or 0
    )
    uploaded_this_year = (
        db.scalar(
            select(func.count()).select_from(doc_base().where(Document.created_at >= year_start).subquery())
        )
        or 0
    )
    awaiting_review = (
        db.scalar(
            select(func.count()).select_from(
                doc_base().where(Document.processing_status == "NEEDS_REVIEW").subquery()
            )
        )
        or 0
    )
    failed_ocr = (
        db.scalar(
            select(func.count()).select_from(
                doc_base().where(Document.processing_status == "FAILED").subquery()
            )
        )
        or 0
    )
    total_employees = (
        db.scalar(select(func.count(User.id)).where(User.deleted_at.is_(None), User.is_active.is_(True)))
        if can_all
        else None
    )

    # 1. Daily uploads (last 30 days or selected range)
    daily_stmt = (
        select(func.date(Document.created_at).label("day"), func.count(Document.id).label("count"))
        .where(
            Document.deleted_at.is_(None),
            Document.created_at >= range_start,
            Document.created_at <= range_end,
        )
    )
    if not can_all:
        daily_stmt = daily_stmt.where(Document.uploaded_by == current_user.id)
    daily_rows = db.execute(daily_stmt.group_by(func.date(Document.created_at)).order_by("day")).all()
    daily_uploads_30d = [{"date": str(r.day), "count": int(r.count)} for r in daily_rows]

    # 2. Monthly uploads (current year / last 12 months)
    monthly_stmt = (
        select(
            func.date_format(Document.created_at, "%Y-%m").label("month"),
            func.count(Document.id).label("count"),
        )
        .where(Document.deleted_at.is_(None))
    )
    if not can_all:
        monthly_stmt = monthly_stmt.where(Document.uploaded_by == current_user.id)
    monthly_rows = db.execute(
        monthly_stmt.group_by(func.date_format(Document.created_at, "%Y-%m")).order_by("month")
    ).all()
    monthly_uploads = [{"month": r.month, "count": int(r.count)} for r in monthly_rows]

    # 3. Insurer-wise distribution
    ins_stmt = (
        select(
            func.coalesce(Insurer.name, "Unclassified").label("name"),
            func.count(Policy.id).label("count"),
        )
        .select_from(Policy)
        .join(Document, Policy.document_id == Document.id)
        .outerjoin(Insurer, Policy.insurer_id == Insurer.id)
        .where(Policy.deleted_at.is_(None), Document.deleted_at.is_(None))
    )
    if not can_all:
        ins_stmt = ins_stmt.where(Document.uploaded_by == current_user.id)
    insurer_rows = db.execute(ins_stmt.group_by(Insurer.name)).all()
    insurer_distribution = [{"name": r.name, "count": int(r.count)} for r in insurer_rows]

    # 4. Category-wise distribution
    cat_stmt = (
        select(
            func.coalesce(InsuranceCategory.name, "Uncategorized").label("name"),
            func.count(Policy.id).label("count"),
        )
        .select_from(Policy)
        .join(Document, Policy.document_id == Document.id)
        .outerjoin(InsuranceCategory, Policy.category_id == InsuranceCategory.id)
        .where(Policy.deleted_at.is_(None), Document.deleted_at.is_(None))
    )
    if not can_all:
        cat_stmt = cat_stmt.where(Document.uploaded_by == current_user.id)
    cat_rows = db.execute(cat_stmt.group_by(InsuranceCategory.name)).all()
    category_distribution = [{"name": r.name, "count": int(r.count)} for r in cat_rows]

    # 5. Document processing status distribution
    status_stmt = (
        select(Document.processing_status.label("status"), func.count(Document.id).label("count"))
        .where(Document.deleted_at.is_(None))
    )
    if not can_all:
        status_stmt = status_stmt.where(Document.uploaded_by == current_user.id)
    status_rows = db.execute(status_stmt.group_by(Document.processing_status)).all()
    status_distribution = [{"status": r.status, "count": int(r.count)} for r in status_rows]

    # 6. Upcoming policy expiries (next 30, 60, 90 days)
    today = date.today()
    upcoming_expiries = []
    for label, days in [("0-30 days", 30), ("31-60 days", 60), ("61-90 days", 90)]:
        lo = today if days == 30 else today + timedelta(days=days - 29)
        hi = today + timedelta(days=days)
        cnt = (
            db.scalar(
                select(func.count()).select_from(
                    pol_base().where(Policy.expiry_date >= lo, Policy.expiry_date <= hi).subquery()
                )
            )
            or 0
        )
        upcoming_expiries.append({"window": label, "count": int(cnt)})

    return {
        "cards": {
            "total_documents": total_documents,
            "total_verified_policies": total_verified_policies,
            "total_quotations": total_quotations,
            "uploaded_today": uploaded_today,
            "uploaded_this_week": uploaded_this_week,
            "uploaded_this_month": uploaded_this_month,
            "uploaded_this_year": uploaded_this_year,
            "awaiting_review": awaiting_review,
            "failed_ocr": failed_ocr,
            "total_employees": total_employees,
        },
        "charts": {
            "daily_uploads_30d": daily_uploads_30d,
            "monthly_uploads": monthly_uploads,
            "insurer_distribution": insurer_distribution,
            "category_distribution": category_distribution,
            "status_distribution": status_distribution,
            "upcoming_expiries": upcoming_expiries,
        },
    }
