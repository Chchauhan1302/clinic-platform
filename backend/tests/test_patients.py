from tests.conftest import _make_user


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def test_create_then_get_patient(client, assistant_token):
    created = client.post(
        "/api/patients",
        json={"full_name": "Asha Verma", "age": 60, "sex": 0, "room_number": "204"},
        headers=_auth(assistant_token),
    ).json()
    pid = created["id"]

    got = client.get(f"/api/patients/{pid}", headers=_auth(assistant_token))
    assert got.status_code == 200
    assert got.json()["full_name"] == "Asha Verma"
    assert got.json()["room_number"] == "204"


def test_search_by_name(client, assistant_token):
    client.post("/api/patients", json={"full_name": "Ramesh Kumar"}, headers=_auth(assistant_token))
    client.post("/api/patients", json={"full_name": "Suresh Kumar"}, headers=_auth(assistant_token))
    client.post("/api/patients", json={"full_name": "Anita Singh"}, headers=_auth(assistant_token))

    res = client.get("/api/patients/search?name=Kumar", headers=_auth(assistant_token))
    assert res.status_code == 200
    names = {p["full_name"] for p in res.json()}
    assert names == {"Ramesh Kumar", "Suresh Kumar"}


def test_update_sets_room_and_status(client, assistant_token):
    pid = client.post("/api/patients", json={"full_name": "Mohan Lal"}, headers=_auth(assistant_token)).json()["id"]

    res = client.patch(
        f"/api/patients/{pid}",
        json={"room_number": "ICU-3", "admission_status": "admitted"},
        headers=_auth(assistant_token),
    )
    assert res.status_code == 200
    assert res.json()["room_number"] == "ICU-3"
    assert res.json()["admission_status"] == "admitted"


def test_discharge_flow(client, assistant_token):
    pid = client.post(
        "/api/patients",
        json={"full_name": "Geeta Devi", "admission_status": "admitted"},
        headers=_auth(assistant_token),
    ).json()["id"]

    res = client.patch(
        f"/api/patients/{pid}",
        json={"admission_status": "discharged"},
        headers=_auth(assistant_token),
    )
    assert res.status_code == 200
    assert res.json()["admission_status"] == "discharged"


def test_get_missing_patient_404(client, assistant_token):
    res = client.get("/api/patients/does-not-exist", headers=_auth(assistant_token))
    assert res.status_code == 404


def test_search_respects_pagination_limit(client, assistant_token):
    for i in range(3):
        client.post("/api/patients", json={"full_name": f"Page {i}"}, headers=_auth(assistant_token))
    res = client.get("/api/patients/search?limit=2", headers=_auth(assistant_token))
    assert res.status_code == 200
    assert len(res.json()) == 2


def test_patients_require_auth(client):
    # No token at all → 401/403 from the bearer dependency, never 200
    res = client.get("/api/patients/search")
    assert res.status_code in (401, 403)
