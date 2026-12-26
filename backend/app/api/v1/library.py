import calendar
from fastapi import APIRouter, Depends, Query
from sqlalchemy import extract, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_permissions
from app.api.v1.policies import _can_access_all, _to_list_item
from app.core.permissions import Perm
from app.db.session import get_db
from app.models.auth import User
from app.models.document import Document
from app.models.policy import Policy, Policyholder, Vehicle
from app.models.reference import InsuranceCategory, Insurer

router = APIRouter(prefix="/library", tags=["Document Hierarchy"])


@router.get("/hierarchy", response_model=dict)
def get_document_hierarchy(
    current_user: User = Depends(require_permissions(Perm.POLICIES_READ)),
    db: Session = Depends(get_db),
) -> dict:
    """Logical Year/Month hierarchy grouped by policy start_date (with Unclassified bucket)."""
    can_all = _can_access_all(current_user)
    base_filter = [
        Policy.deleted_at.is_(None),
        or_(Policy.document_id.is_(None), Document.deleted_at.is_(None)),
    ]
    if not can_all:
        base_filter.append(
            or_(
                Document.uploaded_by == current_user.id,
                Policy.manually_created_by_user_id == current_user.id,
            )
        )

    rows = db.execute(
        select(
            extract("year", Policy.start_date).label("yr"),
            extract("month", Policy.start_date).label("mo"),
            func.count(Policy.id).label("cnt"),
        )
        .select_from(Policy)
        .outerjoin(Document, Policy.document_id == Document.id)
        .where(*base_filter, Policy.start_date.is_not(None))
        .group_by("yr", "mo")
        .order_by(extract("year", Policy.start_date).desc(), extract("month", Policy.start_date).asc())
    ).all()

    years_map: dict[int, dict] = {}
    for r in rows:
        yr = int(r.yr)
        mo = int(r.mo)
        cnt = int(r.cnt)
        if yr not in years_map:
            years_map[yr] = {"year": yr, "total": 0, "months": []}
        years_map[yr]["total"] += cnt
        years_map[yr]["months"].append(
            {"month": mo, "month_name": calendar.month_name[mo], "count": cnt}
        )

    unclassified_count = (
        db.scalar(
            select(func.count(Policy.id))
            .select_from(Policy)
            .outerjoin(Document, Policy.document_id == Document.id)
            .where(*base_filter, Policy.start_date.is_(None))
        )
        or 0
    )

    return {
        "years": list(years_map.values()),
        "unclassified_count": int(unclassified_count),
    }


@router.get("/documents", response_model=dict)
def list_hierarchy_documents(
    year: int | None = Query(None, ge=1900, le=2100),
    month: int | None = Query(None, ge=1, le=12),
    unclassified: bool = Query(False),
    q: str | None = Query(None, max_length=120),
    insurer_code: str | None = Query(None),
    category_code: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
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
    if unclassified:
        stmt = stmt.where(Policy.start_date.is_(None))
    else:
        if year is not None:
            stmt = stmt.where(extract("year", Policy.start_date) == year)
        if month is not None:
            stmt = stmt.where(extract("month", Policy.start_date) == month)

    if insurer_code:
        stmt = stmt.where(Insurer.code == insurer_code)
    if category_code:
        stmt = stmt.where(InsuranceCategory.code == category_code)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Policy.policy_number.ilike(like),
                Policy.quote_number.ilike(like),
                Policyholder.full_name.ilike(like),
                Vehicle.registration_number.ilike(like),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(Policy.id).subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Policy.start_date.desc(), Policy.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()

    return {
        "items": [_to_list_item(db, p) for p in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
