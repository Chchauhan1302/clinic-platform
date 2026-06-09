# Cardiology Clinic Platform

A cardiology clinic platform built on top of the existing heart‑disease predictor
(a FastAPI + scikit‑learn model), migrated to **MySQL**.

> This repo now contains **both files**. **File 1** is the clinic app + database
> (everything below). **File 2** is the read‑only natural‑language query layer (the MCP
> server) in [`mcp_query_server/`](mcp_query_server/) — see [its README](mcp_query_server/README.md).
> File 1 only ever writes through validated forms; File 2 only ever reads, through a
> least‑privilege database account. They stay cleanly separated.

## What it does

- **Public self‑checkup** (no login): anyone answers ~11 obtainable questions (age, sex,
  height/weight, blood pressure, cholesterol & glucose bands, lifestyle) and gets a
  colour‑coded **Low/Medium/High risk tier** with a calibrated probability — from a
  **risk‑factor screener** (Framingham/ASCVD‑style) trained on the real ~70k‑row Kaggle
  Cardiovascular dataset, **not** a diagnosis and never naming a disease. They also get the
  cardiology department's contact info (including a prominent **emergency number**), and may
  *optionally* consent to be saved as a **lead** for staff follow‑up. Nothing is stored
  without consent. Staff assessments use the separate full 21‑feature clinical model.
- **Staff area** (login) with three roles:

| Role | Capabilities |
|---|---|
| **assistant** | Create/edit/discharge patients via forms, search by name, room lookup, run assessments, convert leads |
| **doctor** | Read‑only view of **only their assigned patients** + assessment history + a monitoring widget |
| **admin** | Everything assistants can do, plus assign patients to doctors, manage staff accounts, view leads, and clinic‑wide monitoring |

All writes go through **validated forms** — there is no AI‑driven write path anywhere.

Key scoping rule: **a doctor can only ever see patients assigned to them**
(`patient.assigned_doctor_id == current_user.id`), enforced in every doctor query.

## Tech

- **Backend**: FastAPI, SQLAlchemy 2.x, MySQL (PyMySQL), JWT auth (python‑jose + passlib/bcrypt)
- **Frontend**: React + Vite + Tailwind (via CDN)
- **ML**: two `(model, scaler)` tuple `.pkl`s — a 21‑feature **clinical** model and a
  15‑feature **public** (cardiac‑free) model; feature order fixed
- **Infra**: Docker Compose (MySQL + backend + frontend + mcp_query_server), GitHub Actions
  CI. A `backend/Dockerfile.prod` (no `--reload`, multiple workers) is provided for deployment;
  set `ALLOWED_ORIGINS` for your deployed frontend.
- **File 2 (`mcp_query_server/`)**: FastAPI, LangGraph + LangChain (`ChatOpenAI` gpt‑4o‑mini),
  `sqlparse` guard, `mysql-connector-python` — a read‑only NL→SQL service on port 8100.

## Run with Docker

```bash
cp backend/.env.example backend/.env   # adjust DEPT_* / SECRET_KEY as needed
docker-compose up --build
```

- Frontend: http://localhost:3000
- Backend API + docs: http://localhost:8000/docs
- MySQL: localhost:**3307** (`clinic_app` / `clinic_pass`, db `clinicdb`) — host port is
  remapped from container `3306` because a local `mysqld` commonly already owns 3306

> Both models in `backend/app/ml/` are **git‑ignored** (`*.pkl`). Copy the clinical
> `heart_disease_multiclass_model.pkl` in from the heart‑disease project, and generate the
> public one with `docker compose exec backend python app/ml/train_public_model.py`.

### Seed the first admin

There is **no public staff signup** — the first admin is bootstrapped with a script.
After the stack is up:

```bash
docker-compose exec backend python seed_admin.py
# creates admin@clinic.com / admin12345  — CHANGE THIS PASSWORD
# (uses a real TLD because EmailStr rejects reserved domains like .local)
```

Log in at http://localhost:3000/login, then create the rest of the staff from the
**Admin → Staff** tab.

## Local development (without Docker)

**Backend** (from `backend/`):

```bash
pip install -r requirements.txt
# point DATABASE_URL at your MySQL instance in backend/.env
uvicorn app.main:app --reload --port 8000
python seed_admin.py        # first admin
```

**Frontend** (from `frontend/`):

```bash
npm install
npm run dev                  # http://localhost:3000
```

## Tests

Tests use **SQLite** (no MySQL needed) and mock the ML model, so they run anywhere:

```bash
cd backend
DATABASE_URL=sqlite:///./test.db SECRET_KEY=test pytest tests/ -v --cov=app
```

Coverage includes: login + role enforcement, the doctor‑sees‑only‑assigned rule,
public checkup, consent‑gated lead capture, patient CRUD, and that
`/api/auth/signup` returns 404 (no public staff signup).

## Database tables (stable for File 2)

`users`, `patients`, `assessments`, `leads` — column names are kept stable because
File 2 hardcodes a read‑only allowlist against them. File 2 may read
`patients`, `assessments`, and `users` (name/role/id only); it must **never** read
`leads` or `users.password_hash`.

## File 2 — read‑only natural‑language query layer (`mcp_query_server/`)

A **separate FastAPI service** where a logged‑in **doctor or admin** asks a question in plain
English ("how many of my patients have severe risk?"). An LLM turns it into one `SELECT`, a
guard validates it, role‑scoping rewrites the tables onto read‑only views (a doctor can only
ever see their own patients), the query runs as a **SELECT‑only DB user**, and results come
back as a table — every request audit‑logged. It is **read‑only by design**: there is no
write path anywhere in it. Full details in [`mcp_query_server/README.md`](mcp_query_server/README.md).

The guardrail is the **database**, not the prompt — defence in depth:

- `backend/db/readonly_setup.sql` — three views (`v_staff`, `v_patients`, `v_assessments`)
  and a least‑privilege `clinic_readonly` user with `SELECT` on the views only (no `leads`,
  no `password_hash`).
- `mcp_query_server/db/scoping_grants.sql` — adds `CREATE VIEW`/`SHOW VIEW` so the service can
  build **per‑doctor views** on top of the `v_*` views (scoping option A) — *without* granting
  any base‑table access, so the isolation above still holds.
- `backend/db/schema_manifest.json` — machine‑readable columns/enums/relationships for the
  NL→SQL prompt.
- **`FILE2_READINESS.md`** — the contract File 2 builds against (connection, isolation proof).

```bash
# 1) read-only surface (views + clinic_readonly user), idempotent:
docker compose exec -T mysql mysql -uroot -prootpass clinicdb < backend/db/readonly_setup.sql
# 2) option-A grants (per-doctor views), idempotent:
docker compose exec -T mysql mysql -uroot -prootpass clinicdb < mcp_query_server/db/scoping_grants.sql
# 3) configure + run the service (SECRET_KEY must match File 1; needs OPENAI_API_KEY):
cp mcp_query_server/.env.example mcp_query_server/.env
docker compose up -d --build mcp_query_server
# Service on http://localhost:8100 ; "Ask DB" page appears for doctor/admin in the frontend.
```

> A deep, decision‑by‑decision narrative of **both** files (with every trade‑off and obstacle)
> lives in [`PROJECT_GUIDE.md`](PROJECT_GUIDE.md).
