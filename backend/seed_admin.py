"""Run once to create the first admin: python seed_admin.py

For production, set ADMIN_EMAIL / ADMIN_PASSWORD in the environment so the
default demo credentials never reach a deployed database. There is no
change-password endpoint yet, so the seeded password is the password.
"""
import os
from app.database import SessionLocal, engine, Base
from app.models.db_models import User
from app.core.security import hash_password

Base.metadata.create_all(bind=engine)
db = SessionLocal()

# Note: the email must use a real TLD — email-validator (via EmailStr on the
# login/staff schemas) rejects reserved domains like .local / .example.
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@clinic.com")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin12345")

if not db.query(User).filter(User.email == ADMIN_EMAIL).first():
    db.add(User(
        email=ADMIN_EMAIL,
        full_name="Clinic Admin",
        password_hash=hash_password(ADMIN_PASSWORD),
        role="admin",
    ))
    db.commit()
    shown = ADMIN_PASSWORD if ADMIN_PASSWORD == "admin12345" else "(from ADMIN_PASSWORD env)"
    print(f"Created {ADMIN_EMAIL} / {shown}" + (" — CHANGE THIS PASSWORD" if shown == "admin12345" else ""))
else:
    print("Admin already exists")
db.close()
