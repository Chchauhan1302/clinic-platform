from pydantic import BaseModel, Field
from typing import Optional


class CheckupRequest(BaseModel):
    """The 21 features, validated to the same ranges as the original CLI.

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
    estimated_fields: list[str] = []   # cardiac fields estimated from the other answers
    department_contact: DepartmentContact
    advice: str   # short message; stronger wording if risk is high
