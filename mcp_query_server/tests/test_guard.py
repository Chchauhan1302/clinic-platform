"""Extends the original sql_guard_test.py cases for the clinic allowlist."""
from app.guard import validate_sql


def test_allows_simple_select():
    ok, _ = validate_sql("SELECT patients.full_name, patients.risk_level FROM patients")
    # risk_level is on assessments, not patients -> should FAIL column check
    assert ok is False


def test_allows_valid_columns():
    ok, reason = validate_sql("SELECT patients.full_name, patients.room_number FROM patients")
    assert ok is True, reason


def test_blocks_select_star():
    ok, _ = validate_sql("SELECT * FROM patients")
    assert ok is False


def test_blocks_delete():
    ok, _ = validate_sql("DELETE FROM patients")
    assert ok is False


def test_blocks_update():
    ok, _ = validate_sql("UPDATE patients SET room_number='9' WHERE id='x'")
    assert ok is False


def test_blocks_disallowed_table():
    ok, _ = validate_sql("SELECT leads.contact_phone FROM leads")
    assert ok is False


def test_blocks_password_hash():
    ok, _ = validate_sql("SELECT users.password_hash FROM users")
    assert ok is False


def test_blocks_multi_statement():
    ok, _ = validate_sql("SELECT patients.id FROM patients; DROP TABLE patients")
    assert ok is False


def test_blocks_comment():
    ok, _ = validate_sql("SELECT patients.id FROM patients -- secret")
    assert ok is False


def test_allows_aggregate_join():
    sql = ("SELECT assessments.risk_level, COUNT(assessments.id) "
           "FROM assessments GROUP BY assessments.risk_level")
    ok, reason = validate_sql(sql)
    assert ok is True, reason


# --- additional clinic-specific hardening cases ---

def test_blocks_into_outfile():
    ok, _ = validate_sql(
        "SELECT patients.full_name FROM patients INTO OUTFILE '/tmp/x.csv'"
    )
    assert ok is False


def test_blocks_leads_table_join():
    ok, _ = validate_sql(
        "SELECT patients.full_name FROM patients JOIN leads"
    )
    assert ok is False


def test_blocks_users_email_column():
    ok, _ = validate_sql("SELECT users.email FROM users")
    assert ok is False


def test_allows_join_doctor_name():
    sql = ("SELECT patients.full_name, users.full_name "
           "FROM patients JOIN users ON patients.assigned_doctor_id = users.id")
    ok, reason = validate_sql(sql)
    assert ok is True, reason


def test_blocks_block_comment():
    ok, _ = validate_sql("SELECT patients.id FROM patients /* sneaky */")
    assert ok is False
