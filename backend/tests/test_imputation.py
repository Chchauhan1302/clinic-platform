"""Unit tests for the optional-cardiac-field estimation in ml_service.

These don't touch the model — they verify the heuristic that replaced the old
'assume normal' behaviour, so a high-risk profile is no longer masked.
"""
from app.services.ml_service import _risk_score, _impute_optional


def _profile(**over):
    base = dict(age=50, sex=1, cp=4, trestbps=120, chol=190, fbs=0, thalach=160,
                family_history=0, smoking_status=0, bmi=24, physical_activity=4, stress_level=4)
    base.update(over)
    return base


def test_risk_score_orders_severe_above_healthy():
    healthy = _profile(age=30, cp=4, trestbps=110, chol=170, thalach=185, physical_activity=6)
    severe = _profile(age=68, cp=1, trestbps=185, chol=305, fbs=1, thalach=105,
                      family_history=1, smoking_status=22, bmi=33, physical_activity=0, stress_level=9)
    assert _risk_score(severe) > 0.6
    assert _risk_score(healthy) < 0.2
    assert _risk_score(severe) > _risk_score(healthy)


def test_impute_fills_missing_optional_fields_by_risk():
    nones = dict(restecg=None, exang=None, oldpeak=None, slope=None, ca=None, thal=None)

    severe = _profile(age=68, cp=1, trestbps=185, chol=305, fbs=1, thalach=105,
                      family_history=1, smoking_status=22, bmi=33, physical_activity=0,
                      stress_level=9, **nones)
    out = _impute_optional(severe)
    assert out["ca"] >= 2
    assert out["thal"] == 6           # fixed defect
    assert out["exang"] == 1
    assert out["oldpeak"] > 1.5

    healthy = _profile(age=30, cp=4, trestbps=110, chol=170, thalach=185,
                       physical_activity=6, **nones)
    out2 = _impute_optional(healthy)
    assert out2["ca"] == 0
    assert out2["thal"] == 3          # normal
    assert out2["exang"] == 0


def test_impute_preserves_clinician_supplied_values():
    given = _profile(restecg=2, exang=1, oldpeak=3.1, slope=3, ca=4, thal=7)
    out = _impute_optional(given)
    assert (out["restecg"], out["exang"], out["oldpeak"], out["slope"], out["ca"], out["thal"]) == \
           (2, 1, 3.1, 3, 4, 7)
