from unittest.mock import patch
from tests.conftest import SAMPLE_PUBLIC_CHECKUP, MOCK_PUBLIC_PREDICTION


def test_public_checkup_no_auth(client):
    with patch("app.routes.public.ml_service.predict_public", return_value=MOCK_PUBLIC_PREDICTION):
        res = client.post("/api/public/checkup", json=SAMPLE_PUBLIC_CHECKUP)
    assert res.status_code == 200
    body = res.json()
    assert body["risk_label"] == "Medium risk"
    assert body["risk_tier"] == 1
    assert "department_contact" in body
    assert "emergency" in body["department_contact"]
    assert "advice" in body


def test_department_info(client):
    res = client.get("/api/public/department")
    assert res.status_code == 200
    assert "phone" in res.json()


def test_lead_requires_consent(client):
    payload = {
        "consented": False, "predicted_class": 1, "risk_level": "Medium risk",
        "confidence": 42.0, "inputs": SAMPLE_PUBLIC_CHECKUP,
    }
    res = client.post("/api/public/lead", json=payload)
    assert res.status_code == 400


def test_lead_saved_with_consent(client):
    payload = {
        "consented": True, "contact_name": "John", "contact_phone": "999",
        "predicted_class": 1, "risk_level": "Medium risk",
        "confidence": 42.0, "inputs": SAMPLE_PUBLIC_CHECKUP,
    }
    res = client.post("/api/public/lead", json=payload)
    assert res.status_code == 200
    assert res.json()["followed_up"] is False


def test_public_checkup_bmi_derived(client):
    # Backend must accept height_cm + weight_kg and compute BMI itself
    with patch("app.routes.public.ml_service.predict_public", return_value=MOCK_PUBLIC_PREDICTION) as mock:
        res = client.post("/api/public/checkup", json=SAMPLE_PUBLIC_CHECKUP)
    assert res.status_code == 200
    # Verify the service was called with 'bmi' key (derived by route), not 'height_cm'
    called_inputs = mock.call_args[0][0]
    assert "bmi" in called_inputs
    assert "height_cm" not in called_inputs
    assert "systolic_bp" in called_inputs


def test_public_checkup_returns_tier_shape(client):
    with patch("app.routes.public.ml_service.predict_public", return_value=MOCK_PUBLIC_PREDICTION):
        res = client.post("/api/public/checkup", json=SAMPLE_PUBLIC_CHECKUP)
    body = res.json()
    assert "risk_tier" in body
    assert "risk_label" in body
    assert "risk_probability" in body
    assert "recommended_action" in body
    # Must NOT contain old clinical-model fields
    assert "predicted_class" not in body
    assert "disease_name" not in body
