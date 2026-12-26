export interface UserSummary {
  uuid: string;
  email: string;
  full_name: string;
  is_active: boolean;
  mfa_enabled: boolean;
  roles: string[];
  permissions: string[];
  last_login_at?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
}

export interface PolicyListItem {
  uuid: string;
  document_uuid: string | null;
  record_type: "QUOTATION" | "ISSUED_POLICY" | "OTHER";
  creation_source: "OCR_EXTRACTED" | "MANUAL_ENTRY" | "IMPORTED";
  is_draft: boolean;
  policy_number: string | null;
  quote_number: string | null;
  product_name: string | null;
  policy_status: string | null;
  insurer_name: string | null;
  category_name: string | null;
  category_code: string | null;
  policyholder_name: string | null;
  mobile_number: string | null;
  vehicle_reg: string | null;
  start_date: string | null;
  expiry_date: string | null;
  net_premium: number | null;
  total_premium: number | null;
  processing_status: string;
  is_verified: boolean;
  uploaded_by_name: string | null;
  created_at: string;
}

export interface FieldConfidence {
  field_name: string;
  field_value: string | null;
  confidence: number;
  source_page: number | null;
  source_snippet?: string | null;
  extraction_method?: string | null;
  verification_status?: string;
  is_corrected: boolean;
}

export interface ActivityOwnership {
  uploaded_by_name: string | null;
  uploaded_at: string | null;
  processing_method: string | null;
  ocr_processed_by: string | null;
  ocr_processed_at: string | null;
  manually_created_by_name: string | null;
  last_modified_by_name: string | null;
  last_modified_at: string | null;
  verified_by_name: string | null;
  verified_at: string | null;
  creation_source: string;
  processing_status: string;
  has_document: boolean;
}

export interface TimelineEvent {
  timestamp: string;
  actor: string;
  actor_type: string;
  action: string;
  resource_type: string;
  details: Record<string, unknown> | null;
}

export interface PolicyDetail extends PolicyListItem {
  insurer_code: string | null;
  issue_date: string | null;
  renewal_date: string | null;
  gst_amount: number | null;
  payment_frequency: string | null;
  idv: number | null;
  description?: string | null;
  internal_remarks?: string | null;
  notes?: string | null;
  category_specific_data: Record<string, unknown> | null;
  policyholder: {
    uuid: string;
    full_name: string;
    mobile_number: string | null;
    email: string | null;
    address: string | null;
    dob: string | null;
    customer_code: string | null;
  } | null;
  vehicle: {
    uuid: string;
    registration_number: string | null;
    engine_number: string | null;
    chassis_number: string | null;
    make: string | null;
    model: string | null;
    variant: string | null;
    fuel_type: string | null;
    manufacturing_year: number | null;
    registration_date: string | null;
    registration_city: string | null;
    registration_state: string | null;
    seating_capacity: number | null;
    cubic_capacity: number | null;
  } | null;
  overall_confidence: number | null;
  engine_used: string | null;
  original_filename: string | null;
  page_count: number;
  is_scanned: boolean;
  field_confidences: FieldConfidence[];
  validation_warnings?: string[];
  activity_ownership?: ActivityOwnership | null;
}

export interface DocumentListItem {
  uuid: string;
  original_filename: string;
  file_size_bytes: number;
  page_count: number;
  is_scanned: boolean;
  document_type: string;
  processing_status: string;
  is_archived: boolean;
  is_deleted: boolean;
  uploaded_by_name: string | null;
  uploaded_by_uuid: string | null;
  created_at: string;
  policy_uuid: string | null;
  policy_number: string | null;
  quote_number: string | null;
  insurer_name: string | null;
  category_name: string | null;
  policyholder_name: string | null;
  vehicle_reg: string | null;
}

export interface DashboardStats {
  cards: {
    total_documents: number;
    total_verified_policies: number;
    total_quotations: number;
    uploaded_today: number;
    uploaded_this_week: number;
    uploaded_this_month: number;
    uploaded_this_year: number;
    awaiting_review: number;
    failed_ocr: number;
    total_employees: number | null;
  };
  charts: {
    daily_uploads_30d: { date: string; count: number }[];
    monthly_uploads: { month: string; count: number }[];
    insurer_distribution: { name: string; count: number }[];
    category_distribution: { name: string; count: number }[];
    status_distribution: { status: string; count: number }[];
    upcoming_expiries: { window: string; count: number }[];
  };
}
