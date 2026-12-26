from datetime import date, datetime, timedelta, timezone
import io
import json
from pathlib import Path
import uuid

import openpyxl

from app.core.config import get_settings


def _login(client, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_insurer_master_crud_and_duplicates(client):
    tok = _login(client, "admin@policyportal.com", "Admin@123456")
    headers = {"Authorization": f"Bearer {tok}"}

    code = f"TST_{uuid.uuid4().hex[:6].upper()}"
    name = f"Test Insurer {code}"
    c = client.post(
        "/api/v1/insurers",
        json={"company_name": name, "short_name": "TI", "company_code": code},
        headers=headers,
    )
    assert c.status_code == 201
    ins_id = c.json()["id"]

    # Duplicate rejected
    dup = client.post(
        "/api/v1/insurers",
        json={"company_name": name, "company_code": code},
        headers=headers,
    )
    assert dup.status_code == 409

    # Edit & deactivate
    u = client.patch(
        f"/api/v1/insurers/{ins_id}",
        json={"is_active": False, "short_name": "TI2"},
        headers=headers,
    )
    assert u.status_code == 200
    assert u.json()["is_active"] is False
    assert u.json()["short_name"] == "TI2"

    # Search
    sr = client.get("/api/v1/insurers", params={"q": code}, headers=headers)
    assert sr.status_code == 200
    assert any(i["id"] == ins_id for i in sr.json()["items"])


def test_excel_import_reconciliation_and_export(client):
    tok = _login(client, "admin@policyportal.com", "Admin@123456")
    headers = {"Authorization": f"Bearer {tok}"}

    # Create a policy WITH attached PDF and a formula-like customer name to test export sanitization
    pol_no = f"XLS-{uuid.uuid4().hex[:8].upper()}"
    ref_pdf = Path(__file__).resolve().parents[3] / "reference_docs" / "e5ca6225-cd23-45b1-aff5-8fdb20817948.pdf"
    p_res = client.post(
        "/api/v1/policies/manual",
        data={
            "data": json.dumps({
                "insurer_code": "HDFC_ERGO",
                "category_code": "CAR",
                "record_type": "ISSUED_POLICY",
                "policy_number": pol_no,
                "policyholder_name": "=SUM(1,2) Excel Customer",
                "registration_number": "GJ03XY1234",
                "start_date": "2026-06-01",
                "expiry_date": (date.today() + timedelta(days=15)).isoformat(),
                "total_premium": 12000.0,
            })
        },
        files={"file": ("attached.pdf", ref_pdf.read_bytes(), "application/pdf")},
        headers=headers,
    )
    assert p_res.status_code == 201
    pol_uuid = p_res.json()["uuid"]

    # Build an Excel workbook with MATCHED, DATA_MISMATCH, DUPLICATE, MISSING_PDF, INVALID rows
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Policy No", "Insurer", "Customer", "Vehicle", "Premium"])
    ws.append([pol_no, "HDFC_ERGO", "Excel Customer", "GJ03XY1234", 12000.0])  # MATCHED
    ws.append([pol_no, "HDFC_ERGO", "Excel Customer", "GJ03XY1234", 12000.0])  # DUPLICATE
    ws.append(["MISSING-999", "HDFC_ERGO", "Missing PDF User", "GJ03ZZ0000", 5000.0])  # MISSING_PDF
    ws.append(["", "HDFC_ERGO", "Invalid Row", "", 0])  # INVALID
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    prev = client.post(
        "/api/v1/excel/preview",
        files={"file": ("batch.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert prev.status_code == 200
    assert prev.json()["total_rows"] == 4

    imp = client.post(
        "/api/v1/excel/import",
        data={
            "column_mapping": json.dumps({
                "policy_number": "Policy No",
                "insurer_name": "Insurer",
                "policyholder_name": "Customer",
                "vehicle_reg": "Vehicle",
                "total_premium": "Premium",
            })
        },
        files={"file": ("batch.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert imp.status_code == 201
    b = imp.json()
    assert b["matched_rows"] == 1
    assert b["duplicate_rows"] == 1
    assert b["missing_pdf_rows"] == 1
    assert b["invalid_rows"] == 1

    # Download reconciliation workbook
    rec_dl = client.get(f"/api/v1/excel/batches/{b['uuid']}/download-reconciliation", headers=headers)
    assert rec_dl.status_code == 200

    # Export policy to Excel & verify formula injection sanitization
    exp = client.post("/api/v1/excel/export", json={"policy_uuids": [pol_uuid]}, headers=headers)
    assert exp.status_code == 200
    exp_wb = openpyxl.load_workbook(io.BytesIO(exp.content))
    exp_ws = exp_wb.active
    assert exp_ws.cell(row=2, column=2).value == "'=SUM(1,2) Excel Customer"


def test_library_hierarchy_reminders_and_encrypted_vault(client):
    tok = _login(client, "admin@policyportal.com", "Admin@123456")
    headers = {"Authorization": f"Bearer {tok}"}

    # 1. Year/Month Library Hierarchy
    h = client.get("/api/v1/library/hierarchy", headers=headers)
    assert h.status_code == 200
    assert "years" in h.json()

    docs = client.get("/api/v1/library/documents", params={"year": 2026}, headers=headers)
    assert docs.status_code == 200

    # 2. Reminders + duplicate-safe 15-day expiry reminder generation
    due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    r_res = client.post(
        "/api/v1/reminders",
        json={"title": "Follow up customer", "reminder_type": "CUSTOMER_FOLLOW_UP", "due_at": due, "priority": "HIGH"},
        headers=headers,
    )
    assert r_res.status_code == 201
    r_uuid = r_res.json()["uuid"]

    gen1 = client.post("/api/v1/reminders/generate-expiry", params={"days": "30,15,7"}, headers=headers)
    assert gen1.status_code == 200
    gen2 = client.post("/api/v1/reminders/generate-expiry", params={"days": "30,15,7"}, headers=headers)
    assert gen2.status_code == 200
    assert gen2.json()["created_count"] == 0  # Idempotent, no duplicates

    comp = client.patch(f"/api/v1/reminders/{r_uuid}", json={"status": "COMPLETED"}, headers=headers)
    assert comp.status_code == 200
    assert comp.json()["status"] == "COMPLETED"

    # 3. Standalone Encrypted PAN/Aadhaar Vault (no policyholder link required)
    secret_bytes = b"%PDF-1.4\n%SENSITIVE_AADHAAR_PAYLOAD\n%%EOF"
    full_aadhaar = "123456789012"
    up = client.post(
        "/api/v1/vault/documents",
        data={
            "holder_name": "Standalone Vault Person",
            "holder_mobile": "9876543210",
            "document_type": "AADHAAR_CARD",
            "identifier": full_aadhaar,
        },
        files={"file": ("aadhaar.pdf", secret_bytes, "application/pdf")},
        headers=headers,
    )
    assert up.status_code == 201
    v_doc = up.json()
    assert v_doc["holder_name"] == "Standalone Vault Person"
    assert v_doc["masked_identifier"] == "XXXX-XXXX-9012"
    assert full_aadhaar not in json.dumps(v_doc)
    assert v_doc["is_encrypted"] is True

    # Search standalone vault
    vs = client.get("/api/v1/vault/documents", params={"q": "Standalone Vault"}, headers=headers)
    assert vs.status_code == 200
    assert any(d["uuid"] == v_doc["uuid"] for d in vs.json()["items"])

    # Download decrypted bytes
    dl = client.get(f"/api/v1/vault/documents/{v_doc['uuid']}/download", headers=headers)
    assert dl.status_code == 200
    assert dl.content == secret_bytes

    # Verify stored file on disk is encrypted (plaintext not present on disk)
    vault_dir = get_settings().resolved_storage_path.parent / "vault"
    enc_files = list(vault_dir.rglob(f"{v_doc['uuid']}.enc"))
    assert len(enc_files) == 1
    assert b"SENSITIVE_AADHAAR_PAYLOAD" not in enc_files[0].read_bytes()
