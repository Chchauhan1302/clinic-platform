"""
Monitoring widget logic: flag patients whose LATEST assessment risk is higher
than their PREVIOUS assessment (risk trending worse). Read-only, no AI.
"""
from sqlalchemy.orm import Session
from app.models.db_models import Patient, Assessment


def flag_worsening_patients(db: Session, doctor_id: str | None = None) -> list[dict]:
    """
    Returns patients whose predicted_class increased between their last two
    assessments. If doctor_id is given, scope to that doctor's patients only.
    """
    q = db.query(Patient)
    if doctor_id:
        q = q.filter(Patient.assigned_doctor_id == doctor_id)

    flagged = []
    for patient in q.all():
        assessments = (
            db.query(Assessment)
            .filter(Assessment.patient_id == patient.id)
            .order_by(Assessment.created_at.desc())
            .limit(2)
            .all()
        )
        if len(assessments) < 2:
            continue
        latest, previous = assessments[0], assessments[1]
        if latest.predicted_class > previous.predicted_class:
            flagged.append({
                "patient_id": patient.id,
                "full_name": patient.full_name,
                "room_number": patient.room_number,
                "previous_risk": previous.risk_level,
                "latest_risk": latest.risk_level,
                "previous_class": previous.predicted_class,
                "latest_class": latest.predicted_class,
            })
    return flagged


def monitored_patients(db: Session, doctor_id: str | None = None) -> list[dict]:
    """
    Patients that staff have MANUALLY shifted into the Monitoring section
    (is_monitored=True). Each entry carries the reason and that patient's
    most recent risk level. If doctor_id is given, scope to their patients.
    """
    q = db.query(Patient).filter(Patient.is_monitored == True)  # noqa: E712
    if doctor_id:
        q = q.filter(Patient.assigned_doctor_id == doctor_id)

    out = []
    for patient in q.order_by(Patient.monitored_at.desc()).all():
        latest = (
            db.query(Assessment)
            .filter(Assessment.patient_id == patient.id)
            .order_by(Assessment.created_at.desc())
            .first()
        )
        out.append({
            "patient_id": patient.id,
            "full_name": patient.full_name,
            "room_number": patient.room_number,
            "admission_status": patient.admission_status,
            "reason": patient.monitored_reason,
            "monitored_at": patient.monitored_at,
            "latest_risk": latest.risk_level if latest else None,
            "latest_class": latest.predicted_class if latest else None,
        })
    return out
