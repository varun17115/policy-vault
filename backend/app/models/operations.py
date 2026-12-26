import uuid as uuid_lib
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin
from app.models.auth import MYSQL_KWARGS


class ExcelImportBatch(Base, TimestampMixin):
    __tablename__ = "excel_import_batches"
    __table_args__ = (
        Index("ix_excel_batches_user_created", "uploaded_by", "created_at"),
        MYSQL_KWARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()), index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    uploaded_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    matched_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_pdf_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mismatch_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_status: Mapped[str] = mapped_column(String(30), nullable=False, default="COMPLETED", index=True)
    column_mapping_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reconciliation_summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)

    rows: Mapped[list["ExcelImportRow"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class ExcelImportRow(Base):
    __tablename__ = "excel_import_rows"
    __table_args__ = (
        Index("ix_excel_rows_batch_status", "batch_id", "tracker_status"),
        Index("ix_excel_rows_policy_no", "policy_number"),
        MYSQL_KWARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("excel_import_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    insurer_id: Mapped[int | None] = mapped_column(
        ForeignKey("insurers.id", ondelete="SET NULL"), nullable=True
    )
    matched_policy_id: Mapped[int | None] = mapped_column(
        ForeignKey("policies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    policy_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    policyholder_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    vehicle_reg: Mapped[str | None] = mapped_column(String(40), nullable=True)
    tracker_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING_REVIEW", index=True
    )  # MATCHED, MISSING_PDF, DATA_MISMATCH, DUPLICATE, INVALID, PENDING_REVIEW
    raw_data_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    mismatch_details_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    batch: Mapped["ExcelImportBatch"] = relationship(back_populates="rows")


class Reminder(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "reminders"
    __table_args__ = (
        Index("ix_reminders_status_due", "status", "due_at"),
        Index("ix_reminders_policy_type_days", "policy_id", "reminder_type", "days_before_expiry"),
        MYSQL_KWARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()), index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reminder_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="CUSTOM", index=True
    )  # POLICY_EXPIRY, RENEWAL_FOLLOW_UP, PENDING_DOC_COLLECTION, POLICY_VERIFICATION, CUSTOMER_FOLLOW_UP, CUSTOM
    policyholder_id: Mapped[int | None] = mapped_column(
        ForeignKey("policyholders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    policy_id: Mapped[int | None] = mapped_column(
        ForeignKey("policies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_to_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM")  # LOW, MEDIUM, HIGH, URGENT
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)  # PENDING, COMPLETED, OVERDUE, CANCELLED
    days_before_expiry: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CustomerIdentityDocument(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "customer_identity_documents"
    __table_args__ = (
        Index("ix_cust_id_docs_holder_type", "holder_name", "document_type"),
        MYSQL_KWARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uuid: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()), index=True
    )
    policyholder_id: Mapped[int | None] = mapped_column(
        ForeignKey("policyholders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    holder_name: Mapped[str] = mapped_column(String(200), nullable=False, default="", index=True)
    holder_mobile: Mapped[str | None] = mapped_column(String(25), nullable=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_type: Mapped[str] = mapped_column(
        String(30), nullable=False, index=True
    )  # PAN_CARD, AADHAAR_CARD, OTHER_ID
    masked_identifier: Mapped[str | None] = mapped_column(String(40), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    replaces_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer_identity_documents.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
