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


def test_borderline_flag_passes_through(client):
    # A probability near a cut-point should surface borderline=True to the client.
    mock = {**MOCK_PUBLIC_PREDICTION, "borderline": True}
    with patch("app.routes.public.ml_service.predict_public", return_value=mock):
        res = client.post("/api/public/checkup", json=SAMPLE_PUBLIC_CHECKUP)
    assert res.status_code == 200
    assert res.json()["borderline"] is True


def test_predict_public_borderline_logic():
    # Unit-test the tier/borderline math without loading the real .pkl model.
    from app.services import ml_service as ms

    class _FakeModel:
        def __init__(self, p): self._p = p
        def predict_proba(self, X): return [[1 - self._p, self._p]]

    class _FakeScaler:
        def transform(self, X): return X

    sample = {c: 0 for c in ms.PUBLIC_FEATURE_COLUMNS}

    # 0.31 is just above the 0.30 Low cut-point → Medium tier, borderline True
    ms._public_model, ms._public_scaler = _FakeModel(0.31), _FakeScaler()
    out = ms.predict_public(sample)
    assert out["risk_tier"] == 1 and out["borderline"] is True

    # 0.42 is comfortably mid-Medium → not borderline
    ms._public_model, ms._public_scaler = _FakeModel(0.42), _FakeScaler()
    out = ms.predict_public(sample)
    assert out["risk_tier"] == 1 and out["borderline"] is False

    ms._public_model = ms._public_scaler = None  # reset singletons
