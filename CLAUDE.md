# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

This repo contains **both files** of a two-part system:

- **File 1** — a cardiology clinic platform that wraps the existing heart-disease ML model
  (`backend/`, `frontend/`). It has **no AI/LLM code and no AI-driven write path**: every
  write goes through a validated form endpoint.
- **File 2** — a **read-only natural-language MCP query server** in `mcp_query_server/`. It is
  the *only* place LLM / LangGraph / LangChain code lives, and it can **only read** (SELECT-only,
  through the least-privilege `clinic_readonly` DB account). See the File 2 section below and
  `mcp_query_server/README.md`.

Keep the separation: **never add LLM / MCP / AI-write code to File 1**, and File 2 must stay
read-only. File 1 owns the schema; File 2 reads a hardened view surface over it.

## Environment

- **Database is MySQL** (PyMySQL driver). SQLAlchemy URL: `mysql+pymysql://USER:PASS@HOST:3306/DB`.
  Engine is created with `pool_pre_ping=True` to survive idle-connection drops.
- **ML libraries must match the model's training environment.** The `.pkl` was built
  with **scikit-learn 1.8 / numpy 2.x**; `requirements.txt` pins `scikit-learn==1.8.0`,
  `numpy==2.4.6`, `scipy==1.17.1`, `pandas>=2.2.2`. Older pins fail to unpickle with
  `ModuleNotFoundError: No module named '_loss'`. `imbalanced-learn` was removed (unused at
  runtime and incompatible with sklearn 1.8).
- **bcrypt** is pinned to `==4.0.1`. Newer bcrypt removes `__about__`, breaking passlib
  1.7.4's `CryptContext` with `AttributeError: module 'bcrypt' has no attribute '__about__'`.
- **`pydantic[email]`** is required — schemas use `EmailStr`, which needs `email-validator`.
- **Staff emails must use a real TLD.** `EmailStr`/email-validator rejects reserved domains
  like `.local` and `.example` (422). `seed_admin.py` therefore seeds `admin@clinic.com`.
- Two model files in `backend/app/ml/`, both `(model, scaler)` tuples — always
  `model, scaler = joblib.load(...)`:
  `heart_disease_multiclass_model.pkl` (clinical, 21 features; copy in from the heart-disease
  project) and `heart_disease_public_model.pkl` (the **risk-tier public screener**, 10 objective
  features trained on the Kaggle dataset; regenerate with `python app/ml/prepare_public_dataset.py`
  then `python app/ml/train_public_model.py`). `*.pkl` is in `.gitignore`, but these two are
  **force-added and tracked** so GitHub-based deploys (Render builds the backend image from the
  repo — see `DEPLOYMENT.md`) get a working model; after retraining, the new `.pkl` shows up as a
  normal modification to commit. See the two-models section below.
- `backend/app/core/config.py` has **no defaults** for `DATABASE_URL` / `SECRET_KEY`;
  they must come from `backend/.env` or environment variables, or import fails.
- **Production** (free tier, runbook in `DEPLOYMENT.md`): Vercel (frontend, root dir `frontend`,
  `VITE_API_URL` baked in at build time), Render (backend via `render.yaml`, health check
  **`/livez`**), and **TiDB Cloud Starter** (MySQL-compatible; it replaced Aiven when Aiven ended
  free MySQL in Dec 2026). The production `DATABASE_URL` is
  `mysql+pymysql://<prefix>.root:PASS@gateway01.us-west-2.prod.aws.tidbcloud.com:4000/clinicdb?ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true`.
  It uses the system CA bundle, so no cert file is committed. Keep the schema **vendor-portable**
  (no stored procedures, triggers or MySQL-only column types): that's what made the host swap a
  URL change. On TiDB Starter, every DB user name needs the cluster prefix, which matters if
  File 2's `clinic_readonly` user is ever created there.

## Running locally

