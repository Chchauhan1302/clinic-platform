from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies.auth import require_role
from app.models.db_models import Lead, Patient, Assessment, User
from app.schemas.lead import LeadOut
from app.services import ml_service

router = APIRouter(prefix="/api/leads", tags=["leads"])


@router.get("", response_model=list[LeadOut])
def list_leads(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    """Public self-checkup leads, for staff follow-up (assistant + admin)."""
    return db.query(Lead).order_by(Lead.created_at.desc()).offset(offset).limit(limit).all()


@router.post("/{lead_id}/convert")
def convert_lead(
    lead_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    """Onboard a consented lead as a real patient (assistant + admin).

    Copies the contact details, fills age/sex from the checkup the lead ran, and
    preserves that checkup as the new patient's first assessment. Marks the lead
    as followed up so it isn't converted twice.
    """
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    if lead.followed_up:
        raise HTTPException(status_code=400, detail="Lead has already been converted")

    inputs = lead.inputs or {}
    patient = Patient(
        full_name=lead.contact_name or "Unnamed (from lead)",
        age=int(inputs["age"]) if inputs.get("age") is not None else None,
        sex=int(inputs["sex"]) if inputs.get("sex") is not None else None,
        phone=lead.contact_phone,
        email=lead.contact_email,
        admission_status="outpatient",
        notes="Onboarded from a public self-checkup lead.",
    )
    db.add(patient)
    db.flush()  # assign patient.id before creating the assessment

    # Preserve the lead's checkup as the patient's first assessment.
    try:
        if inputs:
            result = ml_service.predict(inputs)
            db.add(Assessment(
                patient_id=patient.id,
                inputs=inputs,
                predicted_class=result["predicted_class"],
                risk_level=result["risk_level"],
                disease_name=result["disease_name"],
                confidence=result["confidence"],
                probabilities=result["probabilities"],
                recommended_tests=result["recommended_tests"],
                estimated_fields=result.get("estimated_fields", []),
                created_by=user.id,
            ))
    except Exception:
        pass  # conversion should succeed even if the assessment can't be recomputed

    lead.followed_up = True
    lead.converted_patient_id = patient.id
    db.commit()
    db.refresh(patient)
    return {"patient_id": patient.id, "full_name": patient.full_name}
