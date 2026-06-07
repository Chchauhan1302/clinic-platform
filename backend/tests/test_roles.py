from unittest.mock import patch
from tests.conftest import SAMPLE_CHECKUP, MOCK_PREDICTION


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def test_assistant_can_create_patient(client, assistant_token):
    res = client.post("/api/patients", json={"full_name": "Jane Doe", "admission_status": "outpatient"}, headers=_auth(assistant_token))
    assert res.status_code == 200
    assert res.json()["full_name"] == "Jane Doe"


def test_doctor_cannot_create_patient(client, doctor_token):
    res = client.post("/api/patients", json={"full_name": "X"}, headers=_auth(doctor_token))
    assert res.status_code == 403


def test_doctor_only_sees_assigned(client, db, admin_token, doctor_token, doctor_user, assistant_token):
    # assistant creates a patient
    pid = client.post("/api/patients", json={"full_name": "Assigned"}, headers=_auth(assistant_token)).json()["id"]
    # initially doctor sees none
    assert client.get("/api/doctor/patients", headers=_auth(doctor_token)).json() == []
    # admin assigns to doctor
    client.post(f"/api/admin/patients/{pid}/assign?doctor_id={doctor_user.id}", headers=_auth(admin_token))
    # now doctor sees exactly one
    docs = client.get("/api/doctor/patients", headers=_auth(doctor_token)).json()
    assert len(docs) == 1 and docs[0]["id"] == pid


def test_assistant_cannot_access_admin(client, assistant_token):
    res = client.get("/api/admin/leads", headers=_auth(assistant_token))
    assert res.status_code == 403


def test_assess_patient_creates_assessment(client, assistant_token):
    pid = client.post("/api/patients", json={"full_name": "P"}, headers=_auth(assistant_token)).json()["id"]
    with patch("app.routes.patients.ml_service.predict", return_value=MOCK_PREDICTION):
        res = client.post(f"/api/patients/{pid}/assess", json=SAMPLE_CHECKUP, headers=_auth(assistant_token))
    assert res.status_code == 200
    assert res.json()["risk_level"] == "Moderate Risk"
