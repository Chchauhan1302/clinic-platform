from pydantic import BaseModel, Field
from typing import Optional


# ── Clinical model (staff use) ───────────────────────────────────────────────

class CheckupRequest(BaseModel):
    """The 21 features for the clinical staff assessment.

    The six cardiac fields (restecg, exang, oldpeak, slope, ca, thal) require an
    ECG/angiogram and are OPTIONAL. When omitted (None), ml_service estimates them
    from the other fields — assuming 'normal' would mask genuine risk.
    """
    age: float = Field(..., ge=1, le=120)
    sex: int = Field(..., ge=0, le=1)
    cp: int = Field(..., ge=1, le=4)
    trestbps: float = Field(..., ge=50, le=250)
    chol: float = Field(..., ge=50, le=700)
    fbs: int = Field(..., ge=0, le=1)
    restecg: Optional[int] = Field(None, ge=0, le=2)
    thalach: float = Field(..., ge=40, le=250)
    exang: Optional[int] = Field(None, ge=0, le=1)
    oldpeak: Optional[float] = Field(None, ge=0.0, le=10.0)
    slope: Optional[int] = Field(None, ge=1, le=3)
    ca: Optional[int] = Field(None, ge=0, le=4)
    thal: Optional[int] = Field(None)          # 3, 6, or 7
    smoking_status: float = Field(..., ge=0)
    alcohol_consumption: float = Field(..., ge=0)
    physical_activity: float = Field(..., ge=0)
    diet_quality: int = Field(..., ge=1, le=5)
    family_history: int = Field(..., ge=0, le=1)
    stress_level: int = Field(..., ge=1, le=10)
    sleep_hours: float = Field(..., ge=0, le=24)
    bmi: float = Field(..., ge=10, le=80)


class DepartmentContact(BaseModel):
    name: str
    phone: str
    emergency: str
    email: str
    address: str


class CheckupResult(BaseModel):
    predicted_class: int
    risk_level: str
    disease_name: str
    confidence: float
    probabilities: dict
    recommended_tests: list[str]
    estimated_fields: list[str] = []
    department_contact: DepartmentContact
    advice: str


# ── Public risk-tier model (anonymous self-checkup) ──────────────────────────

class PublicCheckupRequest(BaseModel):
    """10 objective, non-invasive inputs for the public cardiovascular risk screener.

    Height and weight are collected separately; the backend derives BMI from them
    so the user doesn't need to calculate it.
    """
    age: float = Field(..., ge=1, le=120)
    sex: int = Field(..., ge=0, le=1)
    height_cm: float = Field(..., ge=100, le=250)
    weight_kg: float = Field(..., ge=20, le=300)
    systolic_bp: float = Field(..., ge=60, le=250,
                               description="Systolic (top) blood pressure in mmHg")
    diastolic_bp: float = Field(..., ge=40, le=200,
                                description="Diastolic (bottom) blood pressure in mmHg")
    cholesterol_band: int = Field(..., ge=1, le=3,
                                  description="1=normal, 2=above normal, 3=well above normal")
    glucose_band: int = Field(..., ge=1, le=3,
                              description="Blood glucose: 1=normal, 2=above normal, 3=well above")
    smoker: int = Field(..., ge=0, le=1)
    alcohol: int = Field(..., ge=0, le=1)
    physically_active: int = Field(..., ge=0, le=1)


class PublicCheckupResult(BaseModel):
    """Tier-based result from the public cardiovascular risk screener.

    Returns Low / Medium / High risk rather than a disease subtype —
    a population risk estimate, not a clinical diagnosis.
    """
    risk_tier: int            # 0=Low, 1=Medium, 2=High
    risk_label: str           # "Low risk" / "Medium risk" / "High risk"
    risk_probability: float   # calibrated P(cardiovascular disease)
    borderline: bool = False  # True when the probability sits near a tier cut-point
    recommended_action: str
    department_contact: DepartmentContact
    advice: str               # route-generated contextual message
