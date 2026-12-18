from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.auth import Role, RolePermission, User, UserRole


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(
        select(User)
        .options(
            joinedload(User.user_roles)
            .joinedload(UserRole.role)
            .joinedload(Role.role_permissions)
            .joinedload(RolePermission.permission)
        )
        .where(User.email == email.lower().strip(), User.deleted_at.is_(None))
    )


def get_user_by_id(db: Session, user_id: int) -> User | None:
    return db.scalar(
        select(User)
        .options(
            joinedload(User.user_roles)
            .joinedload(UserRole.role)
            .joinedload(Role.role_permissions)
            .joinedload(RolePermission.permission)
        )
        .where(User.id == user_id, User.deleted_at.is_(None))
    )


def get_user_by_uuid(db: Session, user_uuid: str) -> User | None:
    return db.scalar(
        select(User)
        .options(
            joinedload(User.user_roles)
            .joinedload(UserRole.role)
            .joinedload(Role.role_permissions)
            .joinedload(RolePermission.permission)
        )
        .where(User.uuid == user_uuid, User.deleted_at.is_(None))
    )


def extract_roles_and_permissions(user: User) -> tuple[list[str], list[str]]:
    roles: list[str] = []
    perms: set[str] = set()
    for ur in user.user_roles:
        if ur.role:
            roles.append(ur.role.name)
            for rp in ur.role.role_permissions:
                if rp.permission:
                    perms.add(rp.permission.code)
    return sorted(set(roles)), sorted(perms)
