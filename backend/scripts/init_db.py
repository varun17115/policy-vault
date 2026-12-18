import sys
from pathlib import Path

# Allow running directly from backend/ or repo root
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import DEFAULT_ROLE_PERMISSIONS, Perm, RoleName
from app.core.security import hash_password
from app.db.session import SessionLocal, ensure_database_exists
from app.models import (
    InsuranceCategory,
    Insurer,
    Permission,
    Role,
    RolePermission,
    SystemSetting,
    User,
    UserRole,
)

DEFAULT_CATEGORIES = [
    ("MOTOR", "Motor Insurance", "General motor vehicle insurance"),
    ("CAR", "Car Insurance", "Private car package and third-party insurance"),
    ("TWO_WHEELER", "Two-Wheeler Insurance", "Motorcycle and scooter insurance"),
    ("COMMERCIAL_VEHICLE", "Commercial Vehicle Insurance", "Goods and passenger commercial vehicles"),
    ("HEALTH", "Health Insurance", "Individual and family floater health policies"),
    ("LIFE", "Life Insurance", "Term life, endowment, and ULIP policies"),
    ("TRAVEL", "Travel Insurance", "Domestic and international travel insurance"),
    ("PROPERTY", "Property Insurance", "Home, fire, and commercial property insurance"),
    ("OTHER", "Other Insurance", "Miscellaneous insurance categories"),
]

DEFAULT_INSURERS = [
    ("ROYAL_SUNDARAM", "Royal Sundaram General Insurance", ["Royal Sundaram", "Royal Sundaram General Insurance Co. Limited"]),
    ("LIBERTY_GENERAL", "Liberty General Insurance", ["Liberty General Insurance", "Liberty General Insurance Limited", "Liberty Videocon"]),
    ("GO_DIGIT", "Go Digit General Insurance", ["Go Digit", "Go Digit General Insurance Limited", "Go Digit General Insurance Ltd"]),
    ("ICICI_LOMBARD", "ICICI Lombard General Insurance", ["ICICI Lombard", "ICICI Lombard GIC"]),
    ("HDFC_ERGO", "HDFC ERGO General Insurance", ["HDFC ERGO", "HDFC ERGO General Insurance", "HDFC ERGO General Insurance Company Limited"]),
    ("BAJAJ_ALLIANZ", "Bajaj Allianz General Insurance", ["Bajaj Allianz"]),
    ("TATA_AIG", "Tata AIG General Insurance", ["Tata AIG", "TATA AIG"]),
    ("NEW_INDIA", "The New India Assurance", ["New India Assurance", "NIACL"]),
    ("SBI_GENERAL", "SBI General Insurance", ["SBI General"]),
    ("RELIANCE_GENERAL", "Reliance General Insurance", ["Reliance General"]),
    ("STAR_HEALTH", "Star Health and Allied Insurance", ["Star Health"]),
    ("LIC", "Life Insurance Corporation of India", ["LIC of India", "LIC"]),
]


def seed_reference_data(db: Session) -> None:
    # 1. Permissions
    perm_map: dict[str, Permission] = {}
    for p in Perm:
        obj = db.scalar(select(Permission).where(Permission.code == p.value))
        if not obj:
            obj = Permission(code=p.value, description=p.value.replace(":", " ").title())
            db.add(obj)
            db.flush()
        perm_map[p.value] = obj

    # 2. Roles & RolePermissions
    role_map: dict[str, Role] = {}
    for role_name, perm_codes in DEFAULT_ROLE_PERMISSIONS.items():
        role = db.scalar(select(Role).where(Role.name == role_name))
        if not role:
            role = Role(name=role_name, description=f"{role_name} role")
            db.add(role)
            db.flush()
        role_map[role_name] = role

        for code in perm_codes:
            perm = perm_map[code]
            exists = db.scalar(
                select(RolePermission).where(
                    RolePermission.role_id == role.id,
                    RolePermission.permission_id == perm.id,
                )
            )
            if not exists:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    # 3. Insurance Categories
    for code, name, desc in DEFAULT_CATEGORIES:
        if not db.scalar(select(InsuranceCategory).where(InsuranceCategory.code == code)):
            db.add(InsuranceCategory(code=code, name=name, description=desc))

    # 4. Insurers
    for code, name, aliases in DEFAULT_INSURERS:
        if not db.scalar(select(Insurer).where(Insurer.code == code)):
            db.add(Insurer(code=code, name=name, aliases_json=aliases, is_active=True))

    # 5. Default System Settings
    defaults = {
        "max_upload_size_mb": {"value": 25},
        "ocr_confidence_threshold": {"value": 0.70},
        "document_retention_days": {"value": 2555},
    }
    for key, val in defaults.items():
        if not db.scalar(select(SystemSetting).where(SystemSetting.setting_key == key)):
            db.add(SystemSetting(setting_key=key, setting_value_json=val))

    # 6. Default Admin User (if no admin exists)
    admin_email = "admin@policyportal.com"
    admin = db.scalar(select(User).where(User.email == admin_email))
    if not admin:
        admin = User(
            email=admin_email,
            full_name="System Administrator",
            password_hash=hash_password("Admin@123456"),
            is_active=True,
        )
        db.add(admin)
        db.flush()
        db.add(UserRole(user_id=admin.id, role_id=role_map[RoleName.ADMIN.value].id))

    db.commit()


def main() -> None:
    ensure_database_exists()
    with SessionLocal() as db:
        seed_reference_data(db)
    print("Database initialized and seeded successfully.")


if __name__ == "__main__":
    main()
