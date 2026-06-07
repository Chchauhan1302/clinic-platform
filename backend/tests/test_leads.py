from unittest.mock import patch
from tests.conftest import SAMPLE_CHECKUP, MOCK_PREDICTION


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _make_lead(client, name="Lead Person"):
    return client.post("/api/public/lead", json={
        "consented": True, "contact_name": name, "contact_phone": "99999",
        "contact_email": "lead@example.com",
        "predicted_class": 2, "risk_level": "Moderate Risk", "disease_name": "CAD",
        "confidence": 70.0, "inputs": SAMPLE_CHECKUP,
    })


def test_assistant_can_list_leads(client, assistant_token):
    assert _make_lead(client).status_code == 200
    res = client.get("/api/leads", headers=_auth(assistant_token))
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_doctor_cannot_list_leads(client, doctor_token):
    assert client.get("/api/leads", headers=_auth(doctor_token)).status_code == 403


def test_convert_lead_creates_patient_and_marks_followed_up(client, assistant_token):
    _make_lead(client, "Convert Me")
    lead_id = client.get("/api/leads", headers=_auth(assistant_token)).json()[0]["id"]

    with patch("app.routes.leads.ml_service.predict", return_value=MOCK_PREDICTION):
        res = client.post(f"/api/leads/{lead_id}/convert", headers=_auth(assistant_token))
    assert res.status_code == 200
    assert res.json()["full_name"] == "Convert Me"

    found = client.get("/api/patients/search?name=Convert", headers=_auth(assistant_token)).json()
    assert any(p["full_name"] == "Convert Me" for p in found)

    leads = client.get("/api/leads", headers=_auth(assistant_token)).json()
    assert leads[0]["followed_up"] is True


def test_convert_twice_returns_400(client, assistant_token):
    _make_lead(client, "Twice")
    lead_id = client.get("/api/leads", headers=_auth(assistant_token)).json()[0]["id"]
    with patch("app.routes.leads.ml_service.predict", return_value=MOCK_PREDICTION):
        client.post(f"/api/leads/{lead_id}/convert", headers=_auth(assistant_token))
        res = client.post(f"/api/leads/{lead_id}/convert", headers=_auth(assistant_token))
    assert res.status_code == 400


def test_doctor_cannot_convert(client, assistant_token, doctor_token):
    _make_lead(client, "Hands Off")
    lead_id = client.get("/api/leads", headers=_auth(assistant_token)).json()[0]["id"]
    res = client.post(f"/api/leads/{lead_id}/convert", headers=_auth(doctor_token))
    assert res.status_code == 403


def test_convert_records_patient_trace(client, assistant_token):
    _make_lead(client, "Trace Me")
    lead_id = client.get("/api/leads", headers=_auth(assistant_token)).json()[0]["id"]
    with patch("app.routes.leads.ml_service.predict", return_value=MOCK_PREDICTION):
        conv = client.post(f"/api/leads/{lead_id}/convert", headers=_auth(assistant_token)).json()
    updated = client.get("/api/leads", headers=_auth(assistant_token)).json()[0]
    assert updated["converted_patient_id"] == conv["patient_id"]
