import io
import json
from pathlib import Path
import uuid

import pymupdf
from PIL import Image

from app.core.security import create_signed_download_token
from app.services.ocr.classifier import classify_document
from app.services.ocr.inspector import inspect_pdf
from app.services.ocr.pipeline import run_ocr_pipeline

TESTS_DIR = Path(__file__).resolve().parent
REF_DIR = TESTS_DIR.parents[2] / "reference_docs"
DATASET_PATH = TESTS_DIR / "evaluation_dataset.json"


def _make_text_pdf(pages_text: list[str], rotation: int = 0) -> bytes:
    doc = pymupdf.open()
    for txt in pages_text:
        page = doc.new_page()
        page.insert_text((50, 70), txt, fontsize=11)
        if rotation:
            page.set_rotation(rotation)
    out = doc.tobytes()
    doc.close()
    return out


def _make_scanned_pdf() -> bytes:
    img = Image.new("RGB", (600, 800), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=buf.getvalue())
    out = doc.tobytes()
    doc.close()
    return out


def test_evaluation_dataset_reference_pdfs():
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    tested = 0
    for case in dataset["reference_documents"]:
        pdf_path = REF_DIR / case["filename"]
        if not pdf_path.exists():
            continue
        tested += 1
        res = run_ocr_pipeline(pdf_path.read_bytes())
        exp = case["expected"]

        assert res.classification.insurer_code == exp["insurer_code"], case["id"]
        assert res.classification.document_type == exp["document_type"], case["id"]
        assert res.classification.category_code == exp["category_code"], case["id"]

        got = {k: v.value for k, v in res.fields.items()}
        for k, v in exp["fields"].items():
            if isinstance(v, str):
                assert str(got.get(k, "")).upper() == v.upper(), f"{case['id']} field {k}: {got.get(k)} != {v}"
            else:
                assert got.get(k) == v, f"{case['id']} field {k}: {got.get(k)} != {v}"
    assert tested >= 1, "No reference PDFs found in reference_docs/"


def test_name_keyword_extraction():
    pdf_bytes = _make_text_pdf([
        "Go Digit General Insurance Ltd\n"
        "Policy Schedule\n"
        "Digit Contractor's Plant and Machinery Insurance\n"
        "Insured Details\n"
        "Name PUJAM INFRASTRUCTURE PRIVATE LIMITED\n"
        "Policy Number D312524690\n"
        "Policy Period From 12-12-2026 To 11-12-2027\n"
        "Total Premium INR 11,812.41\n"
    ])
    res = run_ocr_pipeline(pdf_bytes)
    assert res.classification.category_code == "PROPERTY"
    assert res.fields["policyholder_name"].value == "PUJAM INFRASTRUCTURE PRIVATE LIMITED"
    assert res.fields["policy_number"].value == "D312524690"


def test_changed_labels_and_health_category():
    pdf_bytes = _make_text_pdf([
        "Star Health and Allied Insurance Co Ltd\n"
        "Policy Schedule\n"
        "Certificate Number: SH-2026-998877\n"
        "Customer Name: Rameshbhai Patel\n"
        "Sum Insured: Rs. 500000\n"
        "Nominee Name: Meena Patel\n"
        "Commencement Date: 01/04/2026\n"
        "Policy Valid Until: 31/03/2027\n"
        "Total Premium: Rs. 14500.00\n"
    ])
    res = run_ocr_pipeline(pdf_bytes)
    assert res.classification.insurer_code == "STAR_HEALTH"
    assert res.classification.category_code == "HEALTH"
    assert res.classification.document_type == "ISSUED_POLICY"
    got = {k: v.value for k, v in res.fields.items()}
    assert got["policy_number"] == "SH-2026-998877"
    assert got["policyholder_name"] == "Rameshbhai Patel"
    assert got["sum_insured"] == 500000.0
    assert got["nominee_name"] == "Meena Patel"
    assert got["start_date"] == "2026-04-01"
    assert got["expiry_date"] == "2027-03-31"
    assert got["total_premium"] == 14500.0


