"""Token lifecycle: refresh flow, type enforcement, and revocation."""


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _login(client, email="asst@t.com", pw="pass1234"):
    return client.post("/api/auth/login", json={"email": email, "password": pw}).json()


def test_login_returns_both_tokens(client, assistant_token, db):
    data = _login(client)
    assert "access_token" in data and "refresh_token" in data


def test_refresh_returns_new_access_token(client, assistant_token):
    data = _login(client)
    res = client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert res.status_code == 200
    new_access = res.json()["access_token"]
    assert client.get("/api/patients/search?name=x", headers=_auth(new_access)).status_code == 200


def test_refresh_token_cannot_be_used_as_access_token(client, assistant_token):
    data = _login(client)
    res = client.get("/api/patients/search?name=x", headers=_auth(data["refresh_token"]))
    assert res.status_code == 401


def test_access_token_cannot_be_used_to_refresh(client, assistant_token):
    data = _login(client)
    res = client.post("/api/auth/refresh", json={"refresh_token": data["access_token"]})
    assert res.status_code == 401


def test_admin_revoke_invalidates_existing_tokens(client, db, admin_token):
    from tests.conftest import _make_user
    _make_user(db, "victim@t.com", "assistant")
    data = _login(client, "victim@t.com")
    access = data["access_token"]
    assert client.get("/api/patients/search?name=x", headers=_auth(access)).status_code == 200

    from app.models.db_models import User
    vid = db.query(User).filter(User.email == "victim@t.com").first().id
    rev = client.post(f"/api/admin/users/{vid}/revoke-sessions", headers=_auth(admin_token))
    assert rev.status_code == 200

    assert client.get("/api/patients/search?name=x", headers=_auth(access)).status_code == 401
    r = client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r.status_code == 401


def test_revoke_requires_admin(client, assistant_token, db):
    from app.models.db_models import User
    aid = db.query(User).filter(User.role == "assistant").first().id
    res = client.post(f"/api/admin/users/{aid}/revoke-sessions", headers=_auth(assistant_token))
    assert res.status_code == 403
