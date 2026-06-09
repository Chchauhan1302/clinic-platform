"""
Wraps the existing trained model. The .pkl stores a TUPLE (model, scaler) —
always unpack both. Feature order is fixed and must match training exactly.
"""
import joblib
import numpy as np
from app.core.config import settings

# ── Clinical model (21 features) ─────────────────────────────────────────────
# Used by staff assessments. The 6 OPTIONAL_FIELDS require ECG/angiogram;
# when absent they are estimated by _impute_optional() rather than fixed to
# 'normal' defaults (which would mask real risk).

FEATURE_COLUMNS = [
    'age', 'sex', 'cp', 'trestbps', 'chol', 'fbs', 'restecg', 'thalach',
    'exang', 'oldpeak', 'slope', 'ca', 'thal',
    'smoking_status', 'alcohol_consumption', 'physical_activity',
    'diet_quality', 'family_history', 'stress_level', 'sleep_hours', 'bmi'
]

OPTIONAL_FIELDS = ("restecg", "exang", "oldpeak", "slope", "ca", "thal")

RISK_LEVEL   = {0: "No Heart Disease", 1: "Mild Risk", 2: "Moderate Risk", 3: "Severe Risk"}
DISEASE_NAME = {0: "None", 1: "Angina", 2: "Coronary Artery Disease", 3: "Myocardial Infarction"}
RECOMMENDED_TESTS = {
    0: ["Regular checkup"],
    1: ["ECG", "Cholesterol Test"],
    2: ["Stress Test", "Echocardiogram"],
    3: ["Angiogram", "Cardiac MRI", "Blood Tests"],
}

# ── Public risk-tier model (10 features) ─────────────────────────────────────
# Trained on the Kaggle Cardiovascular Disease dataset (~70k rows).
# All inputs are objective and non-invasive — no ECG/angiogram required.
# Returns a calibrated probability → Low / Medium / High tier, NOT a disease label.

PUBLIC_FEATURE_COLUMNS = [
    'age', 'sex', 'bmi', 'systolic_bp', 'diastolic_bp',
    'cholesterol_band', 'glucose_band', 'smoker', 'alcohol', 'physically_active'
]

# Probability cut-points — mirrored in train_public_model.py.
# Tuned for screening sensitivity: err toward flagging.
_PUBLIC_TIER_LOW_MAX = 0.30   # P < 0.30  → tier 0 (Low)
_PUBLIC_TIER_MED_MAX = 0.55   # P < 0.55  → tier 1 (Medium); ≥ 0.55 → tier 2 (High)

# How close to a cut-point counts as "borderline". A probability within this band
# of either threshold is flagged so the UI can be honest that the patient sits near
# a tier boundary, instead of presenting a hard tier with false confidence. This is
# only meaningful BECAUSE the model is calibrated — the probability is trustworthy
# enough to reason about its distance from the cut-point.
_PUBLIC_TIER_BORDERLINE_BAND = 0.05

PUBLIC_TIER_LABELS = {0: "Low risk", 1: "Medium risk", 2: "High risk"}
PUBLIC_TIER_ACTIONS = {
    0: ("Your risk indicators look healthy. Keep up your lifestyle and schedule "
        "routine checkups to stay on top of your heart health."),
    1: ("Your result suggests moderate cardiovascular risk. Consider scheduling "
        "a checkup with your GP or a cardiologist to review your risk factors."),
    2: ("Your result suggests elevated cardiovascular risk. Please contact the "
        "cardiology department for a professional assessment. If you experience "
        "chest pain, breathlessness, or other emergency symptoms, call the "
        "emergency number immediately."),
}

# ── Lazy-loaded singletons ────────────────────────────────────────────────────
_model         = None
_scaler        = None
_public_model  = None
_public_scaler = None


def _load():
    global _model, _scaler
    if _model is None:
        _model, _scaler = joblib.load(settings.MODEL_PATH)  # (model, scaler) tuple


