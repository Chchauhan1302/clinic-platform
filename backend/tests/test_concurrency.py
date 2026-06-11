"""Concurrency hardening: optimistic locking on patient edits, and exactly-once
lead conversion.

Two different problems, two different locking strategies:
  - Patient edit  -> OPTIMISTIC (version check, 409 on stale): conflicts are rare,
    blocking would hurt UX, so let both proceed but detect & reject the stale write.
  - Lead convert  -> PESSIMISTIC/atomic claim: must happen exactly once, so block
    the second writer with a single conditional UPDATE.
"""
from unittest.mock import patch
from tests.conftest import SAMPLE_PUBLIC_CHECKUP, MOCK_PREDICTION


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


PATIENT = {"full_name": "Concurrency Test", "age": 55, "sex": 1}


def test_patient_out_exposes_version(client, assistant_token):
    pid = client.post("/api/patients", json=PATIENT, headers=_auth(assistant_token)).json()["id"]
    got = client.get(f"/api/patients/{pid}", headers=_auth(assistant_token)).json()
    assert got["version"] == 0


def test_update_increments_version(client, assistant_token):
    pid = client.post("/api/patients", json=PATIENT, headers=_auth(assistant_token)).json()["id"]
    r = client.patch(f"/api/patients/{pid}", json={"room_number": "101"}, headers=_auth(assistant_token))
    assert r.status_code == 200
    assert r.json()["version"] == 1


def test_stale_version_is_rejected_409(client, assistant_token):
    pid = client.post("/api/patients", json=PATIENT, headers=_auth(assistant_token)).json()["id"]
    a = client.patch(f"/api/patients/{pid}", json={"room_number": "101", "version": 0},
                     headers=_auth(assistant_token))
    assert a.status_code == 200
    b = client.patch(f"/api/patients/{pid}", json={"room_number": "202", "version": 0},
                     headers=_auth(assistant_token))
    assert b.status_code == 409
    final = client.get(f"/api/patients/{pid}", headers=_auth(assistant_token)).json()
    assert final["room_number"] == "101"


def test_update_without_version_still_works(client, assistant_token):
    pid = client.post("/api/patients", json=PATIENT, headers=_auth(assistant_token)).json()["id"]
    r = client.patch(f"/api/patients/{pid}", json={"room_number": "303"}, headers=_auth(assistant_token))
    assert r.status_code == 200


def _make_lead(client, name="Once"):
    return client.post("/api/public/lead", json={
        "consented": True, "contact_name": name, "contact_phone": "9",
        "contact_email": "l@example.com", "predicted_class": 1,
        "risk_level": "Medium risk", "confidence": 40.0, "inputs": SAMPLE_PUBLIC_CHECKUP,
    })


def test_lead_converts_exactly_once(client, db, assistant_token):
    _make_lead(client)
    lead_id = client.get("/api/leads", headers=_auth(assistant_token)).json()[0]["id"]
    with patch("app.routes.leads.ml_service.predict", return_value=MOCK_PREDICTION):
        first = client.post(f"/api/leads/{lead_id}/convert", headers=_auth(assistant_token))
        assert first.status_code == 200
        second = client.post(f"/api/leads/{lead_id}/convert", headers=_auth(assistant_token))
    assert second.status_code == 400
