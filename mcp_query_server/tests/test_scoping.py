from app.scoping import (
    scope_query_for_doctor,
    scope_query_for_admin,
    doctor_view_names,
)


def test_tables_rewritten_to_views():
    sql = "SELECT patients.full_name FROM patients"
    out = scope_query_for_doctor(sql, "doc-1")
    views = doctor_view_names("doc-1")
    assert views["patients"] in out
    assert " patients" not in f" {out}".replace(views["patients"], "")


def test_assessments_rewritten():
    sql = "SELECT assessments.risk_level FROM assessments"
    out = scope_query_for_doctor(sql, "doc-1")
    assert doctor_view_names("doc-1")["assessments"] in out


def test_doctor_view_names_are_safe_identifiers():
    # UUID-style id with hyphens must become a valid MySQL identifier.
    names = doctor_view_names("550e8400-e29b-41d4-a716-446655440000")
    assert names["patients"] == "v_patients_550e8400_e29b_41d4_a716_446655440000"
    assert "-" not in names["patients"]
    assert "-" not in names["assessments"]


def test_doctor_users_rewritten_to_v_staff():
    sql = ("SELECT patients.full_name, users.full_name "
           "FROM patients JOIN users ON patients.assigned_doctor_id = users.id")
    out = scope_query_for_doctor(sql, "doc-1")
    assert "v_staff" in out
    assert doctor_view_names("doc-1")["patients"] in out
    # base table names must be gone
    assert " users " not in f" {out} ".replace("v_staff", "")


def test_admin_rewrites_to_shared_views_no_scoping():
    sql = "SELECT patients.full_name FROM patients"
    out = scope_query_for_admin(sql)
    assert "v_patients" in out
    # admin must NOT be routed through a per-doctor view
    assert "v_patients_" not in out


def test_admin_rewrites_all_three_tables():
    sql = ("SELECT patients.full_name, assessments.risk_level, users.full_name "
           "FROM assessments JOIN patients ON assessments.patient_id = patients.id "
           "JOIN users ON patients.assigned_doctor_id = users.id")
    out = scope_query_for_admin(sql)
    assert "v_patients" in out and "v_assessments" in out and "v_staff" in out
