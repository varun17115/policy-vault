from typing import Any
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.permissions import Perm
from app.db.session import get_db
from app.models.auth import User
from app.models.reference import SystemSetting
from app.services.audit_service import record_audit

router = APIRouter(prefix="/settings", tags=["Settings"])


class UpdateSettingRequest(BaseModel):
    setting_key: str
    setting_value: dict[str, Any]


@router.get("", response_model=dict)
def get_settings_list(
    current_user: User = Depends(require_permissions(Perm.SETTINGS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.scalars(select(SystemSetting).order_by(SystemSetting.setting_key)).all()
    return {
        "items": [
            {
                "key": r.setting_key,
                "value": r.setting_value_json,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]
    }


@router.put("", response_model=dict)
def upsert_setting(
    payload: UpdateSettingRequest,
    request: Request,
    current_user: User = Depends(require_permissions(Perm.SETTINGS_MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    row = db.scalar(select(SystemSetting).where(SystemSetting.setting_key == payload.setting_key))
    if not row:
        row = SystemSetting(
            setting_key=payload.setting_key,
            setting_value_json=payload.setting_value,
            updated_by=current_user.id,
        )
        db.add(row)
    else:
        row.setting_value_json = payload.setting_value
        row.updated_by = current_user.id

    record_audit(
        db,
        action="SYSTEM_SETTING_UPDATED",
        resource_type="system_setting",
        resource_id=payload.setting_key,
        user_id=current_user.id,
        metadata={"value": payload.setting_value},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"key": row.setting_key, "value": row.setting_value_json}
