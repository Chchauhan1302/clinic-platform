"""What the app does when the database is GONE.

This is a regression suite for a real outage: the production MySQL instance was deleted,
and because schema setup ran at *import* time the process died before it could serve. The
host's edge then accepted connections and held them open with no upstream to answer, so
every request hung forever with zero bytes returned. To a user that is indistinguishable
from a slow app — the checkup button simply said "Analysing…" until the browser gave up.

The contract these tests lock in: an absent database degrades the service, it does not
silence it.
"""
import importlib
from unittest.mock import patch

from sqlalchemy.exc import OperationalError

import app.main as main_module
from app.database import Base, get_db
from app.main import app
from tests.conftest import SAMPLE_PUBLIC_CHECKUP, MOCK_PUBLIC_PREDICTION


def _db_down(*_args, **_kwargs):
    raise OperationalError("SELECT 1", {}, Exception("database unreachable"))


def _broken_get_db():
    raise OperationalError("SELECT 1", {}, Exception("database unreachable"))
    yield  # pragma: no cover — never reached; makes this a generator dependency


def test_import_does_not_require_a_database():
    """THE regression guard. Importing the app must never touch the database.

    If schema setup moves back to module scope, an unreachable DB kills the process at
    boot and the outage presents as an infinite hang rather than an error. Reloading the
    module with a create_all that always fails must still succeed.
    """
    with patch.object(Base.metadata, "create_all", side_effect=_db_down):
        importlib.reload(main_module)  # must not raise
    importlib.reload(main_module)      # restore a clean module for anything importing later


def test_livez_stays_200_when_database_unreachable(client):
    """The platform's health check points at /livez (render.yaml). It MUST stay 2xx through
    a database outage: a health check that fails makes the host stop routing traffic to the
    instance, so nothing answers at all and the outage becomes an infinite hang — the very
    thing we are fixing. Liveness answers 'is the process up', not 'is the DB up'."""
    with patch.object(main_module.engine, "connect", side_effect=_db_down):
        res = client.get("/livez")
    assert res.status_code == 200
    assert res.json()["status"] == "alive"


def test_health_reports_503_when_database_unreachable(client):
    with patch.object(main_module.engine, "connect", side_effect=_db_down):
        res = client.get("/health")
    assert res.status_code == 503
    assert res.json()["database"] == "unreachable"


def test_health_ok_when_database_reachable(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_db_backed_route_fails_fast_with_503(client):
    """A DB-backed route must answer 503 — not 500, and above all not hang. 503 tells the
    caller the infrastructure is absent and the request is worth retrying; 500 would blame
    the request itself."""
    app.dependency_overrides[get_db] = _broken_get_db
    res = client.post("/api/auth/login", json={"email": "admin@t.com", "password": "pass1234"})
    assert res.status_code == 503
    assert "database" in res.json()["detail"].lower()


def test_public_checkup_still_works_without_a_database(client):
    """The public screener touches no table — it runs a model and returns a tier. So even
    with the database gone, the clinic's free front door must keep working."""
    app.dependency_overrides[get_db] = _broken_get_db
    with patch("app.routes.public.ml_service.predict_public", return_value=MOCK_PUBLIC_PREDICTION):
        res = client.post("/api/public/checkup", json=SAMPLE_PUBLIC_CHECKUP)
    assert res.status_code == 200
    assert res.json()["risk_label"] == "Medium risk"