def test_classification_never_marks_proposal_or_renewal_as_issued_policy():
    prop = classify_document("ICICI Lombard General Insurance\nProposal Form\nProposer Name: Test User")
    assert prop.insurer_code == "ICICI_LOMBARD"
    assert prop.document_type != "ISSUED_POLICY"
    assert prop.document_subtype == "PROPOSAL_FORM"

    ren = classify_document("Bajaj Allianz General Insurance\nRenewal Notice\nDue for Renewal")
    assert ren.insurer_code == "BAJAJ_ALLIANZ"
    assert ren.document_type != "ISSUED_POLICY"
    assert ren.document_subtype == "RENEWAL_NOTICE"


def test_missing_fields_and_scanned_page_inspection():
    # Missing mandatory fields -> flagged for review
    incomplete_pdf = _make_text_pdf(["Some random text without policy number or name"])
    res = run_ocr_pipeline(incomplete_pdf)
    assert res.validation.needs_review is True
    assert len(res.validation.warnings) >= 1

    # Scanned image PDF -> per-page inspector detects needs_ocr=True
    scanned_bytes = _make_scanned_pdf()
    report = inspect_pdf(scanned_bytes)
    assert report.page_count == 1
    assert report.has_scanned_pages is True
    assert report.pages[0].needs_ocr is True

    # Rotated PDF -> inspector records rotation
    rot_pdf = _make_text_pdf(["Tata AIG General Insurance\nPolicy Schedule\nPolicy No: TA123456"], rotation=90)
    rot_report = inspect_pdf(rot_pdf)
    assert rot_report.pages[0].rotation == 90


def test_signed_download_url_reject_and_extraction_history(client):
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@policyportal.com", "password": "Admin@123456"},
    )
    assert login.status_code == 200
    tok = login.json()["access_token"]
    user_uuid = login.json()["user"]["uuid"]
    headers = {"Authorization": f"Bearer {tok}"}

    # Upload a fresh synthetic digital PDF
    pdf_bytes = _make_text_pdf([
        f"HDFC ERGO General Insurance\nPolicy Schedule\nPolicy No: HE{uuid.uuid4().hex[:8].upper()}\n"
        "Insured Name: Kiran Shah\nRegistration No: GJ01AB9999\n"
        "From: 01/05/2026\nTo: 30/04/2027\nTotal Premium: 9500\n"
    ])
    up = client.post(
        "/api/v1/documents/upload",
        files={"files": ("hdfc_test.pdf", pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert up.status_code == 201
    item = up.json()["uploaded"][0]
    doc_uuid = item["document_uuid"]

    # 1. Extraction history endpoint
    hist = client.get(f"/api/v1/documents/{doc_uuid}/extractions", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()["attempts"]) >= 1

    # 2. Signed temporary download URL
    dl_tok_res = client.post(f"/api/v1/documents/{doc_uuid}/download-token", headers=headers)
    assert dl_tok_res.status_code == 200
    signed_url = dl_tok_res.json()["url"]
    dl_res = client.get(signed_url)
    assert dl_res.status_code == 200
    assert dl_res.content.startswith(b"%PDF-")

    # Expired signed download token -> 401
    expired_tok = create_signed_download_token(
        document_uuid=doc_uuid, user_uuid=user_uuid, expires_seconds=-10
    )
    exp_res = client.get(f"/api/v1/documents/download-signed?token={expired_tok}")
    assert exp_res.status_code == 401

    # 3. Reject policy extraction
    doc_detail = client.get(f"/api/v1/documents/{doc_uuid}", headers=headers)
    pol_uuid = doc_detail.json()["policy_uuid"]
    rej = client.post(
        f"/api/v1/policies/{pol_uuid}/reject",
        json={"reason": "Incorrect vehicle details"},
        headers=headers,
    )
    assert rej.status_code == 200
    assert rej.json()["is_verified"] is False
    assert rej.json()["processing_status"] == "REJECTED"
