from pathlib import Path
import uuid

import pytest
from fastapi import HTTPException

from app.services.ocr.pipeline import run_ocr_pipeline
from app.services.storage_service import LocalStorageBackend

REF_PDF = Path(__file__).resolve().parents[3] / "reference_docs" / "e5ca6225-cd23-45b1-aff5-8fdb20817948.pdf"


def _login(client, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_royal_sundaram_reference_ocr_regression():
    assert REF_PDF.exists(), f"Reference PDF missing at {REF_PDF}"
    res = run_ocr_pipeline(REF_PDF.read_bytes())

    assert res.classification.insurer_code == "ROYAL_SUNDARAM"
    assert res.classification.document_type == "QUOTATION"
    assert res.classification.category_code == "CAR"

    fields = {k: v.value for k, v in res.fields.items()}
    assert fields["quote_number"] == "QVP003508853"
    assert fields["registration_number"] == "GJ03KC4898"
    assert fields["engine_number"] == "HK20938"
    assert fields["chassis_number"] == "MAJAXXMRWAHK20938"
    assert fields["vehicle_make"].upper() == "FORD"
    assert "Endeavour" in fields["vehicle_model"]
    assert fields["fuel_type"] == "Diesel"
    assert fields["registration_city"].upper() == "RAJKOT"
    assert fields["registration_state"].upper() == "GUJARAT"
    assert fields["registration_date"] == "2017-11-28"
    assert fields["start_date"] == "2026-11-25"
    assert fields["expiry_date"] == "2027-11-24"
    assert fields["net_premium"] == 17543.0
    assert fields["total_premium"] == 20700.74


def test_upload_validation_and_path_traversal(client):
    tok = _login(client, "admin@policyportal.com", "Admin@123456")

    # Fake PDF extension / invalid signature
    bad_ext = client.post(
        "/api/v1/documents/upload",
        files={"files": ("evil.txt", b"hello", "text/plain")},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert bad_ext.status_code == 201
    assert len(bad_ext.json()["errors"]) == 1

    bad_sig = client.post(
        "/api/v1/documents/upload",
        files={"files": ("fake.pdf", b"NOT_A_PDF_BYTES", "application/pdf")},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert bad_sig.status_code == 201
    assert len(bad_sig.json()["errors"]) == 1

    # Storage path traversal check
    storage = LocalStorageBackend()
    with pytest.raises(HTTPException):
        storage.read_bytes("../../etc/passwd")


def test_end_to_end_upload_download_and_idor(client):
    admin_tok = _login(client, "admin@policyportal.com", "Admin@123456")

    # Create two employees to test IDOR isolation
    emp1_email = f"idor1_{uuid.uuid4().hex[:6]}@policyportal.com"
    emp2_email = f"idor2_{uuid.uuid4().hex[:6]}@policyportal.com"
    for email in (emp1_email, emp2_email):
        r = client.post(
            "/api/v1/employees",
            json={"email": email, "full_name": "Emp User", "password": "Password@123", "role_name": "EMPLOYEE"},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert r.status_code == 201

    emp1_tok = _login(client, emp1_email, "Password@123")
    emp2_tok = _login(client, emp2_email, "Password@123")

    # Employee 1 uploads Royal Sundaram PDF (with unique trailing PDF comment for fresh ownership test)
    unique_pdf = REF_PDF.read_bytes() + f"\n%test-{uuid.uuid4().hex}\n".encode()
    up = client.post(
        "/api/v1/documents/upload",
        files={"files": ("royal_sundaram.pdf", unique_pdf, "application/pdf")},
        headers={"Authorization": f"Bearer {emp1_tok}"},
    )
    assert up.status_code == 201
    uploaded = up.json()["uploaded"]
    assert len(uploaded) == 1
    doc_uuid = uploaded[0]["document_uuid"]

    # Duplicate upload returns is_duplicate=True
    dup = client.post(
        "/api/v1/documents/upload",
        files={"files": ("royal_sundaram.pdf", unique_pdf, "application/pdf")},
        headers={"Authorization": f"Bearer {emp1_tok}"},
    )
    assert dup.status_code == 201
    assert dup.json()["uploaded"][0]["is_duplicate"] is True

    # Employee 1 can download
    dl1 = client.get(f"/api/v1/documents/{doc_uuid}/download", headers={"Authorization": f"Bearer {emp1_tok}"})
    assert dl1.status_code == 200
    assert dl1.content.startswith(b"%PDF-")

    # Employee 2 cannot download or inspect Employee 1's document (IDOR protection)
    dl2 = client.get(f"/api/v1/documents/{doc_uuid}/download", headers={"Authorization": f"Bearer {emp2_tok}"})
    assert dl2.status_code == 403
