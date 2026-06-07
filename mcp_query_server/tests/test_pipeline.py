from unittest.mock import patch, MagicMock
from app.pipeline import generate_validated_sql


def _mock_llm_returning(sql: str):
    m = MagicMock()
    m.invoke.return_value = MagicMock(content=sql)
    return m


def test_pipeline_accepts_valid_sql():
    good = "SELECT patients.full_name, patients.room_number FROM patients LIMIT 10"
    with patch("app.pipeline._llm", return_value=_mock_llm_returning(good)):
        state = generate_validated_sql("list patient names and rooms", "doctor")
    assert state["valid"] is True
    assert state["error"] is None


def test_pipeline_rejects_write():
    bad = "DELETE FROM patients"
    with patch("app.pipeline._llm", return_value=_mock_llm_returning(bad)):
        state = generate_validated_sql("delete all patients", "admin")
    assert state["valid"] is False
    assert "guard" in (state["error"] or "").lower()


def test_pipeline_strips_code_fences():
    fenced = "```sql\nSELECT patients.id FROM patients\n```"
    with patch("app.pipeline._llm", return_value=_mock_llm_returning(fenced)):
        state = generate_validated_sql("ids", "admin")
    assert state["sql"] == "SELECT patients.id FROM patients"


def test_pipeline_rejects_leads_query():
    bad = "SELECT leads.contact_phone FROM leads"
    with patch("app.pipeline._llm", return_value=_mock_llm_returning(bad)):
        state = generate_validated_sql("show me all lead phone numbers", "admin")
    assert state["valid"] is False


def test_auth_rejects_assistant(client, assistant_headers):
    res = client.post("/mcp/call", json={"question": "x"}, headers=assistant_headers)
    assert res.status_code == 403


def test_auth_rejects_no_token(client):
    res = client.post("/mcp/call", json={"question": "x"})
    assert res.status_code == 401


def test_health_open(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
