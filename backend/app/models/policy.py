import uuid as uuid_lib
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin
from app.models.auth import MYSQL_KWARGS


class Policyholder(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "policyholders"
    __table_args__ = (
        Index("ix_policyholders_name_mobile", "full_name", "mobile_number"),
        MYSQL_KWARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()), index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    mobile_number: Mapped[str | None] = mapped_column(String(25), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    customer_code: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    policies: Mapped[list["Policy"]] = relationship(back_populates="policyholder")


class Vehicle(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "vehicles"
    __table_args__ = (
        Index("ix_vehicles_reg_chassis_engine", "registration_number", "chassis_number", "engine_number"),
        MYSQL_KWARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()), index=True
    )
    registration_number: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    engine_number: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    chassis_number: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    make: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str | None] = mapped_column(String(150), nullable=True)
    variant: Mapped[str | None] = mapped_column(String(150), nullable=True)
    fuel_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    manufacturing_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    registration_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    registration_city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    registration_state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    seating_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cubic_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)

    policies: Mapped[list["Policy"]] = relationship(back_populates="vehicle")


class Policy(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "policies"
    __table_args__ = (
        Index("ix_policies_type_expiry_deleted", "record_type", "expiry_date", "deleted_at"),
        Index("ix_policies_insurer_cat", "insurer_id", "category_id"),
        MYSQL_KWARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()), index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"), nullable=True, unique=True, index=True
    )
    insurer_id: Mapped[int | None] = mapped_column(
        ForeignKey("insurers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("insurance_categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    policyholder_id: Mapped[int | None] = mapped_column(
        ForeignKey("policyholders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    vehicle_id: Mapped[int | None] = mapped_column(
        ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True, index=True
    )

    record_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="QUOTATION", index=True
    )  # QUOTATION, ISSUED_POLICY, OTHER
    policy_number: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    quote_number: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    product_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    policy_status: Mapped[str | None] = mapped_column(String(50), nullable=True, default="ACTIVE")

    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    renewal_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    net_premium: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    gst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    total_premium: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    payment_frequency: Mapped[str | None] = mapped_column(String(40), nullable=True)
    idv: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    category_specific_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    creation_source: Mapped[str] = mapped_column(
        String(30), nullable=False, default="OCR_EXTRACTED", index=True
    )  # OCR_EXTRACTED, MANUAL_ENTRY, IMPORTED
    manually_created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    last_modified_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    internal_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    document = relationship("Document")
    insurer = relationship("Insurer")
    category = relationship("InsuranceCategory")
    policyholder: Mapped["Policyholder | None"] = relationship(back_populates="policies")
    vehicle: Mapped["Vehicle | None"] = relationship(back_populates="policies")
