"""
The ALLOWLIST of queryable tables and columns. Default-deny: anything not listed here
can never be selected, even if it exists in the database. This is the safety boundary.

The LLM is told to write SQL against these *logical* table names (`patients`,
`assessments`, `users`). The guard validates against this allowlist. Only AFTER the guard
passes does scoping.py rewrite those names to the read-only `v_*` views (and, for doctors,
to per-doctor scoped views). So the LLM and the guard reason about a clean, stable schema
while execution always happens through the least-privilege view surface.

Deliberately EXCLUDED:
  - users.password_hash, users.email, users.is_active  (secret / not needed for NL queries)
  - the entire `leads` table   (un-onboarded public contact data; not clinical)
  - patients.notes             (free-text may contain sensitive remarks; exclude by default)
  - assessments JSON blobs (inputs / probabilities / recommended_tests)

If you later want to expose a new column, add it here explicitly — never by default.
"""

# logical table -> set of selectable columns
ALLOWED_SCHEMA: dict[str, set[str]] = {
    "patients": {
        "id", "full_name", "age", "sex", "phone", "email",
        "room_number", "admission_status", "admitted_at", "discharged_at",
        "assigned_doctor_id", "is_monitored", "monitored_at",
        "created_at", "updated_at",
    },
    "assessments": {
        "id", "patient_id", "predicted_class", "risk_level", "disease_name",
        "confidence", "estimated_fields", "created_by", "created_at",
        # NOTE: 'inputs', 'probabilities', 'recommended_tests' (JSON blobs) are excluded
        # — they are not useful for aggregate NL queries and keep result sets clean.
    },
    "users": {
        # Only non-sensitive staff fields, so queries can join doctor names.
        "id", "full_name", "role",
        # EXCLUDED: email, password_hash, is_active, created_at
    },
}

# Tables a doctor's queries must be row-scoped on (see scoping.py)
PATIENT_TABLE = "patients"
ASSESSMENT_TABLE = "assessments"


def allowed_tables() -> set[str]:
    return set(ALLOWED_SCHEMA.keys())


def schema_description_for_prompt() -> str:
    """Human-readable schema given to the LLM so it only references allowed columns."""
    lines = ["Available tables and columns (you may ONLY use these):"]
    for table, cols in ALLOWED_SCHEMA.items():
        lines.append(f"- {table}({', '.join(sorted(cols))})")
    lines.append("")
    lines.append("Column meanings:")
    lines.append("- patients.sex: 1 = male, 0 = female.")
    lines.append("- patients.admission_status: 'outpatient' | 'admitted' | 'discharged' | 'deceased'.")
    lines.append("- patients.is_monitored: 1 if the patient was manually shifted into monitoring.")
    lines.append("- assessments.predicted_class: 0 = no disease, 1 = angina, 2 = CAD, 3 = MI.")
    lines.append("- assessments.risk_level: human label, e.g. 'No Heart Disease', 'Severe Risk'.")
    lines.append("- A patient's CURRENT risk is the assessment with the latest created_at for that patient_id.")
    lines.append("")
    lines.append("Relationships:")
    lines.append("- assessments.patient_id -> patients.id")
    lines.append("- patients.assigned_doctor_id -> users.id (users.role = 'doctor')")
    lines.append("- assessments.created_by -> users.id")
    return "\n".join(lines)
