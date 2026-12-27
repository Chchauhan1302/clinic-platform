# File 2 readiness — the read-only query surface

File 2 is a **read-only natural-language → SQL MCP server**. It lets staff ask questions
in plain English ("which admitted patients are trending worse?", "how many patients does
Dr. Khan have?") and answers them by generating and running SELECT queries against this
platform's database.

File 1 (this repo) does **not** contain File 2. This document describes everything File 1
exposes so File 2 can be built against a stable, safe contract.

---

## 1. The guardrail is the database, not the prompt

An NL→SQL system executes generated SQL, so prompt-level rules are not enough. The real
boundary is a least-privilege database account that **physically cannot** read anything
sensitive.

`backend/db/readonly_setup.sql` creates:

- **Three views** — the only things File 2 may query:
  - `v_staff` — `id, full_name, email, role, is_active, created_at` (**no `password_hash`**)
  - `v_patients` — operational + assignment fields, **including** the monitoring flag
    (`is_monitored`, `monitored_reason`, `monitored_at`)
  - `v_assessments` — the verdict columns + `estimated_fields` (**no raw input / probability JSON**)
- **A `clinic_readonly` user** with `SELECT` on those three views **only** — no base-table
  grants at all.

Because the views are `SQL SECURITY DEFINER`, the read-only user can read them without any
base-table privileges. It therefore **cannot** touch:

- the `leads` table (un-onboarded public PII captured with consent), or
- `users.password_hash`, or
- the raw `inputs` / `probabilities` JSON blobs on assessments.

Apply (or re-apply — it's idempotent) after any schema change:

```powershell
docker compose exec -T mysql mysql -uroot -prootpass clinicdb < backend/db/readonly_setup.sql
```

### Verify the isolation

```powershell
# Works — views are readable:
docker compose exec mysql mysql -uclinic_readonly -preadonly_pass clinicdb -e "SELECT COUNT(*) FROM v_patients;"
# Blocked — base tables and leads return ERROR 1142 (no grant):
docker compose exec mysql mysql -uclinic_readonly -preadonly_pass clinicdb -e "SELECT * FROM leads;"
docker compose exec mysql mysql -uclinic_readonly -preadonly_pass clinicdb -e "SELECT password_hash FROM users;"
```

---

## 2. Connecting

| Setting   | Value |
|-----------|-------|
| Host      | `localhost` (host machine) / `mysql` (from another compose service) |
| Port      | `3307` (host) — maps to the container's `3306` |
| Database  | `clinicdb` |
| User      | `clinic_readonly` |
| Password  | `readonly_pass` — **change before any non-local deployment** |

DSN example: `mysql+pymysql://clinic_readonly:readonly_pass@localhost:3307/clinicdb`

> **Production note (TiDB Cloud Starter).** The values above are for the local Docker stack. The
> deployed database is TiDB Cloud Starter (see `DEPLOYMENT.md`), where **every user name must
> begin with the cluster's prefix**, for example `<prefix>.clinic_readonly`. Before File 2 is
> deployed there, adapt the `CREATE USER` / `GRANT` statements in `backend/db/readonly_setup.sql`
> and `mcp_query_server/db/scoping_grants.sql` to the prefixed name, and use a strong password.
> TiDB listens on port `4000` and requires TLS. File 2's executor (`mysql-connector-python` in
> `app/executor.py`) has **no TLS settings yet**, so add certificate verification
> (`ssl_ca=/etc/ssl/certs/ca-certificates.crt`, `ssl_verify_identity=True`) before pointing it
> at TiDB.

---

## 3. The schema contract for the LLM

`backend/db/schema_manifest.json` is a machine-readable description of the three views —
columns, types, descriptions, enums (e.g. `admission_status`, the `predicted_class` 0–3
meaning, `sex` encoding), relationships, and query hints. File 2 should load this and inject
it into the NL→SQL prompt rather than hand-maintaining a copy. Keep it in sync with
`readonly_setup.sql` (both were updated together).

Key modelling facts the manifest encodes:

- A patient's **current risk** = their most recent `v_assessments` row by `created_at`.
- **Worsening** = latest `predicted_class` > the previous one for that patient.
- **Under monitoring / being watched** = `v_patients.is_monitored = 1`.
- A **doctor's patients** = `v_patients.assigned_doctor_id = v_staff.id` where `role='doctor'`.

---

## 4. Suggested File 2 shape (not built here)

- An MCP server exposing a single `query(question: str)` tool.
- It loads `schema_manifest.json`, prompts an LLM to emit one MySQL `SELECT`, and **rejects
  anything that isn't a single read-only SELECT** before executing (defence in depth on top
  of the DB grants).
- It connects as `clinic_readonly` and returns rows (plus the SQL it ran, for transparency).

---

## 5. Stability contract

The view names and columns in `readonly_setup.sql` / `schema_manifest.json` are an **API
contract for File 2**. New columns can be added; do not rename or drop existing ones without
updating File 2. The backend never widens the read-only grants beyond these three views.

A `GET /health` endpoint on the backend (port 8000) returns `200`/`503` with database
connectivity, which File 2 can poll for readiness.
