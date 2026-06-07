from unittest.mock import patch
from tests.conftest import SAMPLE_CHECKUP, MOCK_PREDICTION


def test_public_checkup_no_auth(client):
    with patch("app.routes.public.ml_service.predict_public", return_value=MOCK_PREDICTION):
        res = client.post("/api/public/checkup", json=SAMPLE_CHECKUP)
    assert res.status_code == 200
    body = res.json()
    assert body["risk_level"] == "Moderate Risk"
    # department contact must be present
    assert "department_contact" in body
    assert "emergency" in body["department_contact"]


def test_department_info(client):
    res = client.get("/api/public/department")
    assert res.status_code == 200
    assert "phone" in res.json()


def test_lead_requires_consent(client):
    payload = {
        "consented": False, "predicted_class": 2, "risk_level": "Moderate Risk",
        "disease_name": "CAD", "confidence": 72.5, "inputs": SAMPLE_CHECKUP,
    }
    res = client.post("/api/public/lead", json=payload)
    assert res.status_code == 400


def test_lead_saved_with_consent(client):
    payload = {
        "consented": True, "contact_name": "John", "contact_phone": "999",
        "predicted_class": 2, "risk_level": "Moderate Risk",
        "disease_name": "CAD", "confidence": 72.5, "inputs": SAMPLE_CHECKUP,
    }
    res = client.post("/api/public/lead", json=payload)
    assert res.status_code == 200
    assert res.json()["followed_up"] is False


def test_checkup_surfaces_estimated_fields(client):
    # The public model returns estimated_fields=[]; this checks the field passes through.
    mock = {**MOCK_PREDICTION, "estimated_fields": []}
    with patch("app.routes.public.ml_service.predict_public", return_value=mock):
        res = client.post("/api/public/checkup", json=SAMPLE_CHECKUP)
    assert res.status_code == 200
    assert res.json()["estimated_fields"] == []
