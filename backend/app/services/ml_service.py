"""
Wraps the existing trained model. The .pkl stores a TUPLE (model, scaler) —
always unpack both. Feature order is fixed and must match training exactly.
"""
import joblib
import numpy as np
from app.core.config import settings

FEATURE_COLUMNS = [
    'age', 'sex', 'cp', 'trestbps', 'chol', 'fbs', 'restecg', 'thalach',
    'exang', 'oldpeak', 'slope', 'ca', 'thal',
    'smoking_status', 'alcohol_consumption', 'physical_activity',
    'diet_quality', 'family_history', 'stress_level', 'sleep_hours', 'bmi'
]

# The PUBLIC (cardiac-free) model is trained on the 15 always-available features —
# FEATURE_COLUMNS minus the 6 ECG/angiogram fields. Used for anonymous self-checkups
# where those numbers are genuinely unknown, so nothing has to be estimated.
# Order is fixed and mirrors PUBLIC_FEATURE_COLUMNS in app/ml/train_public_model.py.
PUBLIC_FEATURE_COLUMNS = [
    'age', 'sex', 'cp', 'trestbps', 'chol', 'fbs', 'thalach',
    'smoking_status', 'alcohol_consumption', 'physical_activity',
    'diet_quality', 'family_history', 'stress_level', 'sleep_hours', 'bmi'
]

RISK_LEVEL = {0: "No Heart Disease", 1: "Mild Risk", 2: "Moderate Risk", 3: "Severe Risk"}
DISEASE_NAME = {0: "None", 1: "Angina", 2: "Coronary Artery Disease", 3: "Myocardial Infarction"}
RECOMMENDED_TESTS = {
    0: ["Regular checkup"],
    1: ["ECG", "Cholesterol Test"],
    2: ["Stress Test", "Echocardiogram"],
    3: ["Angiogram", "Cardiac MRI", "Blood Tests"],
}

# Cardiac fields that need an ECG/angiogram. In a public self-checkup these are
# usually unknown (None) and must be ESTIMATED rather than assumed normal.
OPTIONAL_FIELDS = ("restecg", "exang", "oldpeak", "slope", "ca", "thal")

_model = None
_scaler = None
_public_model = None
_public_scaler = None


def _load():
    global _model, _scaler
    if _model is None:
        _model, _scaler = joblib.load(settings.MODEL_PATH)  # TUPLE unpack — do not change


def _load_public():
    global _public_model, _public_scaler
    if _public_model is None:
        _public_model, _public_scaler = joblib.load(settings.PUBLIC_MODEL_PATH)  # (model, scaler) tuple


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _risk_score(d: dict) -> float:
    """A 0..1 cardiac-risk estimate built only from the always-present fields.
    Used to fill in the optional ECG/angiogram features for self-checkups."""
    age = d.get("age") or 50
    score = 0.0
    score += _clip((age - 40) / 40, 0, 1) * 0.20                 # age 40 → 80
    if d.get("sex") == 1:
        score += 0.05                                            # male
    # chest pain: more symptomatic → higher (lay-intuitive ordering)
    score += {1: 0.18, 2: 0.12, 3: 0.05, 4: 0.0}.get(d.get("cp"), 0.0)
    score += _clip((d.get("trestbps", 120) - 120) / 60, 0, 1) * 0.12   # BP
    score += _clip((d.get("chol", 200) - 200) / 140, 0, 1) * 0.12      # cholesterol
    if d.get("fbs") == 1:
        score += 0.06                                            # high fasting sugar
    # low max heart rate vs. age-expected (≈220−age)
    score += _clip(((220 - age) - d.get("thalach", 150)) / 60, 0, 1) * 0.10
    if d.get("family_history") == 1:
        score += 0.06
    score += _clip(d.get("smoking_status", 0) / 20, 0, 1) * 0.08
    score += _clip((d.get("bmi", 25) - 25) / 15, 0, 1) * 0.05
    score += _clip((3 - d.get("physical_activity", 3)) / 3, 0, 1) * 0.03
    score += _clip((d.get("stress_level", 5) - 5) / 5, 0, 1) * 0.03
    return _clip(score, 0.0, 1.0)


def _impute_optional(inputs: dict) -> dict:
    """Fill any missing (None) cardiac field from the risk score, so a high-risk
    profile is no longer masked by 'normal' ECG/angiogram defaults."""
    out = dict(inputs)
    if not any(out.get(f) is None for f in OPTIONAL_FIELDS):
        return out  # caller supplied all of them (e.g. a clinician) — use as-is

    score = _risk_score(out)
    cp = out.get("cp")
    if out.get("exang") is None:
        out["exang"] = 1 if (score >= 0.5 and cp in (1, 2)) else 0
    if out.get("oldpeak") is None:
        out["oldpeak"] = round(score * 3.5, 1)                   # 0 .. ~3.5
    if out.get("ca") is None:
        out["ca"] = int(round(score * 3))                       # 0 .. 3 vessels
    if out.get("slope") is None:
        out["slope"] = 3 if score >= 0.66 else 2 if score >= 0.33 else 1
    if out.get("restecg") is None:
        out["restecg"] = 2 if score >= 0.66 else 1 if score >= 0.40 else 0
    if out.get("thal") is None:
        out["thal"] = 6 if score >= 0.66 else 7 if score >= 0.40 else 3
    return out


def predict(inputs: dict) -> dict:
    _load()
    # Which cardiac fields are about to be estimated rather than measured?
    estimated = [f for f in OPTIONAL_FIELDS if inputs.get(f) is None]
    inputs = _impute_optional(inputs)
    values = np.array([[inputs[c] for c in FEATURE_COLUMNS]], dtype=np.float32)
    scaled = _scaler.transform(values)
    proba = _model.predict_proba(scaled)[0]
    cls = int(np.argmax(proba))
    return {
        "predicted_class": cls,
        "risk_level": RISK_LEVEL[cls],
        "disease_name": DISEASE_NAME[cls],
        "confidence": round(float(proba[cls]) * 100, 2),
        "probabilities": {str(i): round(float(p) * 100, 2) for i, p in enumerate(proba)},
        "recommended_tests": RECOMMENDED_TESTS[cls],
        "estimated_fields": estimated,
    }


def predict_public(inputs: dict) -> dict:
    """Run the cardiac-free PUBLIC model on the 15 always-available features.

    Used by the anonymous self-checkup. The 6 ECG/angiogram fields are ignored
    entirely (not estimated), so `estimated_fields` is always empty here. Returns
    the same shape as `predict()` so the frontend renders it identically."""
    _load_public()
    values = np.array([[inputs[c] for c in PUBLIC_FEATURE_COLUMNS]], dtype=np.float32)
    scaled = _public_scaler.transform(values)
    proba = _public_model.predict_proba(scaled)[0]
    cls = int(np.argmax(proba))
    return {
        "predicted_class": cls,
        "risk_level": RISK_LEVEL[cls],
        "disease_name": DISEASE_NAME[cls],
        "confidence": round(float(proba[cls]) * 100, 2),
        "probabilities": {str(i): round(float(p) * 100, 2) for i, p in enumerate(proba)},
        "recommended_tests": RECOMMENDED_TESTS[cls],
        "estimated_fields": [],
    }
