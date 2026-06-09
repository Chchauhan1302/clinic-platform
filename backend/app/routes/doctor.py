from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies.auth import require_role
from app.models.db_models import Patient, Assessment, User
from app.schemas.patient import PatientOut
from app.services.monitoring import flag_worsening_patients, monitored_patients

router = APIRouter(prefix="/api/doctor", tags=["doctor"])


@router.get("/patients", response_model=list[PatientOut])
def my_patients(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("doctor")),
):
    """A doctor sees ONLY patients assigned to them."""
    return (
        db.query(Patient)
        .filter(Patient.assigned_doctor_id == user.id)
        .order_by(Patient.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/patients/{patient_id}/assessments")
def patient_assessments(
    patient_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("doctor")),
):
    # Enforce ownership: the patient must be assigned to this doctor
    p = db.query(Patient).filter(
        Patient.id == patient_id,
        Patient.assigned_doctor_id == user.id,
    ).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found or not assigned to you")

    rows = (
        db.query(Assessment)
        .filter(Assessment.patient_id == patient_id)
        .order_by(Assessment.created_at.desc())
        .all()
    )
    return [
        {
            "assessment_id": a.id,
            "risk_level": a.risk_level,
            "disease_name": a.disease_name,
            "confidence": a.confidence,
            "predicted_class": a.predicted_class,
            "estimated_fields": a.estimated_fields or [],
            # Provenance was stamped into inputs["_provenance"] at lead conversion.
            # Surface it so the UI can flag proxied/estimated assessments. Plain
            # clinical assessments simply won't have this key (provenance = None).
            "provenance": (a.inputs or {}).get("_provenance"),
            "created_at": a.created_at,
        }
        for a in rows
    ]


@router.get("/monitoring")
def monitoring(
    db: Session = Depends(get_db),
    user: User = Depends(require_role("doctor")),
):
    """This doctor's patients who are under monitoring or trending worse."""
    return {
        "monitored": monitored_patients(db, doctor_id=user.id),   # manually flagged
        "flagged": flag_worsening_patients(db, doctor_id=user.id),  # auto worsening-risk
    }
