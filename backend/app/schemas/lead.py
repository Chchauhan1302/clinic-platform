from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime


class LeadCreate(BaseModel):
    consented: bool
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[EmailStr] = None
    # Result fields — use tier semantics for new public leads:
    # predicted_class = risk_tier (0/1/2), risk_level = tier label,
    # disease_name = "" (no disease label in tier model), confidence = probability * 100
    predicted_class: int
    risk_level: str
    disease_name: str = ""
    confidence: float = 0.0
    inputs: dict


class LeadOut(BaseModel):
    id: str
    contact_name: Optional[str]
    contact_phone: Optional[str]
    risk_level: str
    disease_name: str
    confidence: float
    followed_up: bool
    converted_patient_id: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
