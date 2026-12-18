from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_permissions
from app.api.v1.policies import _can_access_all, _to_list_item
from app.core.permissions import Perm
from app.db.session import get_db
from app.models.auth import User
from app.models.document import Document
from app.models.policy import Policy, Policyholder, Vehicle
from app.models.reference import InsuranceCategory, Insurer

router = APIRouter(prefix="/search", tags=["Search"])


@router.get("/policies", response_model=dict)
def search_policies(
    q: str | None = Query(None, max_length=150),
    policy_number: str | None = Query(None, max_length=100),
    quote_number: str | None = Query(None, max_length=100),
    vehicle_reg: str | None = Query(None, max_length=40),
    policyholder_name: str | None = Query(None, max_length=150),
    mobile_number: str | None = Query(None, max_length=25),
    chassis_number: str | None = Query(None, max_length=80),
    engine_number: str | None = Query(None, max_length=80),
    insurer_code: str | None = Query(None, max_length=50),
    category_code: str | None = Query(None, max_length=50),
    record_type: str | None = Query(None, max_length=30),
    expiry_from: date | None = Query(None),
    expiry_to: date | None = Query(None),
    sort_by: str = Query("relevance", pattern="^(relevance|created_at|expiry_date|total_premium)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_permissions(Perm.POLICIES_SEARCH)),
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

    if policy_number:
        stmt = stmt.where(Policy.policy_number.ilike(f"%{policy_number.strip()}%"))
    if quote_number:
        stmt = stmt.where(Policy.quote_number.ilike(f"%{quote_number.strip()}%"))
    if vehicle_reg:
        norm_reg = vehicle_reg.replace(" ", "").replace("-", "").upper()
        stmt = stmt.where(Vehicle.registration_number.ilike(f"%{norm_reg}%"))
    if policyholder_name:
        stmt = stmt.where(Policyholder.full_name.ilike(f"%{policyholder_name.strip()}%"))
    if mobile_number:
        stmt = stmt.where(Policyholder.mobile_number.ilike(f"%{mobile_number.strip()}%"))
    if chassis_number:
        stmt = stmt.where(Vehicle.chassis_number.ilike(f"%{chassis_number.strip()}%"))
    if engine_number:
        stmt = stmt.where(Vehicle.engine_number.ilike(f"%{engine_number.strip()}%"))
    if insurer_code:
        stmt = stmt.where(Insurer.code == insurer_code)
    if category_code:
        stmt = stmt.where(InsuranceCategory.code == category_code)
    if record_type:
        stmt = stmt.where(Policy.record_type == record_type)
    if expiry_from:
        stmt = stmt.where(Policy.expiry_date >= expiry_from)
    if expiry_to:
        stmt = stmt.where(Policy.expiry_date <= expiry_to)

    relevance_expr = None
    if q and q.strip():
        term = q.strip()
        norm_term = term.replace(" ", "").replace("-", "").upper()
        like_term = f"%{term}%"
        like_norm = f"%{norm_term}%"
        stmt = stmt.where(
            or_(
                Policy.policy_number.ilike(like_term),
                Policy.quote_number.ilike(like_term),
                Vehicle.registration_number.ilike(like_norm),
                Vehicle.chassis_number.ilike(like_term),
                Vehicle.engine_number.ilike(like_term),
                Policyholder.full_name.ilike(like_term),
                Policyholder.mobile_number.ilike(like_term),
                Insurer.name.ilike(like_term),
                InsuranceCategory.name.ilike(like_term),
            )
        )
        relevance_expr = case(
            (
                or_(
                    func.upper(Policy.policy_number) == term.upper(),
                    func.upper(Policy.quote_number) == term.upper(),
                    func.upper(Vehicle.registration_number) == norm_term,
                    func.upper(Vehicle.chassis_number) == term.upper(),
                    func.upper(Vehicle.engine_number) == term.upper(),
                ),
                100,
            ),
            (
                or_(
                    Policy.policy_number.ilike(f"{term}%"),
                    Policy.quote_number.ilike(f"{term}%"),
                    Vehicle.registration_number.ilike(f"{norm_term}%"),
                ),
                50,
            ),
            else_=10,
        )

    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(Policy.id).subquery())) or 0

    if sort_by == "expiry_date":
        order_col = Policy.expiry_date.asc() if sort_dir == "asc" else Policy.expiry_date.desc()
        stmt = stmt.order_by(order_col, Policy.created_at.desc())
    elif sort_by == "total_premium":
        order_col = Policy.total_premium.asc() if sort_dir == "asc" else Policy.total_premium.desc()
        stmt = stmt.order_by(order_col, Policy.created_at.desc())
    elif sort_by == "created_at":
        order_col = Policy.created_at.asc() if sort_dir == "asc" else Policy.created_at.desc()
        stmt = stmt.order_by(order_col)
    else:
        if relevance_expr is not None:
            stmt = stmt.order_by(relevance_expr.desc(), Policy.created_at.desc())
        else:
            stmt = stmt.order_by(Policy.created_at.desc())

    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {
        "items": [_to_list_item(db, p) for p in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
