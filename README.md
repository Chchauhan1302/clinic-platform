# Cardiology Clinic Platform

A cardiology clinic platform built on top of an existing heart-disease predictor
(a FastAPI + scikit-learn model), migrated to **MySQL**, then hardened into a
two-service system with role-scoped access, an audited write path, and a read-only
natural-language query layer.

> This repo contains **both files**. **File 1** is the clinic app + database
> (everything below). **File 2** is the read-only natural-language query layer (the MCP
> server) in [`mcp_query_server/`](mcp_query_server/) — see [its README](mcp_query_server/README.md).
> File 1 only ever writes through validated forms; File 2 only ever reads, through a
> least-privilege database account. They stay cleanly separated.

**Live demo:** https://cardio-clinic-platform.vercel.app. It runs on free hosting (Vercel +
Render + TiDB Cloud Starter), so the first visit after about 15 idle minutes takes roughly a
minute while the backend wakes. See [`DEPLOYMENT.md`](DEPLOYMENT.md) for how it's deployed.

<p align="center">
  <img src="docs/screenshots/public-result-medium-borderline.png" width="70%" alt="Public heart-health self-checkup result"/><br/>
  <em>The public self-checkup returns a calibrated Low/Medium/High <strong>risk tier</strong>,
  not a diagnosis — and flags results sitting near a tier boundary as borderline.</em>
</p>

## What it does

- **Public self-checkup** (no login): anyone answers ~11 obtainable questions (age, sex,
  height/weight, blood pressure, cholesterol & glucose bands, lifestyle) and gets a
  colour-coded **Low/Medium/High risk tier** with a calibrated probability — from a
  **risk-factor screener** (Framingham/ASCVD-style) trained on the real ~70k-row Kaggle
  Cardiovascular dataset, **not** a diagnosis and never naming a disease. Results sitting
  near a tier boundary are flagged as **borderline** so a near-threshold user isn't given
  false confidence. They also get the cardiology department's contact info (including a
  prominent **emergency number**), and may *optionally* consent to be saved as a **lead**
  for staff follow-up. Nothing is stored without consent. Staff assessments use the separate
  full 21-feature clinical model.
- **Staff area** (login) with three roles:

| Role | Capabilities |
|---|---|
| **assistant** | Create/edit/discharge patients via forms, search by name, room lookup, run assessments, convert leads |
| **doctor** | Read-only view of **only their assigned patients** + assessment history (with data-provenance badges) + a monitoring widget |
| **admin** | Everything assistants can do, plus assign patients to doctors, manage staff accounts, view leads, clinic-wide monitoring, the **audit trail**, and **force-logout** of any user |

All writes go through **validated forms** — there is no AI-driven write path anywhere.

Key scoping rule: **a doctor can only ever see patients assigned to them**
(`patient.assigned_doctor_id == current_user.id`), enforced in every doctor query.

## Architecture & key decisions

The *why* behind the design, in brief. (Full decision-by-decision narrative — every
trade-off, obstacle, and rejected alternative — is in [`PROJECT_GUIDE.md`](PROJECT_GUIDE.md).)

- **Two services, one database, two database users.** File 1 owns all writes through
  validated forms; File 2 is a read-only query layer that connects as a *weaker*,
  SELECT-only account. Splitting them keeps the "no AI writes patient data" guarantee
  structural rather than a matter of discipline, and lets File 2 be deployed, rate-limited,
  and secured independently.
- **Security is enforced at the database, not in application code — defence in depth.**
  The load-bearing guarantees (a doctor can't see others' patients; nobody reads
  `password_hash` or `leads` through File 2) are enforced by least-privilege grants and
  per-doctor SQL views, *underneath* the application-level checks. The principle:
  assume each layer can fail, and make the floor (the DB grant) something application bugs
  can't undo.
