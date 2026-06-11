from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class PatientCreate(BaseModel):
    full_name: str
    age: Optional[int] = None
    sex: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    room_number: Optional[str] = None
    admission_status: str = "outpatient"
    notes: Optional[str] = None


class PatientUpdate(BaseModel):
    full_name: Optional[str] = None
    age: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    room_number: Optional[str] = None
    admission_status: Optional[str] = None   # outpatient|admitted|discharged|deceased
    notes: Optional[str] = None
    version: Optional[int] = None   # optimistic-lock token the client last read


class MonitorRequest(BaseModel):
    """Admin/assistant toggles a patient in or out of the Monitoring section."""
    monitored: bool
    reason: Optional[str] = None


class PatientOut(BaseModel):
    id: str
    full_name: str
    age: Optional[int]
    sex: Optional[int]
    phone: Optional[str]
    email: Optional[str]
    room_number: Optional[str]
    admission_status: str
    assigned_doctor_id: Optional[str]
    is_monitored: bool = False
    monitored_reason: Optional[str] = None
    version: int = 0
    created_at: datetime

    class Config:
        from_attributes = True
