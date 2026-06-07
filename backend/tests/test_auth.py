def test_login_success(client, admin_token):
    assert isinstance(admin_token, str) and len(admin_token) > 10


def test_login_bad_password(client, db):
    from tests.conftest import _make_user
    _make_user(db, "x@t.com", "assistant")
    res = client.post("/api/auth/login", json={"email": "x@t.com", "password": "wrong"})
    assert res.status_code == 401


def test_no_public_signup_endpoint(client):
    # signup must NOT exist — staff are created by admin only
    res = client.post("/api/auth/signup", json={})
    assert res.status_code == 404
