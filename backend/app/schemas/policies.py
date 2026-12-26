from datetime import date, datetime
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, Field


class PolicyholderOut(BaseModel):
    uuid: str
    full_name: str
    mobile_number: str | None = None
    email: str | None = None
    address: str | None = None
    dob: date | None = None
    customer_code: str | None = None


class VehicleOut(BaseModel):
    uuid: str
    registration_number: str | None = None
    engine_number: str | None = None
    chassis_number: str | None = None
    make: str | None = None
    model: str | None = None
    variant: str | None = None
    fuel_type: str | None = None
    manufacturing_year: int | None = None
    registration_date: date | None = None
    registration_city: str | None = None
    registration_state: str | None = None
    seating_capacity: int | None = None
    cubic_capacity: int | None = None


class ActivityOwnershipOut(BaseModel):
    uploaded_by_name: str | None = None
    uploaded_at: datetime | None = None
    processing_method: str | None = None
    ocr_processed_by: str | None = None
    ocr_processed_at: datetime | None = None
    manually_created_by_name: str | None = None
    last_modified_by_name: str | None = None
    last_modified_at: datetime | None = None
    verified_by_name: str | None = None
    verified_at: datetime | None = None
    creation_source: str = "OCR_EXTRACTED"
    processing_status: str = "MANUAL_ENTRY"
    has_document: bool = False


class PolicyListItem(BaseModel):
    uuid: str
    document_uuid: str | None = None
    record_type: str
    creation_source: str = "OCR_EXTRACTED"
    is_draft: bool = False
    policy_number: str | None = None
    quote_number: str | None = None
    product_name: str | None = None
    policy_status: str | None = None
    insurer_name: str | None = None
    category_name: str | None = None
    category_code: str | None = None
    policyholder_name: str | None = None
    mobile_number: str | None = None
    vehicle_reg: str | None = None
    start_date: date | None = None
    expiry_date: date | None = None
    net_premium: Decimal | None = None
    total_premium: Decimal | None = None
    processing_status: str
    is_verified: bool
    uploaded_by_name: str | None = None
    created_at: datetime


class PolicyDetailOut(PolicyListItem):
    insurer_code: str | None = None
    issue_date: date | None = None
    renewal_date: date | None = None
    gst_amount: Decimal | None = None
    payment_frequency: str | None = None
    idv: Decimal | None = None
    description: str | None = None
    internal_remarks: str | None = None
    notes: str | None = None
    category_specific_data: dict[str, Any] | None = None
    policyholder: PolicyholderOut | None = None
    vehicle: VehicleOut | None = None
    overall_confidence: float | None = None
    engine_used: str | None = None
    original_filename: str | None = None
    page_count: int = 0
    is_scanned: bool = False
    field_confidences: list[dict[str, Any]] = []
    validation_warnings: list[str] = []
    activity_ownership: ActivityOwnershipOut | None = None


class RejectPolicyRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class ManualPolicyCreateRequest(BaseModel):
    insurer_code: str = Field(min_length=1)
    category_code: str = Field(min_length=1)
    product_name: str | None = Field(default=None, max_length=200)
    record_type: str = Field(default="ISSUED_POLICY", pattern="^(QUOTATION|ISSUED_POLICY|OTHER)$")
    policy_number: str | None = Field(default=None, max_length=100)
    quote_number: str | None = Field(default=None, max_length=100)
    start_date: date | None = None
    expiry_date: date | None = None
    issue_date: date | None = None
    net_premium: Decimal | None = None
    gst_amount: Decimal | None = None
    total_premium: Decimal | None = None
    policy_status: str | None = Field(default="ACTIVE", max_length=50)

    # Policyholder
    policyholder_name: str = Field(min_length=2, max_length=200)
    mobile_number: str | None = Field(default=None, max_length=25)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = None
    dob: date | None = None

    # Vehicle (conditional for motor categories)
    registration_number: str | None = Field(default=None, max_length=40)
    engine_number: str | None = Field(default=None, max_length=80)
    chassis_number: str | None = Field(default=None, max_length=80)
    vehicle_make: str | None = Field(default=None, max_length=100)
    vehicle_model: str | None = Field(default=None, max_length=150)
    variant: str | None = Field(default=None, max_length=150)
    fuel_type: str | None = Field(default=None, max_length=40)
    manufacturing_year: int | None = None
    registration_date: date | None = None
    registration_city: str | None = Field(default=None, max_length=100)
    registration_state: str | None = Field(default=None, max_length=100)
    seating_capacity: int | None = None
    cubic_capacity: int | None = None
    idv: Decimal | None = None

    # Additional
    description: str | None = None
    internal_remarks: str | None = None
    notes: str | None = None
    category_specific_data: dict[str, Any] | None = None
    is_draft: bool = False


class PolicyUpdateRequest(BaseModel):
    record_type: str | None = Field(default=None, pattern="^(QUOTATION|ISSUED_POLICY|OTHER)$")
    policy_number: str | None = Field(default=None, max_length=100)
    quote_number: str | None = Field(default=None, max_length=100)
    product_name: str | None = Field(default=None, max_length=200)
    policy_status: str | None = Field(default=None, max_length=50)
    insurer_code: str | None = None
    category_code: str | None = None
    issue_date: date | None = None
    start_date: date | None = None
    expiry_date: date | None = None
    renewal_date: date | None = None
    net_premium: Decimal | None = None
    gst_amount: Decimal | None = None
    total_premium: Decimal | None = None
    payment_frequency: str | None = None
    idv: Decimal | None = None

    # Policyholder fields
    policyholder_name: str | None = Field(default=None, max_length=200)
    mobile_number: str | None = Field(default=None, max_length=25)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = None

    # Vehicle fields
    registration_number: str | None = Field(default=None, max_length=40)
    engine_number: str | None = Field(default=None, max_length=80)
    chassis_number: str | None = Field(default=None, max_length=80)
    vehicle_make: str | None = Field(default=None, max_length=100)
    vehicle_model: str | None = Field(default=None, max_length=150)
    variant: str | None = Field(default=None, max_length=150)
    fuel_type: str | None = Field(default=None, max_length=40)
    manufacturing_year: int | None = None
    registration_date: date | None = None
    registration_city: str | None = Field(default=None, max_length=100)
    registration_state: str | None = Field(default=None, max_length=100)
    seating_capacity: int | None = None
    cubic_capacity: int | None = None

    description: str | None = None
    internal_remarks: str | None = None
    notes: str | None = None
    category_specific_data: dict[str, Any] | None = None
    correction_note: str | None = Field(default=None, max_length=500)
