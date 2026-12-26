import json
from pathlib import Path
import uuid

REF_DIR = Path(__file__).resolve().parents[3] / "reference_docs"


def _login(client, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_three_new_reference_pdfs_end_to_end(client):
    tok = _login(client, "admin@policyportal.com", "Admin@123456")
    headers = {"Authorization": f"Bearer {tok}"}

    cases = [
        {
            "filename": "201140020325700785801000.pdf",
            "insurer": "Liberty General Insurance",
            "doc_type": "ISSUED_POLICY",
            "category": "CAR",
            "policy_number": "201140020325700785801000",
            "insured": "ANIL DHIRAJLAL LADANI",
            "reg": "GJ11CD3213",
            "engine": "MJ87058",
            "chassis": "MAJAXXMRKAMJ87058",
            "make": "FORD",
            "start": "2026-02-03",
            "expiry": "2027-02-02",
            "total": 15689.0,
        },
        {
            "filename": "DG_20201AGENT_SCHEDULESC_D300707349_D300707349_1797234894361.pdf",
            "insurer": "Go Digit General Insurance",
            "doc_type": "ISSUED_POLICY",
            "category": "TWO_WHEELER",
            "policy_number": "D300707349",
            "insured": "MAYANKBHAI HARSHADBHAI DHULIA",
            "reg": "GJ03DQ8469",
            "engine": "JC44E1413955",
            "chassis": "ME4JC448FB8302944",
            "make": "HONDA",
            "start": "2027-01-22",
            "expiry": "2028-01-21",
            "total": 1353.46,
        },
        {
            "filename": "2302208058590600000.pdf",
            "insurer": "HDFC ERGO General Insurance",
            "doc_type": "ISSUED_POLICY",
            "category": "CAR",
            "policy_number": "2302208058590600000",
            "insured": "MR SABHAYA ATULBHAI MAGANBHAI",
            "reg": "GJ03PA8528",
            "engine": "KYR4M51369",
            "chassis": "MA1UN2KY7R2M36793",
            "make": "MAHINDRA",
            "start": "2026-01-06",
            "expiry": "2027-01-05",
            "total": 19301.0,
        },
    ]

    for c in cases:
        pdf_path = REF_DIR / c["filename"]
        assert pdf_path.exists(), f"Missing {pdf_path}"

        up = client.post(
            "/api/v1/documents/upload",
            files={"files": (c["filename"], pdf_path.read_bytes(), "application/pdf")},
            headers=headers,
        )
        assert up.status_code == 201
        up_item = up.json()["uploaded"][0]
        doc_uuid = up_item["document_uuid"]
        if up_item["is_duplicate"]:
            rep0 = client.post(f"/api/v1/documents/{doc_uuid}/reprocess", headers=headers)
            assert rep0.status_code in (202, 409)

        # Search by policy number
        sr = client.get("/api/v1/search/policies", params={"policy_number": c["policy_number"]}, headers=headers)
        assert sr.status_code == 200
        assert sr.json()["total"] >= 1
        pol_uuid = sr.json()["items"][0]["uuid"]

        # Search by vehicle registration
        sr_reg = client.get("/api/v1/search/policies", params={"vehicle_reg": c["reg"]}, headers=headers)
        assert sr_reg.status_code == 200
        assert any(i["uuid"] == pol_uuid for i in sr_reg.json()["items"])

        # Policy detail + attribution
        det = client.get(f"/api/v1/policies/{pol_uuid}", headers=headers)
        assert det.status_code == 200
        d = det.json()
        assert d["insurer_name"] == c["insurer"]
        assert d["record_type"] == c["doc_type"]
        assert d["category_code"] == c["category"]
        assert d["policy_number"] == c["policy_number"]
        assert c["insured"] in d["policyholder"]["full_name"].upper()
        assert d["vehicle"]["registration_number"] == c["reg"]
        assert d["vehicle"]["engine_number"] == c["engine"]
        assert d["vehicle"]["chassis_number"] == c["chassis"]
        assert d["vehicle"]["make"].upper() == c["make"]
        assert d["start_date"] == c["start"]
        assert d["expiry_date"] == c["expiry"]
        assert float(d["total_premium"]) == c["total"]
        assert d["creation_source"] == "OCR_EXTRACTED"
        assert d["activity_ownership"]["ocr_processed_by"] == "System (OCR Worker)"
        assert d["activity_ownership"]["uploaded_by_name"] == "System Administrator"

        # Original PDF download
        dl = client.get(f"/api/v1/documents/{doc_uuid}/download", headers=headers)
        assert dl.status_code == 200
        assert dl.content.startswith(b"%PDF-")

        # Reprocess document
        rep = client.post(f"/api/v1/documents/{doc_uuid}/reprocess", headers=headers)
        assert rep.status_code == 202


def test_manual_policy_entry_and_attribution(client):
    tok = _login(client, "admin@policyportal.com", "Admin@123456")
    headers = {"Authorization": f"Bearer {tok}"}
    unique_pol = f"MAN-{uuid.uuid4().hex[:8].upper()}"

    # 1. Create Motor policy manually without PDF
    motor_payload = {
        "insurer_code": "HDFC_ERGO",
        "category_code": "CAR",
        "record_type": "ISSUED_POLICY",
        "policy_number": unique_pol,
        "policyholder_name": "Manual Test Customer",
        "registration_number": "GJ03AB1234",
        "vehicle_make": "Hyundai",
        "vehicle_model": "Creta",
        "start_date": "2026-01-01",
        "expiry_date": "2027-01-01",
        "total_premium": 18500.0,
    }
    res = client.post(
        "/api/v1/policies/manual",
        data={"data": json.dumps(motor_payload)},
        headers=headers,
    )
    assert res.status_code == 201
    pol = res.json()
    assert pol["creation_source"] == "MANUAL_ENTRY"
    assert pol["policy_number"] == unique_pol
    assert pol["activity_ownership"]["has_document"] is False
    assert pol["activity_ownership"]["manually_created_by_name"] == "System Administrator"
    assert pol["activity_ownership"]["uploaded_by_name"] is None

    # 2. Duplicate policy number for same insurer -> 409 Conflict
    dup = client.post(
        "/api/v1/policies/manual",
        data={"data": json.dumps(motor_payload)},
        headers=headers,
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["existing_policy_uuid"] == pol["uuid"]

    # 3. Create Health policy manually WITH attached PDF
    health_pol = f"HLT-{uuid.uuid4().hex[:8].upper()}"
    health_payload = {
        "insurer_code": "STAR_HEALTH",
        "category_code": "HEALTH",
        "record_type": "ISSUED_POLICY",
        "policy_number": health_pol,
        "policyholder_name": "Health Customer",
        "total_premium": 12400.0,
    }
    ref_pdf = REF_DIR / "e5ca6225-cd23-45b1-aff5-8fdb20817948.pdf"
    res2 = client.post(
        "/api/v1/policies/manual",
        data={"data": json.dumps(health_payload)},
        files={"file": ("health_doc.pdf", ref_pdf.read_bytes(), "application/pdf")},
        headers=headers,
    )
    assert res2.status_code == 201
    pol2 = res2.json()
    assert pol2["creation_source"] == "MANUAL_ENTRY"
    assert pol2["activity_ownership"]["has_document"] is True
    assert pol2["activity_ownership"]["uploaded_by_name"] == "System Administrator"

    # 4. Activity timeline check
    tl = client.get(f"/api/v1/policies/{pol2['uuid']}/timeline", headers=headers)
    assert tl.status_code == 200
    assert any(ev["action"] == "MANUAL_POLICY_CREATED" for ev in tl.json()["events"])

    # 5. Attach PDF to existing manual policy (pol without PDF) without running OCR
    att = client.post(
        f"/api/v1/policies/{pol['uuid']}/attach-pdf",
        files={"file": ("handwritten.pdf", ref_pdf.read_bytes(), "application/pdf")},
        headers=headers,
    )
    assert att.status_code == 200
    att_data = att.json()
    assert att_data["activity_ownership"]["has_document"] is True
    assert att_data["activity_ownership"]["processing_status"] == "MANUAL_ENTRY"
    assert att_data["activity_ownership"]["ocr_processed_by"] is None
    dl = client.get(f"/api/v1/documents/{att_data['document_uuid']}/download", headers=headers)
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")

    # 6. Delete manual policy via DELETE /api/v1/policies/{uuid}
    del_res = client.delete(f"/api/v1/policies/{pol['uuid']}", headers=headers)
    assert del_res.status_code == 204
    gone = client.get(f"/api/v1/policies/{pol['uuid']}", headers=headers)
    assert gone.status_code == 404
