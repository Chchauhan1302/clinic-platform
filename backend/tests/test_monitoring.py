def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _make_patient(client, token, name="Serious Case"):
    return client.post("/api/patients", json={"full_name": name}, headers=_auth(token)).json()["id"]


def test_assistant_can_shift_patient_to_monitoring(client, assistant_token):
    pid = _make_patient(client, assistant_token)

    res = client.post(f"/api/patients/{pid}/monitor",
                      json={"monitored": True, "reason": "post-MI, awaiting angiography"},
                      headers=_auth(assistant_token))
    assert res.status_code == 200
    assert res.json()["is_monitored"] is True
    assert res.json()["monitored_reason"] == "post-MI, awaiting angiography"


def test_removing_monitoring_clears_reason(client, assistant_token):
    pid = _make_patient(client, assistant_token)
    client.post(f"/api/patients/{pid}/monitor", json={"monitored": True, "reason": "watch"}, headers=_auth(assistant_token))

    res = client.post(f"/api/patients/{pid}/monitor", json={"monitored": False}, headers=_auth(assistant_token))
    assert res.status_code == 200
    assert res.json()["is_monitored"] is False
    assert res.json()["monitored_reason"] is None


def test_doctor_cannot_toggle_monitoring(client, assistant_token, doctor_token):
    pid = _make_patient(client, assistant_token)
    res = client.post(f"/api/patients/{pid}/monitor", json={"monitored": True}, headers=_auth(doctor_token))
    assert res.status_code == 403


def test_admin_monitoring_lists_manually_flagged_patient(client, assistant_token, admin_token):
    pid = _make_patient(client, assistant_token, name="Flag Me")
    client.post(f"/api/patients/{pid}/monitor", json={"monitored": True, "reason": "unstable"}, headers=_auth(assistant_token))

    res = client.get("/api/admin/monitoring", headers=_auth(admin_token))
    assert res.status_code == 200
    body = res.json()
    assert "monitored" in body and "flagged" in body
    names = {m["full_name"] for m in body["monitored"]}
    assert "Flag Me" in names
    entry = next(m for m in body["monitored"] if m["full_name"] == "Flag Me")
    assert entry["reason"] == "unstable"


def test_monitor_missing_patient_404(client, assistant_token):
    res = client.post("/api/patients/does-not-exist/monitor", json={"monitored": True}, headers=_auth(assistant_token))
    assert res.status_code == 404
