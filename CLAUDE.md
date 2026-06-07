# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A cardiology clinic platform that wraps the existing heart-disease ML model. It is
**"File 1 of 2"** — File 2 (a read-only natural-language MCP query server) is a
separate component and is deliberately **not** in this repo. File 1 only defines the
schema File 2 will later read. Do not add any MCP / LangChain / LLM / AI-write code here.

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
- Two model files in `backend/app/ml/`, both **git-ignored** (`*.pkl`) and both `(model, scaler)`
  tuples — always `model, scaler = joblib.load(...)`:
  `heart_disease_multiclass_model.pkl` (clinical, 21 features; copy in from the heart-disease
  project) and `heart_disease_public_model.pkl` (cardiac-free, 15 features; regenerate with
  `python app/ml/train_public_model.py`). See the two-models section below.
- `backend/app/core/config.py` has **no defaults** for `DATABASE_URL` / `SECRET_KEY`;
  they must come from `backend/.env` or environment variables, or import fails.

## Running locally

**With Docker (full stack: MySQL + backend + frontend):**
```bash
cp backend/.env.example backend/.env       # set SECRET_KEY, DEPT_* values
docker compose up -d --build
docker compose exec backend python seed_admin.py   # first admin: admin@clinic.com / admin12345
docker compose exec backend python seed_data.py    # optional: demo patients + assessments (pw demo12345)
# Read-only surface for File 2 (views + least-privilege user), idempotent:
Get-Content -Raw backend/db/readonly_setup.sql | docker compose exec -T mysql mysql -uroot -prootpass clinicdb
```
Frontend → http://localhost:3000, API docs → http://localhost:8000/docs.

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

## Architecture

### Roles and access control

Three staff roles plus anonymous public users. Enforcement is centralized in
`app/dependencies/auth.py`:
- `get_current_user` decodes the JWT and loads the `User`.
- `require_role(*roles)` is a **dependency factory**; routes declare e.g.
  `Depends(require_role("assistant"))`. **`admin` always passes any `require_role` check**, so
  assistant-scoped routes are automatically available to admins.

The load-bearing rule the whole design depends on: **a doctor can only ever see patients
assigned to them.** Every doctor route filters on `Patient.assigned_doctor_id == user.id`
(`routes/doctor.py`); `test_doctor_only_sees_assigned` guards this.

### The public front door (no auth) — `routes/public.py`

- `POST /api/public/checkup` runs the **cardiac-free PUBLIC model** (`predict_public`, see
  below) and returns the result **plus** department contact (from `DEPT_*` env vars) and an
  advice string. Stores **nothing**.
- `POST /api/public/lead` stores a result as a `Lead` **only when `consented=True`**, else 400.
  `leads` is a **separate table** from `patients`; a lead becomes a patient only via conversion.
- Both public endpoints are **rate-limited** per client IP (`app/core/ratelimit.py`, a tiny
  in-memory sliding window — 20/min checkup, 10/min lead). Toggle with `RATE_LIMIT_ENABLED`
  (conftest sets it `false` so tests aren't throttled). In-memory is per-process; a
  multi-instance deployment would need a shared store.

### Two models: clinical (21-feature) vs public (cardiac-free) — `services/ml_service.py`

The six cardiac features `restecg, exang, oldpeak, slope, ca, thal` need an ECG/angiogram and
are the model's **strongest predictors**. There are **two models**, both `(model, scaler)`
tuples:

- **Clinical** — `predict()`, full 21 features (`MODEL_PATH`). Used by staff
  `POST /api/patients/{id}/assess` and by lead conversion. If *any* cardiac field is `None`,
  `_impute_optional()` estimates it from a 0..1 `_risk_score()` built off the always-present
  fields. **Do not "simplify" this to fixed-normal defaults** — that masks real risk. A
  clinician supplying all six skips imputation. `estimated_fields` lists what was imputed.
- **Public** — `predict_public()`, 15 features (`PUBLIC_FEATURE_COLUMNS`, `PUBLIC_MODEL_PATH`).
  Used by `POST /api/public/checkup`. It was *trained without* the cardiac fields, so it never
  needs them and returns `estimated_fields: []`. Trade-off: it reliably separates
  disease-vs-no-disease (the public-triage boundary) but subtypes weakly — an honest cost of
  not having ECG/angiogram data. Retrain with `python app/ml/train_public_model.py` (in the
  backend container; uses `app/ml/heart_disease_real_patients.csv`, deterministic).

The frontend cooperates: the public wizard **skips the cardiac step entirely** (the step is
flagged `clinicalOnly: true` in `checkupFields.js`; `PublicCheckup.jsx` filters it out). The
staff assessment form still shows all fields and relies on clinical imputation when blank.

### Lead conversion — `routes/leads.py`

`GET /api/leads` (list) and `POST /api/leads/{id}/convert` are both `require_role("assistant")`
(so admins pass too). Convert creates a `Patient` from the lead's contact info, fills age/sex
from the checkup the lead ran, **re-runs the model to preserve that checkup as the patient's
first `Assessment`**, and sets `lead.followed_up = True` so it can't be converted twice.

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

### Database models — `models/db_models.py`

`users`, `patients`, `assessments`, `leads`. UUID PKs are `String(36)` (`str(uuid.uuid4())`),
JSON columns use the generic `JSON` type, timestamps use `server_default=func.now()`.
`Base.metadata.create_all()` runs on startup in `main.py` — no migration tool. For columns
added after a table first existed, `main.py` runs a guarded `_ensure_column()` ALTER on
startup **for MySQL only** (it checks `information_schema` since MySQL lacks
`ADD COLUMN IF NOT EXISTS`); SQLite test DBs get new columns from the model via `create_all`.
This is how `assessments.estimated_fields` (which cardiac fields were imputed),
`leads.converted_patient_id` (the patient a lead became), and `patients.is_monitored` /
`monitored_reason` / `monitored_at` (manual monitoring flag) were added. List endpoints take
`limit`/`offset`; unhandled errors hit a global handler that logs and returns a clean 500.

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
`GET /health` returns `200`/`503` with DB connectivity for readiness polling; CORS origins come
from the `ALLOWED_ORIGINS` env var (comma-separated, defaults to the local dev frontend).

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
