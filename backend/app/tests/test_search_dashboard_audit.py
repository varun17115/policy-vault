def _login(client, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_search_edit_verify_dashboard_and_audit(client):
    tok = _login(client, "admin@policyportal.com", "Admin@123456")
    headers = {"Authorization": f"Bearer {tok}"}

    # Search by quote number
    s1 = client.get("/api/v1/search/policies", params={"q": "QVP003508853"}, headers=headers)
    assert s1.status_code == 200
    items = s1.json()["items"]
    assert len(items) >= 1
    pol = items[0]
    assert pol["quote_number"] == "QVP003508853"
    assert pol["record_type"] == "QUOTATION"
    policy_uuid = pol["uuid"]

    # Search by vehicle registration
    s2 = client.get("/api/v1/search/policies", params={"vehicle_reg": "GJ03KC4898"}, headers=headers)
    assert s2.status_code == 200
    assert any(i["uuid"] == policy_uuid for i in s2.json()["items"])

    # Manual correction & verification
    patch_res = client.patch(
        f"/api/v1/policies/{policy_uuid}",
        json={"correction_note": "Verified proposer name", "vehicle_model": "Endeavour 3.2 Titanium 4X4 AT"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["vehicle"]["model"] == "Endeavour 3.2 Titanium 4X4 AT"

    ver_res = client.post(f"/api/v1/policies/{policy_uuid}/verify", headers=headers)
    assert ver_res.status_code == 200
    assert ver_res.json()["is_verified"] is True

    # Dashboard stats
    dash = client.get("/api/v1/dashboard/stats", headers=headers)
    assert dash.status_code == 200
    cards = dash.json()["cards"]
    assert cards["total_documents"] >= 1
    assert cards["total_quotations"] >= 1

    # Audit logs
    audit = client.get("/api/v1/audit-logs", headers=headers)
    assert audit.status_code == 200
    actions = {row["action"] for row in audit.json()["items"]}
    assert "LOGIN_SUCCESS" in actions
    assert "POLICY_UPDATED" in actions
    assert "POLICY_VERIFIED" in actions