def _load_public():
    global _public_model, _public_scaler
    if _public_model is None:
        _public_model, _public_scaler = joblib.load(settings.PUBLIC_MODEL_PATH)


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _risk_score(d: dict) -> float:
    """0..1 cardiac-risk estimate from always-present fields.
    Drives imputation of the optional ECG/angiogram fields."""
    age   = d.get("age") or 50
    score = 0.0
    score += _clip((age - 40) / 40, 0, 1) * 0.20
    if d.get("sex") == 1:
        score += 0.05
    score += {1: 0.18, 2: 0.12, 3: 0.05, 4: 0.0}.get(d.get("cp"), 0.0)
    score += _clip((d.get("trestbps", 120) - 120) / 60, 0, 1) * 0.12
    score += _clip((d.get("chol", 200)    - 200) / 140, 0, 1) * 0.12
    if d.get("fbs") == 1:
        score += 0.06
    score += _clip(((220 - age) - d.get("thalach", 150)) / 60, 0, 1) * 0.10
    if d.get("family_history") == 1:
        score += 0.06
    score += _clip(d.get("smoking_status", 0)  / 20, 0, 1) * 0.08
    score += _clip((d.get("bmi", 25) - 25)      / 15, 0, 1) * 0.05
    score += _clip((3 - d.get("physical_activity", 3)) / 3, 0, 1) * 0.03
    score += _clip((d.get("stress_level", 5) - 5)      / 5, 0, 1) * 0.03
    return _clip(score, 0.0, 1.0)


def _impute_optional(inputs: dict) -> dict:
    """Fill any missing (None) cardiac field from the risk score.
    Assuming 'normal' for a high-risk profile would mask genuine risk."""
    out = dict(inputs)
    if not any(out.get(f) is None for f in OPTIONAL_FIELDS):
        return out
    score = _risk_score(out)
    cp    = out.get("cp")
    if out.get("exang")  is None: out["exang"]  = 1 if (score >= 0.5 and cp in (1, 2)) else 0
    if out.get("oldpeak") is None: out["oldpeak"] = round(score * 3.5, 1)
    if out.get("ca")      is None: out["ca"]      = int(round(score * 3))
    if out.get("slope")   is None: out["slope"]   = 3 if score >= 0.66 else 2 if score >= 0.33 else 1
    if out.get("restecg") is None: out["restecg"] = 2 if score >= 0.66 else 1 if score >= 0.40 else 0
    if out.get("thal")    is None: out["thal"]    = 6 if score >= 0.66 else 7 if score >= 0.40 else 3
    return out


def predict(inputs: dict) -> dict:
    """Run the 21-feature clinical model. Used for staff assessments."""
    _load()
    estimated = [f for f in OPTIONAL_FIELDS if inputs.get(f) is None]
    inputs = _impute_optional(inputs)
    values = np.array([[inputs[c] for c in FEATURE_COLUMNS]], dtype=np.float32)
    scaled = _scaler.transform(values)
    proba  = _model.predict_proba(scaled)[0]
    cls    = int(np.argmax(proba))
    return {
        "predicted_class":   cls,
        "risk_level":        RISK_LEVEL[cls],
        "disease_name":      DISEASE_NAME[cls],
        "confidence":        round(float(proba[cls]) * 100, 2),
        "probabilities":     {str(i): round(float(p) * 100, 2) for i, p in enumerate(proba)},
        "recommended_tests": RECOMMENDED_TESTS[cls],
        "estimated_fields":  estimated,
    }


def predict_public(inputs: dict) -> dict:
    """Run the calibrated PUBLIC risk-tier model on the 10 objective features.

    Returns Low/Medium/High tier + calibrated probability instead of a 4-class
    disease label (unlearnable from risk factors alone). 'estimated_fields' is
    always empty because this model never needs ECG/angiogram values.
    """
    _load_public()
    values = np.array([[inputs[c] for c in PUBLIC_FEATURE_COLUMNS]], dtype=np.float32)
    scaled = _public_scaler.transform(values)
    prob   = float(_public_model.predict_proba(scaled)[0][1])

    if prob < _PUBLIC_TIER_LOW_MAX:
        tier = 0
    elif prob < _PUBLIC_TIER_MED_MAX:
        tier = 1
    else:
        tier = 2

    # Honesty signal: is this probability sitting near a tier cut-point? If so the
    # tier could flip with a small change in inputs, and the UI should say so rather
    # than imply a hard boundary. Distance to the nearest active cut-point:
    dist_to_cut = min(
        abs(prob - _PUBLIC_TIER_LOW_MAX),
        abs(prob - _PUBLIC_TIER_MED_MAX),
    )
    borderline = dist_to_cut <= _PUBLIC_TIER_BORDERLINE_BAND

    return {
        "risk_tier":          tier,
        "risk_label":         PUBLIC_TIER_LABELS[tier],
        "risk_probability":   round(prob, 4),
        "borderline":         borderline,
        "recommended_action": PUBLIC_TIER_ACTIONS[tier],
        "estimated_fields":   [],
    }
