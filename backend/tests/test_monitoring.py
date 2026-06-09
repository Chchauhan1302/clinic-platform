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


def test_monitoring_uses_constant_queries_no_n_plus_1(db):
    """Regression guard: flag_worsening_patients must NOT issue one query per
    patient. With many patients it should stay at a small constant query count."""
    import datetime
    from sqlalchemy import event
    from app.models.db_models import Patient, Assessment, User
    from app.services.monitoring import flag_worsening_patients

    doc = User(email="qc@t.com", full_name="QC", password_hash="x", role="doctor")
    db.add(doc); db.commit()
    for i in range(15):
        p = Patient(full_name=f"QC{i}", assigned_doctor_id=doc.id)
        db.add(p); db.commit()
        db.add(Assessment(patient_id=p.id, inputs={}, predicted_class=1, risk_level="Low",
                          created_at=datetime.datetime(2024, 1, 1)))
        db.add(Assessment(patient_id=p.id, inputs={}, predicted_class=3, risk_level="High",
                          created_at=datetime.datetime(2024, 2, 1)))
        db.commit()

    count = {"n": 0}

    def _count(conn, cur, stmt, params, ctx, many):
        if stmt.strip().upper().startswith("SELECT"):
            count["n"] += 1

    # Listen on the engine THIS session is actually bound to (the test engine in
    # conftest), not app.database.engine — otherwise the counter sees no queries.
    bind = db.get_bind()
    event.listen(bind, "before_cursor_execute", _count)
    try:
        result = flag_worsening_patients(db, doctor_id=doc.id)
    finally:
        event.remove(bind, "before_cursor_execute", _count)

    assert len(result) == 15            # all 15 worsened
    assert count["n"] <= 4              # constant, NOT ~16 (would be N+1)