**With Docker (full stack: MySQL + backend + frontend + File-2 query server):**
```bash
cp backend/.env.example backend/.env       # set SECRET_KEY, DEPT_* values
cp mcp_query_server/.env.example mcp_query_server/.env   # SECRET_KEY must MATCH backend; set OPENAI_API_KEY
docker compose up -d --build
docker compose exec backend python seed_admin.py   # first admin: admin@clinic.com / admin12345
docker compose exec backend python seed_data.py    # optional: demo patients + assessments (pw demo12345)
# Read-only surface for File 2 (views + least-privilege user), idempotent:
Get-Content -Raw backend/db/readonly_setup.sql | docker compose exec -T mysql mysql -uroot -prootpass clinicdb
# File-2 per-doctor view grants (CREATE VIEW / SHOW VIEW for clinic_readonly), idempotent:
Get-Content -Raw mcp_query_server/db/scoping_grants.sql | docker compose exec -T mysql mysql -uroot -prootpass clinicdb
```
Frontend → http://localhost:3000, API docs → http://localhost:8000/docs,
File-2 query server → http://localhost:8100/docs.

- MySQL is published on host port **3307** (`3307:3306` in `docker-compose.yml`) because a
  local `mysqld` commonly owns 3306. The backend still reaches MySQL at `mysql:3306` over the
  Docker network, so this remap is invisible to the app.
- `vite.config.js` sets `server.watch.usePolling` so edits hot-reload through the Windows
  bind mount. Changing `index.html` (the Tailwind config) needs a browser **hard refresh**.

