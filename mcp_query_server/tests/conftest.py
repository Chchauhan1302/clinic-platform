import os

# Config has no default for SECRET_KEY, so set it BEFORE importing the app. This lets the
# whole suite run with no real database and no OpenAI key (rule 10 in the File-2 spec).
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from app.config import settings


@pytest.fixture()
def client():
    # Imported lazily so the env vars above are in place first.
    from app.main import app
    return TestClient(app)


def _token(role: str, user_id: str = "doc-1"):
    return jwt.encode(
        {"role": role, "user_id": user_id, "email": f"{role}@t.com"},
        settings.SECRET_KEY, algorithm=settings.ALGORITHM,
    )


@pytest.fixture()
def doctor_headers():
    return {"Authorization": f"Bearer {_token('doctor', 'doc-1')}"}


@pytest.fixture()
def admin_headers():
    return {"Authorization": f"Bearer {_token('admin', 'adm-1')}"}


@pytest.fixture()
def assistant_headers():
    return {"Authorization": f"Bearer {_token('assistant', 'asst-1')}"}
