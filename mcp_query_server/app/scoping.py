"""
Execution-time role scoping (option A: per-doctor views).

Admin:  no row scoping — may see all rows. Their logical tables are rewritten to the
        shared read-only views (v_patients / v_assessments / v_staff).
Doctor: every result is limited to patients assigned to that doctor, enforced by
        per-doctor VIEWS the doctor cannot influence. We never trust the LLM to add the
        filter — we rewrite the table names to the scoped views.

Why per-doctor views are built on the v_* views (not the base tables)
---------------------------------------------------------------------
File 1's `clinic_readonly` account has SELECT on the v_* views ONLY and *no* base-table
grants, so it physically cannot read `users.password_hash` or the `leads` table. We keep
that guarantee: the per-doctor views select FROM v_patients / v_assessments. The readonly
user is granted CREATE VIEW (db/scoping_grants.sql) but, because CREATE VIEW does not
bypass the SELECT requirement on referenced objects, it can only ever build views over the
v_* surface it can already read. A guard bypass therefore still cannot reach a secret.

Setup order (see db/scoping_grants.sql and README):
  1. File 1: db/readonly_setup.sql   -> creates v_staff / v_patients / v_assessments + user
  2. File 2: db/scoping_grants.sql   -> grants CREATE VIEW + SHOW VIEW to clinic_readonly
"""
import re
import mysql.connector
from app.config import settings
from app.schema_catalog import ALLOWED_SCHEMA

# Logical table name -> shared read-only view name (used for admins and as the base of
# each per-doctor view).
SHARED_VIEW_MAP = {
    "patients": "v_patients",
    "assessments": "v_assessments",
    "users": "v_staff",
}

# MySQL "table already exists" — CREATE VIEW raises this when the per-doctor view exists.
_ERR_TABLE_EXISTS = 1050


def _conn():
    return mysql.connector.connect(
        host=settings.MCP_DB_HOST, port=settings.MCP_DB_PORT,
        user=settings.MCP_DB_USER, password=settings.MCP_DB_PASSWORD,
        database=settings.MCP_DB_NAME,
    )


def doctor_view_names(doctor_id: str) -> dict:
    safe = re.sub(r"[^0-9A-Za-z]", "_", doctor_id)
    return {
        "patients": f"v_patients_{safe}",
        "assessments": f"v_assessments_{safe}",
    }


def ensure_doctor_views(doctor_id: str) -> None:
    """
    Create per-doctor read-only views scoped to one doctor, built on top of the shared
    v_patients / v_assessments views. Idempotent: a duplicate (errno 1050) is ignored, so
    no DROP privilege is required. The WHERE filter is evaluated at query time, so an
    existing view always reflects the current patient->doctor assignments.
    """
    views = doctor_view_names(doctor_id)
    pcols = ", ".join(sorted(ALLOWED_SCHEMA["patients"]))
    acols = ", ".join(sorted(ALLOWED_SCHEMA["assessments"]))
    statements = [
        (
            f"CREATE VIEW {views['patients']} AS "
            f"SELECT {pcols} FROM v_patients WHERE assigned_doctor_id = %s",
            (doctor_id,),
        ),
        (
            f"CREATE VIEW {views['assessments']} AS "
            f"SELECT {acols} FROM v_assessments WHERE patient_id IN "
            f"(SELECT id FROM v_patients WHERE assigned_doctor_id = %s)",
            (doctor_id,),
        ),
    ]
    conn = _conn()
    try:
        cur = conn.cursor()
        for sql, params in statements:
            try:
                cur.execute(sql, params)
            except mysql.connector.Error as e:
                if getattr(e, "errno", None) != _ERR_TABLE_EXISTS:
                    raise
        conn.commit()
        cur.close()
    finally:
        conn.close()


def _rewrite_tables(sql: str, mapping: dict) -> str:
    out = sql
    # Replace longer names first so e.g. "assessments" can't be partially clobbered.
    for logical in sorted(mapping, key=len, reverse=True):
        out = re.sub(rf"\b{logical}\b", mapping[logical], out)
    return out


def scope_query_for_admin(sql: str) -> str:
    """Rewrite base table names to the shared read-only views. No row filtering."""
    return _rewrite_tables(sql, SHARED_VIEW_MAP)


def scope_query_for_doctor(sql: str, doctor_id: str) -> str:
    """
    Rewrite table references so a doctor's query hits their scoped views instead of the
    base tables: patients/assessments -> per-doctor views, users -> v_staff.
    """
    views = doctor_view_names(doctor_id)
    mapping = {
        "patients": views["patients"],
        "assessments": views["assessments"],
        "users": SHARED_VIEW_MAP["users"],
    }
    return _rewrite_tables(sql, mapping)
