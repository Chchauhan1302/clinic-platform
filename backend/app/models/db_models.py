import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Boolean, DateTime, Float, Integer, Text, ForeignKey, JSON, func
)
from sqlalchemy.orm import relationship
from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    """Staff accounts: assistant, doctor, admin. Public users are NOT here."""
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)   # "assistant" | "doctor" | "admin"
    is_active = Column(Boolean, default=True)
    token_version = Column(Integer, default=0, nullable=False)  # bump to revoke all tokens
    created_at = Column(DateTime, server_default=func.now())

    patients = relationship("Patient", back_populates="assigned_doctor")


class Patient(Base):
    """A registered clinic patient (created by staff via forms only)."""
    __tablename__ = "patients"

    id = Column(String(36), primary_key=True, default=_uuid)
    full_name = Column(String(255), nullable=False, index=True)
    age = Column(Integer)
    sex = Column(Integer)                 # 1=male, 0=female (matches model encoding)
    phone = Column(String(30))
    email = Column(String(255))

    # Operational fields (assistant-managed via forms)
    room_number = Column(String(20))      # e.g. "ICU-3", "204"
    admission_status = Column(String(20), default="outpatient")
    # allowed: "outpatient" | "admitted" | "discharged" | "deceased"
    admitted_at = Column(DateTime, nullable=True)
    discharged_at = Column(DateTime, nullable=True)

    # Assignment (admin sets this)
    assigned_doctor_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    assigned_doctor = relationship("User", back_populates="patients")

    # Manual monitoring flag — admin/assistant can "shift" a serious-condition
    # patient into the Monitoring section, independent of the automatic
    # worsening-risk detection in services/monitoring.py.
    is_monitored = Column(Boolean, default=False, nullable=False, index=True)
    monitored_reason = Column(Text, nullable=True)
    monitored_at = Column(DateTime, nullable=True)

    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    version = Column(Integer, default=0, nullable=False)  # optimistic-lock counter

    assessments = relationship("Assessment", back_populates="patient", cascade="all, delete-orphan")


class Assessment(Base):
    """A heart-disease risk assessment for a registered patient."""
    __tablename__ = "assessments"

    id = Column(String(36), primary_key=True, default=_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)

    inputs = Column(JSON, nullable=False)        # the 21 feature values keyed by name
    predicted_class = Column(Integer)            # 0..3
    risk_level = Column(String(50))
    disease_name = Column(String(100))
    confidence = Column(Float)
    probabilities = Column(JSON)                 # {"0": .., "1": .., "2": .., "3": ..}
    recommended_tests = Column(JSON)
    estimated_fields = Column(JSON)              # cardiac fields that were imputed, not measured

    created_by = Column(String(36), ForeignKey("users.id"), nullable=True)  # staff who ran it
    created_at = Column(DateTime, server_default=func.now())

    patient = relationship("Patient", back_populates="assessments")


class Lead(Base):
    """
    Anonymous public self-checkup result, saved ONLY with explicit consent,
    so staff can follow up on concerning results. Kept SEPARATE from patients —
    a lead becomes a patient only when staff onboard them via a form.
    """
    __tablename__ = "leads"

    id = Column(String(36), primary_key=True, default=_uuid)

    # Optional contact info the user consented to leave
    contact_name = Column(String(255), nullable=True)
    contact_phone = Column(String(30), nullable=True)
    contact_email = Column(String(255), nullable=True)
    consented = Column(Boolean, default=False, nullable=False)

    # The checkup result (no link to any patient record)
    predicted_class = Column(Integer)
    risk_level = Column(String(50))
    disease_name = Column(String(100))
    confidence = Column(Float)
    inputs = Column(JSON)

    followed_up = Column(Boolean, default=False)   # staff toggle
    # Set when an assistant/admin onboards this lead — traces which patient it became.
    converted_patient_id = Column(String(36), ForeignKey("patients.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class AuditLog(Base):
    """Immutable record of who accessed or modified patient-identifiable data.

    Stores METADATA only — never patient names, contact details, or assessment
    inputs — so the audit trail does not become a second store of PII. Each row
    answers: who (actor), what (action), which record (target), when, from where.
    """
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    actor_role = Column(String(20), nullable=True)   # snapshot of role at action time
    action = Column(String(50), nullable=False, index=True)  # e.g. "patient.view"
    target_type = Column(String(30), nullable=True)  # "patient" | "assessment" | "lead" | "user"
    target_id = Column(String(36), nullable=True, index=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), index=True)