**Backend without Docker** (from `backend/`, needs a running MySQL):
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
python seed_admin.py
```

**Frontend** (from `frontend/`):
```bash
npm install      # generates package-lock.json (CI uses npm ci)
npm run dev      # http://localhost:3000
```

## Running tests

Tests use **SQLite** (no MySQL) and mock `ml_service.predict`. Because config has no
defaults, `DATABASE_URL` and `SECRET_KEY` must be set for the import to succeed:

```bash
cd backend
DATABASE_URL=sqlite:///./test.db SECRET_KEY=test pytest tests/ -v --cov=app
# single file / single test
DATABASE_URL=sqlite:///./test.db SECRET_KEY=test pytest tests/test_roles.py::test_doctor_only_sees_assigned -v
```
On Windows PowerShell, set the vars first: `$env:DATABASE_URL="sqlite:///./test.db"; $env:SECRET_KEY="test"; pytest ...`

`conftest.py` builds the SQLite schema per test and overrides `get_db`. Models use the generic
SQLAlchemy `JSON` type and `CHAR(36)` UUID strings precisely so they run on both MySQL and
SQLite — never switch to MySQL-specific column classes.

**File 2 tests** are separate and need **no DB or OpenAI key** (pure-function + mocked LLM):
```bash
cd mcp_query_server && pip install -r requirements.txt && pytest tests/ -v
```
`test_guard.py` locks the allowlist (SELECT-only, no `leads`, no `password_hash`),
`test_scoping.py` proves tables are rewritten onto the scoped views, and `test_pipeline.py`
mocks the LLM to assert the guard rejects writes and that auth gating holds.

## Architecture

### Roles and access control

Three staff roles plus anonymous public users. Enforcement is centralized in
`app/dependencies/auth.py`:
- `get_current_user` decodes the JWT and loads the `User`. It also enforces the token **`type`**
  (must be `"access"`) and **`ver`** (must equal the user's current `token_version`) — both rides
  on the `is_active` lookup it already does, so the hot path stays one query.
- `require_role(*roles)` is a **dependency factory**; routes declare e.g.
  `Depends(require_role("assistant"))`. **`admin` always passes any `require_role` check**, so
  assistant-scoped routes are automatically available to admins.

**Token lifecycle** (`routes/auth.py`, `core/security.py`): login issues a **15-min access token**
(`type:"access"`) + a **7-day refresh token** (`type:"refresh"`); `POST /api/auth/refresh` mints a
new access token (re-validating `is_active` + `token_version`). Revocation is per-user: bumping
`users.token_version` (via admin `POST /api/admin/users/{id}/revoke-sessions`) invalidates all of
that user's existing tokens — access **and** refresh — instantly. The frontend `apiClient` silently
refreshes on a 401 and retries once (logic in `services/authErrorHandler.js`). File 2 verifies the
same access tokens but does **not** check `token_version` (a revoked token works there until it
expires, ≤15 min — an intentional decoupling).

The load-bearing rule the whole design depends on: **a doctor can only ever see patients
assigned to them.** Every doctor route filters on `Patient.assigned_doctor_id == user.id`
(`routes/doctor.py`); `test_doctor_only_sees_assigned` guards this.

### The public front door (no auth) — `routes/public.py`

- `POST /api/public/checkup` runs the **public risk-tier screener** (`predict_public`, see
  below) over a handful of objective inputs and returns a **Low/Medium/High tier** (`risk_tier`
  0/1/2 + `risk_label` + calibrated `risk_probability` + `recommended_action`) **plus**
  department contact (from `DEPT_*` env vars) and an advice string. It is **not a diagnosis** and
  never names a disease/subtype. Stores **nothing**.
- `POST /api/public/lead` stores a result as a `Lead` **only when `consented=True`**, else 400.
  `leads` is a **separate table** from `patients`; a lead becomes a patient only via conversion.
- Both public endpoints are **rate-limited** per client IP (`app/core/ratelimit.py`, a tiny
  in-memory sliding window — 20/min checkup, 10/min lead). Toggle with `RATE_LIMIT_ENABLED`
  (conftest sets it `false` so tests aren't throttled). In-memory is per-process; a
  multi-instance deployment would need a shared store.

### Two models: clinical (21-feature diagnosis) vs public (risk-tier screener) — `services/ml_service.py`

The two models answer **different questions** and are trained on **different data** with
**disjoint feature sets** — do not conflate them. Both are still `(model, scaler)` tuples
(`model, scaler = joblib.load(...)`).

- **Clinical** — `predict()`, full 21 features (`MODEL_PATH`). Used by staff
  `POST /api/patients/{id}/assess` and by lead conversion. Outputs a 4-class subtype
  (none/angina/CAD/MI) + `probabilities` + `recommended_tests`. The six cardiac features
  `restecg, exang, oldpeak, slope, ca, thal` need an ECG/angiogram and are its **strongest
  predictors**; if *any* is `None`, `_impute_optional()` estimates it from a 0..1 `_risk_score()`
  built off the always-present fields. **Do not "simplify" this to fixed-normal defaults** — that
  masks real risk. A clinician supplying all six skips imputation. `estimated_fields` lists what
  was imputed. This model and the `assessments` table are the lab-confirmed clinical world and are
  **left untouched** by the public flow.
- **Public** — `predict_public()`, a **calibrated risk-tier screener** (same category as
  Framingham/ASCVD), **not** a diagnosis. Trained on the real **Kaggle Cardiovascular Disease
  dataset (~70k rows)** over 10 obtainable objective inputs
  (`PUBLIC_FEATURE_COLUMNS = age, sex, bmi, systolic_bp, diastolic_bp, cholesterol_band,
  glucose_band, smoker, alcohol, physically_active`) — **no cardiac/ECG fields at all**. It is a
  `HistGradientBoostingClassifier` wrapped in `CalibratedClassifierCV` (5-fold isotonic) that
  predicts the binary `cardio` target, then maps the calibrated probability to **3 tiers** at
  cut-points `_PUBLIC_TIER_LOW_MAX = 0.30` / `_PUBLIC_TIER_MED_MAX = 0.55`. Returns
  `{risk_tier (0/1/2), risk_label (Low/Medium/High risk), risk_probability, borderline,
  recommended_action, estimated_fields: []}` — never a `disease_name`/4-class breakdown. The
  `borderline` flag is `True` when the calibrated probability sits within
  `_PUBLIC_TIER_BORDERLINE_BAND = 0.05` of a cut-point (the tier could flip with small input
  changes); the public result UI shows a "near a boundary" note. This is only meaningful *because*
  the model is calibrated. Evaluated with **ROC-AUC /
  PR-AUC / recall, not accuracy** (current hold-out ROC-AUC ≈ 0.81; tiers separate cleanly by
  actual disease rate, ~19% / ~41% / ~79%). This replaced an earlier cardiac-free 4-class model
  that could only hit the ~52% majority-class baseline — risk factors can't recover a subtype that
  the cardiac features *define*.

  **Retrain (deterministic, `random_state=42`), in the backend container:**
  ```bash
  python app/ml/prepare_public_dataset.py   # cleans cardio_train.csv → public_risk_dataset.csv
  python app/ml/train_public_model.py       # → heart_disease_public_model.pkl, prints ROC-AUC/tiers
  ```
  Both CSVs (`app/ml/cardio_train.csv` raw, `app/ml/public_risk_dataset.csv` derived) are
  **git-ignored** like the `.pkl`s — the raw is re-downloadable from Kaggle, the derived is
  reproducible from it.

The frontend reflects the split: the public wizard drives a **separate field set** —
`PUBLIC_STEPS` in `checkupFields.js` (About you / Health numbers / Lifestyle), submitted via
`toPublicPayload` — distinct from the clinical 21-field `STEPS`, which the staff assessment form
keeps using untouched. The public wizard asks `height_cm` + `weight_kg`; the **backend derives
BMI** before calling `predict_public`. Results render through `PublicRiskResult`
(`RiskResult.jsx`), a tier card with a probability bar — never the clinical `CLASS_LABELS`.

### Lead conversion — `routes/leads.py`

`GET /api/leads` (list) and `POST /api/leads/{id}/convert` are both `require_role("assistant")`
(so admins pass too). Convert creates a `Patient` from the lead's contact info, fills age/sex
from the checkup the lead ran, **re-runs the clinical model to preserve that checkup as the
patient's first `Assessment`**, and sets `lead.followed_up = True` so it can't be converted twice.
Because a public lead's `inputs` are now the **disjoint** public schema (BP bands, no cardiac
fields), `_public_inputs_to_clinical()` first **bridges them into the clinical 21-feature schema**
(e.g. `systolic_bp → trestbps`, `cholesterol_band → chol` proxy, BMI/smoking/activity carry over)
and leaves the six cardiac fields `None` so clinical `_impute_optional()` fills them — never fixed
defaults. The bridge is detected by the presence of the `systolic_bp` key, so old-format leads
still pass straight through. The public tier itself stays in `leads`
(`predicted_class = risk_tier`, `risk_level = tier label`, no `disease_name`); it is **not** copied
into `assessments.predicted_class`, which remains the clinical 0–3 encoding.

**Provenance:** the first assessment built from a converted lead stamps an `inputs["_provenance"]`
block (`derived_from` = `"public_screening"` vs `"clinical_input"`, the `proxied_fields`, the
`estimated_fields`, and a clinician note) so proxied screening values are never mistaken for
measured data. It rides inside the existing `inputs` JSON — **no schema migration**. The proxy
constants (`CHOL_BAND_TO_MGDL`, `GLUC_BAND_TO_FBS`, `_THALACH_AGE_FACTOR`) are named at the top of
`leads.py` so they're auditable in one place. The **doctor** assessments endpoint
(`GET /api/doctor/patients/{id}/assessments`) surfaces `provenance` + `estimated_fields`, and
`PatientDetail.jsx` renders an **Assessment history** panel (doctor-only, ownership-scoped) that
badges public-screening assessments in amber. Don't weaken that endpoint's doctor-only scoping to
show history to other roles — that needs a separate, properly-scoped endpoint.

### Staff write paths — forms only

All writes go through validated form endpoints: `routes/patients.py` (assistant CRUD, search,
run assessment, monitoring toggle via `POST /api/patients/{id}/monitor`), `routes/admin.py`
(assign patient→doctor, create + **list** staff via `GET/POST /api/admin/staff`, per-staff
profile via `GET /api/admin/staff/{id}` — for doctors it includes their assigned patients —
leads, clinic-wide monitoring), `routes/leads.py` (convert).
There is **no AI-driven write path** anywhere. `routes/auth.py` is **login only** — no public
signup (`test_no_public_signup_endpoint` asserts `/api/auth/signup` → 404). The first admin is
bootstrapped by `seed_admin.py`; further staff via `POST /api/admin/staff`.

### Monitoring — `services/monitoring.py`

Two complementary sources feed the Monitoring section:
- `flag_worsening_patients(db, doctor_id=None)` — **automatic**: flags patients whose
  `predicted_class` increased between their last two assessments.
- `monitored_patients(db, doctor_id=None)` — **manual**: patients staff explicitly shifted in
  via the `patients.is_monitored` flag (with `monitored_reason` / `monitored_at`). Toggled by
  `POST /api/patients/{id}/monitor` (`{monitored, reason}`, assistant + admin); clearing the flag
  also clears the reason. Doctors can **see** monitored patients but cannot toggle them.

Both take `doctor_id` (scope to one doctor) or `None` (clinic-wide, admin). The admin
(`/api/admin/monitoring`) and doctor (`/api/doctor/monitoring`) endpoints both return
`{"monitored": [...], "flagged": [...]}`. Read-only, no AI.

Both functions use a **constant-query strategy** (fetch patients, then one `IN (...)` query for
all their assessments newest-first, then stitch in Python) — **do not reintroduce a per-patient
assessment query inside the loop** (the old N+1 pattern). `test_monitoring.py` has a regression
guard that counts queries; it binds the counter to `db.get_bind()` (the test session's engine),
**not** `app.database.engine`, because conftest uses its own separate engine.

### Audit logging — `services/audit.py` + `audit_logs` table

File 1 records **who did what to which patient record, and when** (File 2 has its own audit log;
this is File 1's). `record_audit(db, actor, action, target_type, target_id, request)` writes one
`audit_logs` row. Two load-bearing rules:
- **Metadata only, never PII** — store the action verb (`patient.view`, `patient.update`,
  `assessment.create`, `lead.convert`, `auth.login_success/_failure`), the actor's id+role, the
  target's type+id, and the client IP. **Never** patient names, contact info, or assessment inputs.
  The audit trail must not become a second store of PII to secure.
- **Fail-open** — `record_audit` commits its own row and swallows any error (logs it), so an audit
  fault can never break patient care. A stricter system would fail-closed; this project fails open
  by choice.

Reads are audited too (viewing a chart is an auditable event), so GET routes call it, not just
mutations. Calls are **explicit in each route** (not middleware — middleware can't reliably know
which patient/user a request touched); the accepted tradeoff is that a new sensitive route must
remember to call `record_audit`. Admins read the trail via `GET /api/admin/audit`
(`?target_id=` answers "who accessed patient X?"). `audit_logs` is **not** part of File 2's
read-only surface — keep it off the `v_*` views and the allowlist.

### Database models — `models/db_models.py`

`users`, `patients`, `assessments`, `leads`, `audit_logs`. UUID PKs are `String(36)` (`str(uuid.uuid4())`),
JSON columns use the generic `JSON` type, timestamps use `server_default=func.now()`.
`Base.metadata.create_all()` runs on startup in `main.py` — no migration tool. For columns
added after a table first existed, `main.py` runs a guarded `_ensure_column()` ALTER on
startup **for MySQL only** (it checks `information_schema` since MySQL lacks
`ADD COLUMN IF NOT EXISTS`); SQLite test DBs get new columns from the model via `create_all`.
This is how `assessments.estimated_fields` (which cardiac fields were imputed),
`leads.converted_patient_id` (the patient a lead became), and `patients.is_monitored` /
`monitored_reason` / `monitored_at` (manual monitoring flag) were added. `_ensure_column` is only
for **columns added to an existing table** — a whole new table (e.g. `audit_logs`) is created by
`create_all` on next startup with no migration entry. List endpoints take `limit`/`offset`;
unhandled errors hit a global handler that logs and returns a clean 500.

**These table/column names are an API contract for File 2** — it hardcodes a read-only allowlist
against `patients`, `assessments`, and `users` (name/role/id only); never `leads` or
`users.password_hash`. Keep names stable.

### Read-only surface for File 2 — `backend/db/readonly_setup.sql`

The allowlist is enforced at the **database layer**, not just in code. The SQL file creates
three views — `v_staff` (no `password_hash`), `v_patients` (incl. the `is_monitored` /
`monitored_reason` / `monitored_at` monitoring fields), `v_assessments` (verdict columns +
`estimated_fields`, no JSON blobs) — and a least-privilege `clinic_readonly` user with `SELECT`
on **the views only**. That account has no base-table grants, so it physically cannot read
`leads` or `password_hash` (verified: `ERROR 1142` on both). File 2 should connect as
`clinic_readonly` and query the `v_*` views. Re-apply the file anytime (it's idempotent) after
schema changes — and keep `backend/db/schema_manifest.json` (the machine-readable column/enum
contract File 2 loads to ground its NL→SQL) in sync with it. See **`FILE2_READINESS.md`** for
the full connection guide, isolation proof, and suggested File-2 shape. The backend's
`GET /health` returns `200`/`503` with DB connectivity for readiness polling, and `GET /livez`
always returns `200` (process liveness, never touches the DB). The **platform health check must
use `/livez`**: gating it on `/health` lets a DB outage take down even the DB-free public
screener. If the DB is unreachable at startup, the lifespan handler retries, then serves in
degraded mode (DB routes return 503, the public checkup still works). CORS origins come
from the `ALLOWED_ORIGINS` env var (comma-separated, defaults to the local dev frontend).

### File 2 — the read-only NL→SQL query server — `mcp_query_server/`

A **separate FastAPI service** (port 8100, its own `docker-compose` service and `.env`) that
lets a logged-in **doctor or admin** ask a plain-English question about patients/assessments.
It reuses File 1's database and JWTs (so `SECRET_KEY`/`ALGORITHM` must match) but connects as
the least-privilege `clinic_readonly` user. Defence in depth, in order:

1. **NL→SQL** (`app/pipeline.py`) — a deterministic **LangGraph** graph (`generate_sql → guard`,
   then `END`), `ChatOpenAI` (`gpt-4o-mini`, `temperature=0`). No autonomous tool loop. The
   system prompt exposes only the allowlisted tables/columns from `app/schema_catalog.py`.
2. **Guard** (`app/guard.py`) — rejects anything that isn't a single `SELECT`: blocks write/DDL
   keywords, `SELECT *`, SQL comments, `INTO OUTFILE`/`LOAD_FILE`, and any table/column not on
   the allowlist (so `leads` and `users.password_hash` are unreferenceable). Runs **before**
   scoping, against the clean logical schema.
3. **Scoping** (`app/scoping.py`, "option A") — after the guard passes, table names are rewritten
   onto views. Doctors are routed through **per-doctor views** (`v_patients_<id>` /
   `v_assessments_<id>`) that filter on `assigned_doctor_id`; admins onto the shared `v_*` views.
   The LLM is **never** trusted to add the doctor filter — `main.py` rewrites the SQL itself.
4. **DB grants** (`mcp_query_server/db/scoping_grants.sql`) — adds only `CREATE VIEW`/`SHOW VIEW`
   to `clinic_readonly`; still **no base-table access**, so per-doctor views can only be built
   over the `v_*` surface it can already read. A total guard bypass still hits `ERROR 1142` on a
   secret.
5. **Auth** (`app/auth.py`) — only `doctor`/`admin` JWTs pass; `assistant`/public get `403`.
6. **Audit** (`app/audit.py`) — every request appends a JSON line (question, generated SQL,
   scoped SQL, guard reason, row count, timings) to `AUDIT_LOG_FILE`.

`POST /mcp/call` returns the **pre-scoping** `sql` (for transparency) plus `columns`/`rows`/
`row_count`/`exec_time_ms`; `GET /mcp/tools` lists the single `query_clinic` tool. Setup order
and the isolation proof are in `mcp_query_server/README.md` and `FILE2_READINESS.md`; the full
decision-by-decision narrative for **both** files is in `PROJECT_GUIDE.md`.

### Frontend — `frontend/src`

React + Vite + **Tailwind via CDN**. The design system lives in `index.html`: a `tailwind.config`
script defines the **`brand` rose palette** and the **Inter** font, and a
`<style type="text/tailwindcss">` block defines reusable classes — `.card`, `.input`, `.label`,
`.btn-primary`, `.btn-ghost`, `.btn-dark`, `.badge`, `.chip`. Use these instead of repeating
utility strings. The palette is intentionally rose/slate — **no purple/violet**; rose is reserved
for primary actions, branding and severe/emergency states.

Shared components worth knowing before editing pages:
- `components/Brand.jsx` — heart logo + wordmark (`HeartIcon` export).
- `components/CheckupField.jsx` — renders one checkup field (label, input/select, help text,
  normal range, live green/amber/red border). Used by **both** the public wizard and the staff
  assessment form — edit field rendering here, once.
- `components/LeadsPanel.jsx` — leads list + convert button; reused by the admin **and**
  assistant dashboards.
- `components/RiskResult.jsx` — `CLASS_LABELS` maps the model's classes 0–3 to human-readable
  outcomes ("No heart disease", "Mild risk — Angina", …); never surface raw "Class 0–3". Also
  holds `TEST_INFO`, plain-language blurbs for each recommended test.
- `components/Toast.jsx` — `ToastProvider` (wraps the app in `main.jsx`) + `useToast()` hook;
  call `toast("Saved")` / `toast(msg, "error")` for transient confirmations.
- `components/Skeleton.jsx` — `Skeleton` + `SkeletonRows` shimmer placeholders for loading states.

`services/checkupFields.js` is the **single source** of the 21-field config — each field carries
`label`, ranges, `help`, a `status(value)` thresholding function (border colour), and an
`optional` flag. It exports `STEPS` (4 wizard groups; the "Cardiac" group is marked
`clinicalOnly: true` so the public wizard filters it out — see the two-models section),
`INITIAL_PUBLIC` (all blank), `DEFAULTS` (staff convenience), `initialFromPatient(patient)`
(prefills age/sex from the record, leaves the rest blank — this fixed the "dummy prefill" bug),
and `toPayload` (empty → `null`, else int/float coercion).

Routing: public checkup at `/`, login at `/login`, staff at `/staff/{assistant,doctor,admin}`,
patient profile at `/staff/patients/:id` (`PatientDetail` — also holds the monitoring toggle
card and the full edit form for name/age/phone/email/notes), and per-staff profile at
`/staff/admin/staff/:id` (`StaffDetail`, admin-only). In the
admin dashboard, Staff and Patient rows are clickable and navigate to those detail pages.
The **Ask DB** page (`pages/AskDb.jsx`, route `/staff/ask`, doctor/admin only, linked in
`Navbar`) is the File-2 client: it posts questions to the query server via
`services/mcpClient.js` (base URL from `VITE_MCP_URL`, default `http://localhost:8100`; on 401 it
logs out like `apiClient`) and renders the generated SQL plus the result table.
`authService.js` stores JWT + role in `localStorage`; `apiClient.js`
attaches the bearer token and, on 401, logs out and redirects to `/login` **only** from
`/staff/*` paths. `ProtectedRoute` takes an optional `role` (admins bypass). `Login.jsx` routes
by role via `authService.dashboardFor(role)`.

## Key constraints

- MySQL everywhere: PyMySQL, `CHAR(36)` UUIDs, generic `JSON`, `pool_pre_ping=True`. Models must
  also run on SQLite for tests — no MySQL-only column types.
- Keep the optional-field **imputation** in `ml_service.py`; don't replace it with fixed defaults.
- ML library versions must match the `.pkl` (scikit-learn 1.8 / numpy 2.x); the `.pkl` is a
  `(model, scaler)` tuple; never change `FEATURE_COLUMNS` order/names.
- Doctor endpoints must always filter by `assigned_doctor_id == current_user.id`.
- `/api/auth/signup` must not exist; leads require explicit consent; `leads` stays separate from
  `patients`; staff emails need a real TLD.
- Department contact (`DEPT_*`) must be returned by `/api/public/checkup` and
  `/api/public/department`, including the emergency number.
- Audit logging is **metadata-only and fail-open** — never log patient PII; never let an audit
  failure raise. New sensitive routes must call `record_audit` explicitly.
- Keep the monitoring service **constant-query** (no per-patient assessment query in a loop); keep
  public tiers (0/1/2) out of `assessments.predicted_class` (clinical 0–3) — they live in `leads`.
