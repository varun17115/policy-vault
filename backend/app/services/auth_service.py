import uuid as uuid_lib
from datetime import datetime, timedelta, timezone

import pyotp
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import check_login_rate_limit, reset_login_rate_limit
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)
from app.models.auth import RefreshToken, User
from app.repositories.user_repository import (
    extract_roles_and_permissions,
    get_user_by_email,
    get_user_by_id,
)
from app.schemas.auth import TokenResponse, UserSummary
from app.services.audit_service import record_audit


def build_user_summary(user: User) -> UserSummary:
    roles, perms = extract_roles_and_permissions(user)
    return UserSummary(
        uuid=user.uuid,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        mfa_enabled=user.mfa_enabled,
        roles=roles,
        permissions=perms,
        last_login_at=user.last_login_at,
    )


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    mfa_code: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[TokenResponse, str]:
    settings = get_settings()
    normalized_email = email.lower().strip()
    rl_key = f"{normalized_email}:{ip_address or 'unknown'}"
    check_login_rate_limit(rl_key)

    user = get_user_by_email(db, normalized_email)
    if not user or not verify_password(password, user.password_hash):
        record_audit(
            db,
            action="LOGIN_FAILED",
            resource_type="auth",
            user_id=user.id if user else None,
            metadata={"email": normalized_email, "reason": "invalid_credentials"},
            ip_address=ip_address,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        record_audit(
            db,
            action="LOGIN_FAILED",
            resource_type="auth",
            user_id=user.id,
            metadata={"email": normalized_email, "reason": "account_inactive"},
            ip_address=ip_address,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    if user.mfa_enabled and user.mfa_secret_encrypted:
        if not mfa_code or not pyotp.TOTP(user.mfa_secret_encrypted).verify(mfa_code.strip(), valid_window=1):
            record_audit(
                db,
                action="LOGIN_FAILED",
                resource_type="auth",
                user_id=user.id,
                metadata={"email": normalized_email, "reason": "invalid_mfa"},
                ip_address=ip_address,
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid MFA code is required",
            )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    user.last_login_at = datetime.now(timezone.utc)
    roles, perms = extract_roles_and_permissions(user)

    access_token = create_access_token(
        subject=user.uuid,
        user_id=user.id,
        roles=roles,
        permissions=perms,
    )

    raw_refresh = generate_refresh_token()
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=str(uuid_lib.uuid4()),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(refresh_row)
    record_audit(
        db,
        action="LOGIN_SUCCESS",
        resource_type="auth",
        user_id=user.id,
        metadata={"email": normalized_email},
        ip_address=ip_address,
    )
    db.commit()
    reset_login_rate_limit(rl_key)

    token_resp = TokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_summary(user),
    )
    return token_resp, raw_refresh


def rotate_refresh_token(
    db: Session,
    *,
    raw_refresh_token: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[TokenResponse, str]:
    settings = get_settings()
    token_hash = hash_token(raw_refresh_token)
    existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if not existing:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    now = datetime.now(timezone.utc)
    if existing.revoked_at is not None:
        # Reuse detected: revoke entire family
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == existing.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        record_audit(
            db,
            action="REFRESH_TOKEN_REUSE_DETECTED",
            resource_type="auth",
            user_id=existing.user_id,
            metadata={"family_id": existing.family_id},
            ip_address=ip_address,
            commit=True,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has been revoked")

    expires_at = existing.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        existing.revoked_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = get_user_by_id(db, existing.user_id)
    if not user or not user.is_active:
        existing.revoked_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account unavailable")

    new_raw_refresh = generate_refresh_token()
    new_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_raw_refresh),
        family_id=existing.family_id,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(new_row)
    db.flush()

    existing.revoked_at = now
    existing.replaced_by_id = new_row.id

    roles, perms = extract_roles_and_permissions(user)
    access_token = create_access_token(
        subject=user.uuid,
        user_id=user.id,
        roles=roles,
        permissions=perms,
    )
    db.commit()

    return (
        TokenResponse(
            access_token=access_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=build_user_summary(user),
        ),
        new_raw_refresh,
    )


def revoke_refresh_token(
    db: Session,
    *,
    raw_refresh_token: str | None,
    user_id: int | None = None,
    ip_address: str | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    if raw_refresh_token:
        token_hash = hash_token(raw_refresh_token)
        existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        if existing and existing.revoked_at is None:
            existing.revoked_at = now
            user_id = user_id or existing.user_id
    if user_id:
        record_audit(
            db,
            action="LOGOUT",
            resource_type="auth",
            user_id=user_id,
            ip_address=ip_address,
        )
    db.commit()


def change_own_password(
    db: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
    ip_address: str | None = None,
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    user.password_hash = hash_password(new_password)
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit(
        db,
        action="PASSWORD_CHANGED",
        resource_type="user",
        resource_id=user.uuid,
        user_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
