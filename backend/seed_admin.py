"""Run once to create the first admin: python seed_admin.py"""
from app.database import SessionLocal, engine, Base
from app.models.db_models import User
from app.core.security import hash_password

Base.metadata.create_all(bind=engine)
db = SessionLocal()

# Note: the email must use a real TLD — email-validator (via EmailStr on the
# login/staff schemas) rejects reserved domains like .local / .example.
ADMIN_EMAIL = "admin@clinic.com"

if not db.query(User).filter(User.email == ADMIN_EMAIL).first():
    db.add(User(
        email=ADMIN_EMAIL,
        full_name="Clinic Admin",
        password_hash=hash_password("admin12345"),
        role="admin",
    ))
    db.commit()
    print(f"Created {ADMIN_EMAIL} / admin12345 — CHANGE THIS PASSWORD")
else:
    print("Admin already exists")
db.close()
