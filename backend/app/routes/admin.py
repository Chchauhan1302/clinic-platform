from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies.auth import require_role
from app.models.db_models import User, Patient, Lead, Assessment, AuditLog
from app.schemas.auth import CreateStaffRequest
from app.schemas.patient import PatientOut
from app.schemas.lead import LeadOut
from app.core.security import hash_password
from app.services.monitoring import flag_worsening_patients, monitored_patients

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/staff")
def create_staff(
    body: CreateStaffRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    if body.role not in ("assistant", "doctor", "admin"):
        raise HTTPException(status_code=400, detail="Invalid role")
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    staff = User(
        email=body.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(staff)
    db.commit()
    db.refresh(staff)
    return {"id": staff.id, "email": staff.email, "role": staff.role}


@router.get("/staff")
def list_staff(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """All staff accounts with their roles (admin / doctor / assistant)."""
    users = db.query(User).order_by(User.role, User.full_name).all()
    return [
        {"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role, "is_active": u.is_active}
        for u in users
    ]


@router.get("/staff/{staff_id}")
def staff_detail(
    staff_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Full profile for one staff member. For doctors, includes the patients
    assigned to them; everyone gets a count of assessments they have run."""
    u = db.query(User).filter(User.id == staff_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Staff member not found")

    assessments_run = db.query(Assessment).filter(Assessment.created_by == staff_id).count()

    data = {
        "id": u.id,
        "full_name": u.full_name,
        "email": u.email,
        "role": u.role,
        "is_active": u.is_active,
        "created_at": u.created_at,
        "assessments_run": assessments_run,
        "patients": [],
    }

    if u.role == "doctor":
        patients = (
            db.query(Patient)
            .filter(Patient.assigned_doctor_id == staff_id)
            .order_by(Patient.created_at.desc())
            .all()
        )
        data["patients"] = [
            {
                "id": p.id,
                "full_name": p.full_name,
                "admission_status": p.admission_status,
                "room_number": p.room_number,
                "is_monitored": p.is_monitored,
            }
            for p in patients
        ]
    return data


@router.get("/doctors")
def list_doctors(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    docs = db.query(User).filter(User.role == "doctor", User.is_active == True).all()
    return [{"id": d.id, "full_name": d.full_name, "email": d.email} for d in docs]


@router.post("/patients/{patient_id}/assign")
def assign_patient(
    patient_id: str,
    doctor_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    doctor = db.query(User).filter(User.id == doctor_id, User.role == "doctor").first()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")
    patient.assigned_doctor_id = doctor_id
    db.commit()
    return {"patient_id": patient_id, "assigned_doctor_id": doctor_id}


@router.get("/patients", response_model=list[PatientOut])
def all_patients(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    return db.query(Patient).order_by(Patient.created_at.desc()).offset(offset).limit(limit).all()


@router.get("/leads", response_model=list[LeadOut])
def all_leads(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    return db.query(Lead).order_by(Lead.created_at.desc()).offset(offset).limit(limit).all()


@router.get("/monitoring")
def monitoring_all(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    return {
        "monitored": monitored_patients(db, doctor_id=None),   # manually flagged
        "flagged": flag_worsening_patients(db, doctor_id=None),  # auto worsening-risk
    }


@router.get("/audit")
def list_audit(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    target_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
):
    """Recent audit entries (admin only). Optionally filter by target_id to answer
    'who accessed patient X?'. Returns metadata only — no patient PII."""
    q = db.query(AuditLog)
    if target_id:
        q = q.filter(AuditLog.target_id == target_id)
    rows = q.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()
    return [
        {
            "id": r.id,
            "actor_id": r.actor_id,
            "actor_role": r.actor_role,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "ip_address": r.ip_address,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/users/{user_id}/revoke-sessions")
def revoke_sessions(
    user_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Force-logout a user everywhere by bumping their token_version. All access
    and refresh tokens issued before this call become invalid immediately."""
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.token_version = (target.token_version or 0) + 1
    db.commit()
    return {"user_id": target.id, "token_version": target.token_version,
            "detail": "All sessions revoked"}