- **Authentication ≠ authorization.** A JWT proves *who* you are; it never decides *what*
  you may touch. Role checks (`require_role`) plus per-object ownership scoping
  (`assigned_doctor_id`) together prevent the classic IDOR mistake of "valid doctor reads
  any patient."
- **Two ML models for two different questions.** A 21-feature **clinical** model (staff,
  lab-confirmed inputs, with imputation of missing cardiac fields) and a separate
  **risk-tier public screener** (10 objective self-report inputs → Low/Medium/High,
  calibrated, ROC-AUC ≈ 0.81). The public flow is a *population estimate*, deliberately
  never a diagnosis.
- **Honesty about uncertainty.** The public screener flags **borderline** results near a
  tier cut-point, and any assessment derived from a public screening carries a
  **provenance** record so a clinician never mistakes proxied inputs for measured data.
- **Short-lived tokens with silent refresh + revocation.** Access tokens live 15 minutes
  (refreshed transparently by the frontend); a per-user `token_version` lets an admin
  force-logout a user everywhere instantly. Shrinks the exposure window of a leaked token
  without logging users out mid-task.
- **Accountability.** Every read and write of patient-identifiable data is recorded in an
  `audit_logs` table (metadata only, never the values), readable by admins — so "who
  accessed patient X?" is an answerable question.
