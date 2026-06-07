def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def test_admin_lists_all_staff_with_roles(client, admin_token, assistant_token, doctor_token):
    # the three token fixtures each create a user of that role
    res = client.get("/api/admin/staff", headers=_auth(admin_token))
    assert res.status_code == 200
    roles = {u["role"] for u in res.json()}
    assert {"admin", "assistant", "doctor"} <= roles
    assert all({"id", "full_name", "email", "role", "is_active"} <= set(u) for u in res.json())


def test_assistant_cannot_list_staff(client, assistant_token):
    assert client.get("/api/admin/staff", headers=_auth(assistant_token)).status_code == 403


def test_staff_detail_for_doctor_lists_assigned_patients(client, admin_token, assistant_token, doctor_user):
    # Onboard a patient and assign them to the doctor
    pid = client.post("/api/patients", json={"full_name": "Assigned One"}, headers=_auth(assistant_token)).json()["id"]
    client.post(f"/api/admin/patients/{pid}/assign", headers=_auth(admin_token), params={"doctor_id": doctor_user.id})

    res = client.get(f"/api/admin/staff/{doctor_user.id}", headers=_auth(admin_token))
    assert res.status_code == 200
    body = res.json()
    assert body["role"] == "doctor"
    assert "assessments_run" in body
    assert any(p["full_name"] == "Assigned One" for p in body["patients"])


def test_staff_detail_missing_404(client, admin_token):
    assert client.get("/api/admin/staff/nope", headers=_auth(admin_token)).status_code == 404


def test_assistant_cannot_view_staff_detail(client, assistant_token, doctor_user):
    res = client.get(f"/api/admin/staff/{doctor_user.id}", headers=_auth(assistant_token))
    assert res.status_code == 403
