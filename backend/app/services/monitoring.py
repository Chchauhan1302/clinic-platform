"""
Monitoring widget logic: flag patients whose LATEST assessment risk is higher
than their PREVIOUS assessment (risk trending worse). Read-only, no AI.

Query strategy: avoid the N+1 pattern (one assessment query per patient). Each
function issues a CONSTANT number of queries regardless of patient count — one to
fetch the patients, one to fetch all their relevant assessments — then stitches
them together in Python.
"""
from collections import defaultdict
from sqlalchemy.orm import Session
from app.models.db_models import Patient, Assessment


def flag_worsening_patients(db: Session, doctor_id: str | None = None) -> list[dict]:
    """
    Returns patients whose predicted_class increased between their last two
    assessments. If doctor_id is given, scope to that doctor's patients only.

    Two queries total (not 1-per-patient): fetch patients, then fetch all their
    assessments newest-first in one go, and keep the latest two per patient.
    """
    q = db.query(Patient)
    if doctor_id:
        q = q.filter(Patient.assigned_doctor_id == doctor_id)
    patients = q.all()
    if not patients:
        return []

    patient_by_id = {p.id: p for p in patients}

    # One query for ALL assessments of these patients, newest first.
    rows = (
        db.query(Assessment)
        .filter(Assessment.patient_id.in_(patient_by_id.keys()))
        .order_by(Assessment.patient_id, Assessment.created_at.desc())
        .all()
    )

    # Keep at most the latest two per patient (rows are already newest-first).
    latest_two: dict[str, list[Assessment]] = defaultdict(list)
    for a in rows:
        bucket = latest_two[a.patient_id]
        if len(bucket) < 2:
            bucket.append(a)

    flagged = []
    for pid, assessments in latest_two.items():
        if len(assessments) < 2:
            continue
        latest, previous = assessments[0], assessments[1]
        if latest.predicted_class > previous.predicted_class:
            p = patient_by_id[pid]
            flagged.append({
                "patient_id": p.id,
                "full_name": p.full_name,
                "room_number": p.room_number,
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

    Two queries total (not 1-per-patient): fetch monitored patients, then fetch
    all their assessments newest-first in one go, and keep the latest per patient.
    """
    q = db.query(Patient).filter(Patient.is_monitored == True)  # noqa: E712
    if doctor_id:
        q = q.filter(Patient.assigned_doctor_id == doctor_id)
    patients = q.order_by(Patient.monitored_at.desc()).all()
    if not patients:
        return []

    ids = [p.id for p in patients]

    # One query for ALL assessments of these patients, newest first.
    rows = (
        db.query(Assessment)
        .filter(Assessment.patient_id.in_(ids))
        .order_by(Assessment.patient_id, Assessment.created_at.desc())
        .all()
    )
    latest_by_patient: dict[str, Assessment] = {}
    for a in rows:
        if a.patient_id not in latest_by_patient:  # first seen = newest
            latest_by_patient[a.patient_id] = a

    out = []
    for p in patients:  # preserve monitored_at desc ordering
        latest = latest_by_patient.get(p.id)
        out.append({
            "patient_id": p.id,
            "full_name": p.full_name,
            "room_number": p.room_number,
            "admission_status": p.admission_status,
            "reason": p.monitored_reason,
            "monitored_at": p.monitored_at,
            "latest_risk": latest.risk_level if latest else None,
            "latest_class": latest.predicted_class if latest else None,
        })
    return out
