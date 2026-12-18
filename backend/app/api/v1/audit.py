from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permissions
from app.core.permissions import Perm
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.auth import User

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=dict)
def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    action: str | None = Query(None),
    resource_type: str | None = Query(None),
    current_user: User = Depends(require_permissions(Perm.AUDIT_READ)),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    user_ids = {r.user_id for r in rows if r.user_id is not None}
    users_map: dict[int, User] = {}
    if user_ids:
        for u in db.scalars(select(User).where(User.id.in_(user_ids))).all():
            users_map[u.id] = u

    items = []
    for r in rows:
        u = users_map.get(r.user_id) if r.user_id else None
        items.append(
            {
                "id": r.id,
                "user_uuid": u.uuid if u else None,
                "user_name": u.full_name if u else None,
                "user_email": u.email if u else None,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "metadata": r.metadata_json,
                "ip_address": r.ip_address,
                "created_at": r.created_at,
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}
