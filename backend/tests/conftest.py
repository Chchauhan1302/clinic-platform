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


# Valid 21-feature checkup payload
SAMPLE_CHECKUP = {
    "age": 55, "sex": 1, "cp": 3, "trestbps": 145, "chol": 233, "fbs": 1,
    "restecg": 0, "thalach": 150, "exang": 0, "oldpeak": 2.3, "slope": 3,
    "ca": 0, "thal": 6, "smoking_status": 10, "alcohol_consumption": 3,
    "physical_activity": 2, "diet_quality": 3, "family_history": 1,
    "stress_level": 7, "sleep_hours": 6, "bmi": 28.5
}

MOCK_PREDICTION = {
    "predicted_class": 2, "risk_level": "Moderate Risk",
    "disease_name": "Coronary Artery Disease", "confidence": 72.5,
    "probabilities": {"0": 5.0, "1": 10.0, "2": 72.5, "3": 12.5},
    "recommended_tests": ["Stress Test", "Echocardiogram"],
}