- **Concurrency guarantees live in the database, not in an `if`.** Two write paths used the
  right lock for their shape: lead conversion uses a **pessimistic** atomic conditional
  `UPDATE` (must happen exactly once → a double-click can't create two patients from one
  lead), while patient edits use **optimistic** locking (a `version` counter → a stale edit
  is rejected with **409** instead of silently overwriting a colleague's change). Optimistic
  is backward-compatible: clients that don't send a version fall back to last-write-wins.
- **Portability to SQLite for tests.** `CHAR(36)` UUIDs and generic `JSON` columns (not
  MySQL-native types) so the whole test suite runs on SQLite with no MySQL required. The
  exactly-once lead claim is a conditional `UPDATE` (not `SELECT … FOR UPDATE`) precisely so
  it behaves identically on SQLite and the tests exercise the real path.

## Tech

- **Backend**: FastAPI, SQLAlchemy 2.x, MySQL (PyMySQL), JWT auth (python-jose +
  passlib/bcrypt) with short-lived access tokens + refresh tokens + per-user revocation
- **Frontend**: React + Vite + Tailwind (via CDN); component tests with **Vitest + React
  Testing Library**
- **ML**: two `(model, scaler)` tuple `.pkl`s — a 21-feature **clinical** model, and a
  **risk-tier public screener** (`HistGradientBoosting` + isotonic `CalibratedClassifierCV`)
  trained on the ~70k-row Kaggle Cardiovascular dataset; feature order fixed and the two
  feature sets deliberately disjoint
- **Infra**: Docker Compose (MySQL + backend + frontend + mcp_query_server), GitHub Actions
  CI. `backend/Dockerfile.prod` (no `--reload`, binds the platform's `$PORT`, one worker by
  default because each worker loads both models) is the production image. It's deployed free on
  Vercel (frontend), Render (backend) and TiDB Cloud Starter (MySQL-compatible database). See
  [`DEPLOYMENT.md`](DEPLOYMENT.md). Set `ALLOWED_ORIGINS` to your deployed frontend.
- **File 2 (`mcp_query_server/`)**: FastAPI, LangGraph + LangChain (`ChatOpenAI` gpt-4o-mini),
  `sqlparse` guard, `mysql-connector-python` — a read-only NL→SQL service on port 8100.

## Run with Docker

```bash
cp backend/.env.example backend/.env   # adjust DEPT_* / SECRET_KEY as needed
docker-compose up --build
```

- Frontend: http://localhost:3000
- Backend API + docs: http://localhost:8000/docs
- MySQL: localhost:**3307** (`clinic_app` / `clinic_pass`, db `clinicdb`) — host port is
  remapped from container `3306` because a local `mysqld` commonly already owns 3306

> Both models in `backend/app/ml/` are **git-ignored** (`*.pkl`), as are the datasets. Copy
> the clinical `heart_disease_multiclass_model.pkl` in from the heart-disease project, and
> generate the public screener from the Kaggle data with:
> ```bash
> # places cardio_train.csv in backend/app/ml/, then:
> docker compose exec backend python app/ml/prepare_public_dataset.py   # clean → public_risk_dataset.csv
> docker compose exec backend python app/ml/train_public_model.py       # → heart_disease_public_model.pkl
> ```
> The training script prints ROC-AUC / PR-AUC / recall and the per-tier disease rate.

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

**Backend** tests use **SQLite** (no MySQL needed) and mock the ML model, so they run anywhere:

```bash
cd backend
DATABASE_URL=sqlite:///./test.db SECRET_KEY=test pytest tests/ -v --cov=app
```

Coverage includes: login + role enforcement, the doctor-sees-only-assigned rule, public
checkup (risk tiers + the borderline flag), consent-gated lead capture, patient CRUD,
lead-conversion provenance, the audit trail, the token-lifecycle (refresh, type
enforcement, admin revocation), the monitoring N+1 regression guard, the concurrency
guards (optimistic-lock 409 on stale patient edits, exactly-once lead conversion), degraded
mode (the public screener keeps working, and DB routes return 503 rather than hanging, when the
database is unreachable), and that `/api/auth/signup` returns 404 (no public staff signup).
67 tests, run in CI on every push.

**Frontend** tests use **Vitest + React Testing Library** (jsdom):

```bash
cd frontend
npm install
npm test
```

Coverage includes: the public risk result rendering (incl. the borderline notice), the
`ProtectedRoute` access guard (unauth → login, wrong role → own dashboard, admin bypass),
and the API client's silent token-refresh logic — extracted into a pure,
dependency-injected helper (`authErrorHandler.js`) and unit-tested (refresh-and-retry on
401, logout on refresh failure, no retry loop on the refresh endpoint, no double-retry).
12 tests across 3 files, run in CI on every push — see
[`PROJECT_GUIDE.md`](PROJECT_GUIDE.md) Part 25.3.

## Screenshots

A quick visual tour — public self-checkup, the role-scoped staff views, and the
model-evaluation plots behind the risk screener.

### Public self-checkup (no login)

The colour-coded form gives live feedback as you type (green = healthy, amber = worth
watching, red = outside range), then returns a **risk tier** with a calibrated
probability — informational only, never a diagnosis. Results near a tier boundary are
flagged as borderline. The visitor's details are stored **only** if they tick consent.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/public-checkup-form.png" width="100%" alt="Public checkup form with colour-coded fields"/></td>
    <td width="50%"><img src="docs/screenshots/public-result-medium-borderline.png" width="100%" alt="Risk result with borderline notice"/></td>
  </tr>
  <tr>
    <td align="center"><em>Self-checkup — live colour-coded validation</em></td>
    <td align="center"><em>Result — risk tier, calibrated probability, borderline notice</em></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/public-department-consent.png" width="70%" alt="Department contact and consent-gated follow-up"/><br/>
  <em>Prominent emergency number; details saved only on explicit consent.</em>
</p>

### Staff — role-scoped views

A **doctor** sees only their assigned patients, a monitoring widget (manually flagged +
auto-detected "risk trending worse"), and per-patient assessment history.

<p align="center">
  <img src="docs/screenshots/doctor-dashboard-monitoring.png" width="85%" alt="Doctor dashboard with monitoring widget"/><br/>
  <em>Doctor dashboard — scoped to assigned patients, with the monitoring widget.</em>
</p>

An **admin** assigns patients to doctors, manages staff, reviews leads, and sees
clinic-wide monitoring.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/admin-patients.png" width="100%" alt="Admin patients and doctor assignment"/></td>
    <td width="50%"><img src="docs/screenshots/admin-staff.png" width="100%" alt="Admin staff management"/></td>
  </tr>
  <tr>
    <td align="center"><em>Patients — assign each to a doctor</em></td>
    <td align="center"><em>Staff — role-based accounts</em></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/admin-monitoring.png" width="100%" alt="Clinic-wide monitoring"/></td>
    <td width="50%"><img src="docs/screenshots/leads.png" width="100%" alt="Leads from public checkups"/></td>
  </tr>
  <tr>
    <td align="center"><em>Monitoring — under observation + risk trending worse</em></td>
    <td align="center"><em>Leads — consented public checkups, convertible to patients</em></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/login.png" width="55%" alt="Staff login"/><br/>
  <em>Staff login (the public self-checkup needs no account).</em>
</p>

## Model evaluation

The public screener is evaluated on a held-out 20% test split (stratified). It is a
**risk-factor screener, not a diagnostic** — so it is judged by ranking quality
(ROC-AUC ≈ 0.81) and, above all, **sensitivity/recall**: of the people who truly have
elevated cardiovascular risk, how many does it flag? For a screener a missed case is far
costlier than a false alarm, so the tier thresholds are deliberately tuned toward
flagging rather than dismissing. (Regenerate these with
`backend/app/ml/evaluate_public_model.py`.)

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/confusion-matrix.png" width="100%" alt="Confusion matrix at the screening operating point"/></td>
    <td width="50%"><img src="docs/screenshots/roc-curve.png" width="100%" alt="ROC curve, AUC ~0.81"/></td>
  </tr>
  <tr>
    <td align="center"><em>Confusion matrix at the screening operating point (flag if risk ≥ 0.30) — sensitivity ≈ 88%.</em></td>
    <td align="center"><em>ROC curve — ranking quality on held-out data.</em></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/risk-tier-rates.png" width="60%" alt="Actual disease rate per risk tier"/><br/>
  <em>Actual CVD rate rises monotonically Low → Medium → High, confirming the tiers carry
  real signal. The screener is informational only and always recommends professional
  follow-up.</em>
</p>

## Database tables (stable for File 2)

`users`, `patients`, `assessments`, `leads`, `audit_logs` — column names are kept stable
because File 2 hardcodes a read-only allowlist against them. File 2 may read `patients`,
`assessments`, and `users` (name/role/id only); it must **never** read `leads`,
`audit_logs`, or `users.password_hash`.

## File 2 — read-only natural-language query layer (`mcp_query_server/`)

A **separate FastAPI service** where a logged-in **doctor or admin** asks a question in plain
English ("how many of my patients have severe risk?"). An LLM turns it into one `SELECT`, a
guard validates it, role-scoping rewrites the tables onto read-only views (a doctor can only
ever see their own patients), the query runs as a **SELECT-only DB user**, and results come
back as a table — every request audit-logged. It is **read-only by design**: there is no
write path anywhere in it. Full details in [`mcp_query_server/README.md`](mcp_query_server/README.md).

The guardrail is the **database**, not the prompt — defence in depth:

- `backend/db/readonly_setup.sql` — three views (`v_staff`, `v_patients`, `v_assessments`)
  and a least-privilege `clinic_readonly` user with `SELECT` on the views only (no `leads`,
  no `audit_logs`, no `password_hash`).
- `mcp_query_server/db/scoping_grants.sql` — adds `CREATE VIEW`/`SHOW VIEW` so the service can
  build **per-doctor views** on top of the `v_*` views (scoping option A) — *without* granting
  any base-table access, so the isolation above still holds.
- `backend/db/schema_manifest.json` — machine-readable columns/enums/relationships for the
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

> A deep, decision-by-decision narrative of **both** files plus all later hardening (with every
> trade-off and obstacle) lives in [`PROJECT_GUIDE.md`](PROJECT_GUIDE.md). The terse operating
> manual (constraints, commands, gotchas) is [`CLAUDE.md`](CLAUDE.md).
