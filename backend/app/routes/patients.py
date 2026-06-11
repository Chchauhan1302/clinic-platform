from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from datetime import datetime
from app.database import get_db
from app.dependencies.auth import require_role, get_current_user
from app.models.db_models import Patient, Assessment, User
from app.schemas.patient import PatientCreate, PatientUpdate, PatientOut, MonitorRequest
from app.schemas.checkup import CheckupRequest
from app.services import ml_service
from app.services.audit import record_audit

router = APIRouter(prefix="/api/patients", tags=["patients"])

# ---- Create / search / read (assistant + admin) ----


@router.post("", response_model=PatientOut)
def create_patient(
    body: PatientCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    patient = Patient(**body.model_dump())
    db.add(patient)
    db.commit()
    db.refresh(patient)
    record_audit(db, user, "patient.create", "patient", patient.id, request)
    return patient


@router.get("/search", response_model=list[PatientOut])
def search_patients(
    request: Request,
    name: str = "",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    """Search patients by name (assistant relays details to doctors/relatives)."""
    q = db.query(Patient)
    if name:
        q = q.filter(Patient.full_name.like(f"%{name}%"))
    results = q.order_by(Patient.created_at.desc()).offset(offset).limit(limit).all()
    record_audit(db, user, "patient.search", "patient", None, request)
    return results


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(
    patient_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    record_audit(db, user, "patient.view", "patient", p.id, request)
    return p


# ---- Update / discharge / status (assistant + admin) ----


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: str,
    body: PatientUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")

    data = body.model_dump(exclude_unset=True)

    # Maintain admission timestamps automatically
    new_status = data.get("admission_status")
    if new_status == "admitted" and p.admission_status != "admitted":
        p.admitted_at = datetime.utcnow()
    if new_status in ("discharged", "deceased") and p.admission_status not in ("discharged", "deceased"):
        p.discharged_at = datetime.utcnow()

    # Optimistic locking: if the client sent the version it read, reject the write
    # when the row has changed since (someone else edited it first). Detects the
    # lost-update problem instead of silently overwriting. If no version is sent,
    # fall back to last-write-wins for backward compatibility.
    expected = data.pop("version", None)
    if expected is not None and (p.version or 0) != expected:
        raise HTTPException(
            status_code=409,
            detail="This patient was changed by someone else. Reload and try again.",
        )

    for k, v in data.items():
        setattr(p, k, v)
    p.version = (p.version or 0) + 1

    db.commit()
    db.refresh(p)
    record_audit(db, user, "patient.update", "patient", p.id, request)
    return p


# ---- Shift a patient in/out of the Monitoring section (assistant + admin) ----


@router.post("/{patient_id}/monitor", response_model=PatientOut)
def set_monitoring(
    patient_id: str,
    body: MonitorRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    """Flag (or unflag) a serious-condition patient so they surface in the
    clinic-wide Monitoring section. Clearing the flag also clears the reason."""
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")

    p.is_monitored = body.monitored
    if body.monitored:
        p.monitored_reason = body.reason
        p.monitored_at = datetime.utcnow()
    else:
        p.monitored_reason = None
        p.monitored_at = None

    db.commit()
    db.refresh(p)
    record_audit(db, user, "patient.monitor", "patient", p.id, request)
    return p


# ---- Run an assessment for a registered patient (assistant + admin) ----


@router.post("/{patient_id}/assess")
def assess_patient(
    patient_id: str,
    body: CheckupRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")

    inputs = body.model_dump()
    result = ml_service.predict(inputs)

    assessment = Assessment(
        patient_id=patient_id,
        inputs=inputs,
        predicted_class=result["predicted_class"],
        risk_level=result["risk_level"],
        disease_name=result["disease_name"],
        confidence=result["confidence"],
        probabilities=result["probabilities"],
        recommended_tests=result["recommended_tests"],
        estimated_fields=result.get("estimated_fields", []),
        created_by=user.id,
    )
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    record_audit(db, user, "assessment.create", "assessment", assessment.id, request)
    return {"assessment_id": assessment.id, **result}
