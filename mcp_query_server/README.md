# Clinic Read-Only MCP Query Server (File 2 of 2)

A separate FastAPI service that lets a logged-in **doctor or admin** ask a plain-English
question about patients/assessments. An LLM turns it into a single `SELECT`, a guard
validates it against a strict allowlist, role-scoping rewrites the tables onto read-only
views (a doctor can only ever see their own patients), the query runs as a **SELECT-only DB
user**, and every request is audit-logged.

This is **read-only by design** — there is no write path anywhere. It is a sibling of the
File-1 clinic platform and reuses File-1's database, JWTs, and read-only view surface.

## Security model (defence in depth)

1. **LLM** is told to use only allowlisted tables/columns (`app/schema_catalog.py`).
2. **Guard** (`app/guard.py`) rejects anything that isn't a single `SELECT`, blocks
   `SELECT *`, write/DDL keywords, comments, `INTO OUTFILE`, and any table/column not on
   the allowlist (so `leads` and `users.password_hash` are unreferenceable).
3. **Scoping** (`app/scoping.py`, option A): after the guard passes, table names are
   rewritten onto views. Doctors are routed through **per-doctor views**
   (`v_patients_<id>` / `v_assessments_<id>`) that filter on `assigned_doctor_id` — the
   doctor cannot influence the filter. Admins are routed onto the shared `v_*` views (all
   rows, still no secrets).
4. **DB grants**: the service connects as `clinic_readonly`, which has **SELECT on the
   `v_*` views only — no base-table access**. Even a total guard bypass cannot read
   `users.password_hash` or the `leads` table (`ERROR 1142`). The per-doctor views are
   built *on top of* the `v_*` views, so granting `CREATE VIEW` does not widen what the
   account can read.
5. **Auth**: only `doctor` and `admin` JWTs are accepted; `assistant`/public get `403`.

## One-time setup

The service needs File 1 running, the read-only views created, and the option-A grants
applied (in this order):

```bash
# 1) File 1 read-only surface (views + clinic_readonly user), if not already done:
docker compose exec -T mysql mysql -uroot -prootpass clinicdb < backend/db/readonly_setup.sql

# 2) File 2 option-A grants (CREATE VIEW + SHOW VIEW for per-doctor views):
docker compose exec -T mysql mysql -uroot -prootpass clinicdb < mcp_query_server/db/scoping_grants.sql
```

> On Windows PowerShell, pipe with `Get-Content -Raw <file> | docker compose exec -T mysql mysql -uroot -prootpass clinicdb`.

## Configure & run

```bash
cp mcp_query_server/.env.example mcp_query_server/.env
# Set SECRET_KEY + ALGORITHM to EXACTLY match File 1 (so JWTs verify), and OPENAI_API_KEY.
docker compose up -d --build mcp_query_server
```

- Service: http://localhost:8100  (docs at `/docs`, health at `/health`)
- Frontend "Ask DB" page (doctor/admin only) talks to it via `VITE_MCP_URL`.

### Without Docker

```bash
cd mcp_query_server
pip install -r requirements.txt
# .env present with SECRET_KEY matching File 1; MCP_DB_PORT=3307 for host MySQL
uvicorn app.main:app --reload --port 8100
```

## API

`POST /mcp/call` with `Authorization: Bearer <clinic JWT>` and body `{"question": "..."}`.
Returns the generated `sql` (pre-scoping, for transparency), `columns`, `rows`,
`row_count`, and `exec_time_ms`. `GET /mcp/tools` lists the single `query_clinic` tool.

## Tests

Pure-function and mocked — **no database or OpenAI key required**:

```bash
cd mcp_query_server
pip install -r requirements.txt
pytest tests/ -v
# guard + scoping only (need just sqlparse, no LLM stack):
pytest tests/test_guard.py tests/test_scoping.py -v
```

`test_guard.py` locks the allowlist (no `leads`, no `password_hash`, SELECT-only).
`test_scoping.py` proves table names are rewritten onto the scoped views.
`test_pipeline.py` mocks the LLM and asserts the guard rejects writes, plus auth gating.

## Audit log

Every request appends a JSON line to `AUDIT_LOG_FILE` (`mcp_query_audit.log`) with
`request_id`, `role`, `user_id`, `question`, `generated_sql`, `scoped_sql`, `guard_reason`,
`steps`, `row_count`, and `exec_time_ms`.
