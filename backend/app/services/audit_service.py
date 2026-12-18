from typing import Any
from sqlalchemy.orm import Session

from app.models.audit import AuditLog


def record_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    user_id: int | None = None,
    metadata: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = False,
) -> AuditLog:
    """Append an immutable audit log entry. Never pass passwords or tokens in metadata."""
    safe_meta = None
    if metadata:
        blocked = {"password", "password_hash", "token", "refresh_token", "access_token", "secret"}
        safe_meta = {k: v for k, v in metadata.items() if k.lower() not in blocked}

    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        metadata_json=safe_meta,
        ip_address=ip_address,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry
