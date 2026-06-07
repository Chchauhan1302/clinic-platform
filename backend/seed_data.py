"""Seed realistic demo data: staff, patients across doctors, and several
assessments per patient over time (some trending worse, so the monitoring
views light up). Idempotent — re-running won't duplicate.

Run inside the backend container (needs the model + MySQL):
    docker compose exec backend python seed_data.py
"""
import random
from datetime import datetime, timedelta

from app.database import SessionLocal, engine, Base
from app.models.db_models import User, Patient, Assessment
from app.core.security import hash_password
from app.services import ml_service

Base.metadata.create_all(bind=engine)
random.seed(42)

# Three risk archetypes; cardiac fields left None so imputation estimates them.
_OPTIONAL = {"restecg": None, "exang": None, "oldpeak": None, "slope": None, "ca": None, "thal": None}
LEVELS = {
    "low":  dict(age=34, cp=4, trestbps=116, chol=178, fbs=0, thalach=178, smoking_status=0,
                 alcohol_consumption=2, physical_activity=5, diet_quality=5, family_history=0,
                 stress_level=2, sleep_hours=8, bmi=22),
    "mid":  dict(age=54, cp=2, trestbps=142, chol=242, fbs=0, thalach=138, smoking_status=6,
                 alcohol_consumption=9, physical_activity=2, diet_quality=3, family_history=1,
                 stress_level=6, sleep_hours=6, bmi=28),
    "high": dict(age=67, cp=1, trestbps=182, chol=305, fbs=1, thalach=108, smoking_status=22,
                 alcohol_consumption=16, physical_activity=0, diet_quality=1, family_history=1,
                 stress_level=9, sleep_hours=5, bmi=33),
}

DOCTORS = [
    ("dr.rao@clinic.com", "Dr. Meera Rao"),
    ("dr.khan@clinic.com", "Dr. Imran Khan"),
    ("dr.fernandes@clinic.com", "Dr. Lucy Fernandes"),
]
ASSISTANT = ("asst.priya@clinic.com", "Priya Nair")

# name, sex (1=M/0=F), doctor index (or None = unassigned), room, status, trajectory
PATIENTS = [
    ("Aarav Sharma",   1, 0, "204",   "admitted",    ["low"]),
    ("Diya Patel",     0, 0, None,    "outpatient",  ["mid", "mid"]),
    ("Vivaan Reddy",   1, 0, "ICU-3", "admitted",    ["low", "mid"]),     # worsening
    ("Ananya Iyer",    0, 1, "112",   "admitted",    ["mid", "high"]),    # worsening
    ("Aditya Nair",    1, 1, None,    "outpatient",  ["high", "high"]),
    ("Saanvi Gupta",   0, 1, None,    "outpatient",  ["low"]),
    ("Reyansh Singh",  1, 2, "ICU-1", "admitted",    ["mid", "high"]),    # worsening
    ("Ishani Rao",     0, 2, "308",   "admitted",    ["low", "low", "mid"]),  # worsening
    ("Kabir Mehta",    1, 2, None,    "outpatient",  ["high"]),
    ("Myra Joshi",     0, 0, None,    "outpatient",  ["mid"]),
    ("Arjun Verma",    1, 1, "215",   "admitted",    ["low", "high"]),    # worsening
    ("Aadhya Bose",    0, 2, None,    "outpatient",  ["mid", "mid", "mid"]),
    ("Vihaan Das",     1, 0, "119",   "admitted",    ["high", "mid"]),    # improving
    ("Anvi Kulkarni",  0, 1, None,    "discharged",  ["low"]),
    ("Krish Malhotra", 1, None, None, "outpatient",  ["mid", "high"]),    # worsening, unassigned
]


def get_or_create_user(db, email, full_name, role):
    u = db.query(User).filter(User.email == email).first()
    if not u:
        u = User(email=email, full_name=full_name, password_hash=hash_password("demo12345"), role=role)
        db.add(u)
        db.flush()
    return u


def main():
    db = SessionLocal()
    try:
        if db.query(Patient).filter(Patient.full_name == "Aarav Sharma").first():
            print("Demo data already present — nothing to do.")
            return

        doctors = [get_or_create_user(db, e, n, "doctor") for e, n in DOCTORS]
        assistant = get_or_create_user(db, *ASSISTANT, "assistant")
        db.flush()

        now = datetime.utcnow()
        n_patients = n_assess = 0

        n_monitored = 0
        for name, sex, didx, room, status, traj in PATIENTS:
            base = LEVELS[traj[0]]
            # Manually monitor admitted patients whose risk ends "high" — gives File 2
            # and the Monitoring section some serious-condition cases to surface.
            monitored = traj[-1] == "high" and status == "admitted"
            patient = Patient(
                full_name=name, age=base["age"], sex=sex,
                phone=f"9{random.randint(100000000, 999999999)}",
                room_number=room, admission_status=status,
                admitted_at=now - timedelta(days=random.randint(2, 60)) if status == "admitted" else None,
                assigned_doctor_id=doctors[didx].id if didx is not None else None,
                is_monitored=monitored,
                monitored_reason="High-risk inpatient — close observation" if monitored else None,
                monitored_at=now - timedelta(days=random.randint(1, 10)) if monitored else None,
            )
            db.add(patient)
            db.flush()
            n_patients += 1
            n_monitored += int(monitored)

            steps = len(traj)
            for i, level in enumerate(traj):
                inputs = {**LEVELS[level], "sex": sex, **_OPTIONAL}
                result = ml_service.predict(inputs)
                created = now - timedelta(days=(steps - 1 - i) * 21 + random.randint(0, 5))
                db.add(Assessment(
                    patient_id=patient.id, inputs=inputs,
                    predicted_class=result["predicted_class"], risk_level=result["risk_level"],
                    disease_name=result["disease_name"], confidence=result["confidence"],
                    probabilities=result["probabilities"], recommended_tests=result["recommended_tests"],
                    estimated_fields=result.get("estimated_fields", []),
                    created_by=assistant.id, created_at=created,
                ))
                n_assess += 1

        db.commit()
        print(f"Seeded {len(doctors)} doctors, 1 assistant, {n_patients} patients "
              f"({n_monitored} under monitoring), {n_assess} assessments.")
        print("Demo staff password for all seeded accounts: demo12345")
    finally:
        db.close()


if __name__ == "__main__":
    main()
