"""Audit logging: sensitive actions must leave a metadata trail, and the trail
must be readable by admins only."""


def _auth(t):
    return {"Authorization": f"Bearer {t}"}

# Minimal patient payload matching the fields used in test_patients.py
PATIENT = {"full_name": "Audit Test", "age": 60, "sex": 0, "room_number": "204"}


def test_patient_view_is_audited(client, db, assistant_token):
    from app.models.db_models import AuditLog
    created = client.post("/api/patients", json=PATIENT, headers=_auth(assistant_token))
    assert created.status_code == 200
    pid = created.json()["id"]
    client.get(f"/api/patients/{pid}", headers=_auth(assistant_token))

    actions = {a.action for a in db.query(AuditLog).all()}
    assert "patient.create" in actions
    assert "patient.view" in actions


def test_audit_endpoint_is_admin_only(client, assistant_token, admin_token):
    # assistant forbidden
    assert client.get("/api/admin/audit", headers=_auth(assistant_token)).status_code == 403
    # admin allowed
    assert client.get("/api/admin/audit", headers=_auth(admin_token)).status_code == 200


def test_audit_filter_by_target(client, db, assistant_token, admin_token):
    pid = client.post("/api/patients", json=PATIENT, headers=_auth(assistant_token)).json()["id"]
    client.get(f"/api/patients/{pid}", headers=_auth(assistant_token))

    res = client.get(f"/api/admin/audit?target_id={pid}", headers=_auth(admin_token))
    assert res.status_code == 200
    assert all(row["target_id"] == pid for row in res.json())
    assert len(res.json()) >= 2  # create + view
