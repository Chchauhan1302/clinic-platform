import os
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")  # must be set before app import

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from unittest.mock import patch

from app.main import app
from app.database import Base, get_db
from app.models.db_models import User
from app.core.security import hash_password

# Use SQLite for tests (no MySQL needed in CI). JSON columns work on SQLite too.
TEST_DB = "sqlite:///./test_clinic.db"
engine = create_engine(TEST_DB, connect_args={"check_same_thread": False})
TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    s = TestSession()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture()
def client(db):
    def override():
        try:
            yield db
        finally:
            pass
    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


def _make_user(db, email, role):
    u = User(email=email, full_name=f"{role} user",
             password_hash=hash_password("pass1234"), role=role)
    db.add(u); db.commit(); db.refresh(u)
    return u


@pytest.fixture()
def admin_token(client, db):
    _make_user(db, "admin@t.com", "admin")
    return client.post("/api/auth/login", json={"email": "admin@t.com", "password": "pass1234"}).json()["access_token"]


@pytest.fixture()
def assistant_token(client, db):
    _make_user(db, "asst@t.com", "assistant")
    return client.post("/api/auth/login", json={"email": "asst@t.com", "password": "pass1234"}).json()["access_token"]


@pytest.fixture()
def doctor_user(client, db):
    return _make_user(db, "doc@t.com", "doctor")


@pytest.fixture()
def doctor_token(client, doctor_user):
    return client.post("/api/auth/login", json={"email": "doc@t.com", "password": "pass1234"}).json()["access_token"]


# Valid 21-feature checkup payload — used by staff assessment tests
SAMPLE_CHECKUP = {
    "age": 55, "sex": 1, "cp": 3, "trestbps": 145, "chol": 233, "fbs": 1,
    "restecg": 0, "thalach": 150, "exang": 0, "oldpeak": 2.3, "slope": 3,
    "ca": 0, "thal": 6, "smoking_status": 10, "alcohol_consumption": 3,
    "physical_activity": 2, "diet_quality": 3, "family_history": 1,
    "stress_level": 7, "sleep_hours": 6, "bmi": 28.5
}

# New 11-field public format matching PublicCheckupRequest (for public checkup + lead tests)
SAMPLE_PUBLIC_CHECKUP = {
    "age": 55.0, "sex": 1,
    "height_cm": 175.0, "weight_kg": 85.0,
    "systolic_bp": 145.0, "diastolic_bp": 90.0,
    "cholesterol_band": 2, "glucose_band": 1,
    "smoker": 1, "alcohol": 0, "physically_active": 0,
}

# Clinical model mock (predict()) — used by staff assessment + lead conversion tests
MOCK_PREDICTION = {
    "predicted_class": 2, "risk_level": "Moderate Risk",
    "disease_name": "Coronary Artery Disease", "confidence": 72.5,
    "probabilities": {"0": 5.0, "1": 10.0, "2": 72.5, "3": 12.5},
    "recommended_tests": ["Stress Test", "Echocardiogram"],
    "estimated_fields": [],
}

# Public model mock (predict_public()) — used by public checkup tests
MOCK_PUBLIC_PREDICTION = {
    "risk_tier": 1, "risk_label": "Medium risk",
    "risk_probability": 0.42, "borderline": False,
    "recommended_action": "Consider scheduling a checkup with your GP.",
    "estimated_fields": [],
}
