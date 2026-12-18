import uuid


def _login(client, email: str, password: str):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_admin_login_and_me(client):
    res = _login(client, "admin@policyportal.com", "Admin@123456")
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert "ADMIN" in data["user"]["roles"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "admin@policyportal.com"


def test_invalid_login(client):
    res = _login(client, "admin@policyportal.com", "WrongPassword123!")
    assert res.status_code == 401


def test_refresh_rotation_and_logout(client):
    res = _login(client, "admin@policyportal.com", "Admin@123456")
    assert res.status_code == 200
    csrf = client.cookies.get("csrf_token")
    assert csrf

    ref = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert ref.status_code == 200
    assert "access_token" in ref.json()

    out = client.post("/api/v1/auth/logout")
    assert out.status_code == 204


def test_rbac_employee_restrictions_and_inactive_block(client):
    admin_res = _login(client, "admin@policyportal.com", "Admin@123456")
    admin_tok = admin_res.json()["access_token"]

    emp_email = f"emp_{uuid.uuid4().hex[:8]}@policyportal.com"
    create_res = client.post(
        "/api/v1/employees",
        json={
            "email": emp_email,
            "full_name": "Test Employee",
            "password": "Employee@1234",
            "role_name": "EMPLOYEE",
        },
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert create_res.status_code == 201
    emp_uuid = create_res.json()["uuid"]

    emp_login = _login(client, emp_email, "Employee@1234")
    assert emp_login.status_code == 200
    emp_tok = emp_login.json()["access_token"]

    # Employee cannot access admin-only endpoints
    assert client.get("/api/v1/employees", headers={"Authorization": f"Bearer {emp_tok}"}).status_code == 403
    assert client.get("/api/v1/audit-logs", headers={"Authorization": f"Bearer {emp_tok}"}).status_code == 403
    assert client.get("/api/v1/settings", headers={"Authorization": f"Bearer {emp_tok}"}).status_code == 403

    # Admin deactivates employee -> login blocked
    deact = client.patch(
        f"/api/v1/employees/{emp_uuid}",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert deact.status_code == 200
    blocked = _login(client, emp_email, "Employee@1234")
    assert blocked.status_code == 403

    # Admin updates employee name, checks activity, and deletes employee
    upd = client.patch(
        f"/api/v1/employees/{emp_uuid}",
        json={"full_name": "Updated Employee"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Updated Employee"

    act = client.get(f"/api/v1/employees/{emp_uuid}/activity", headers={"Authorization": f"Bearer {admin_tok}"})
    assert act.status_code == 200

    dele = client.delete(f"/api/v1/employees/{emp_uuid}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert dele.status_code == 204
