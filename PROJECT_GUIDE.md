# Cardiology Clinic Platform — The Complete Guide

> A from-scratch, decision-by-decision walkthrough of this project: what it is, how it's
> built, **why** each choice was made (and what was rejected), and every real problem hit
> while getting it running. Read top to bottom to understand the whole thing; jump to
> Part 8 for a file map or Part 7 for "how do I run/fix it".
>
> **The project is now complete — both files are built.** Parts 1–9 cover **File 1** (the
> clinic app + database). **Parts 10–16 cover File 2** (the read-only natural-language query
> server), from first principles to the advanced trade-offs. **Part 17 is an interview-prep
> pack** — a 2-minute pitch plus the questions you're most likely to be asked, with answers.
> If you read only one thing the night before an interview, read Part 0's concept primer
> (Part 10.1) and Part 17.
>
> **Parts 18–23 are "Phase Three"** — work done *after* both files were complete: rebuilding the
> public self-checkup into a calibrated **risk-tier screener** on a real 70k-patient dataset, and
> four accountability/quality hand-offs (a *borderline* honesty flag, data **provenance**,
> **audit logging**, and an N+1 performance fix). Each is written as Decision → Why → Benefit →
> Feature. If a fact in Parts 1–17 disagrees with Parts 18–23, **Parts 18–23 win** (they're newer).
>
> **Parts 24–28** continue the hardening: the token lifecycle, frontend tests, model-evaluation
> graphs and database concurrency. **Part 29** is about running it in production: the $0 hosting
> stack, the July 2026 outage that made the backend survive a missing database, and the December
> 2026 move from Aiven to TiDB Cloud Starter after Aiven ended free MySQL.

---

## Part 0 — How to read this

The project has two layers of documentation:
- **`CLAUDE.md`** — the terse operating manual (constraints, commands, gotchas).
- **`PROJECT_GUIDE.md`** (this file) — the *narrative*: the reasoning and history behind
  what `CLAUDE.md` states as fact.

If `CLAUDE.md` says "do X," this file explains *why X and not Y*.

---

## Part 1 — The big picture

### What this is
A **cardiology clinic platform**. It has two faces:
1. A **public, no-login self-checkup** — anyone answers a short questionnaire and gets an
   instant heart-health estimate from a machine-learning model, plus the department's
   contact info. They can optionally consent to be saved as a **lead** for follow-up.
2. A **staff portal** behind login with three roles — **assistant** (front desk: registers
   and manages patients, runs assessments, converts leads), **doctor** (read-only view of
   *only their assigned patients* + a "risk getting worse" monitor), and **admin** (assigns
   patients to doctors, manages staff, sees everything).

### Why "File 1 of 2"
This was built from two specs that deliberately split the work:
- **File 1** (`backend/` + `frontend/`) — the whole clinic app + database schema.
- **File 2** (`mcp_query_server/`) — a *read-only natural-language query server* (an MCP
  server) that lets staff ask questions in English and get answers from the database.

**Decision: keep File 2 as a separate service, not woven into File 1.** Why — File 1 is the
source of truth (all writes go through validated forms), and File 2 is a *read-only* consumer.
Mixing an AI-driven query layer into the CRUD app would blur the "no AI writes anything"
guarantee the clinic domain needs. Keeping them apart means File 2 can be deployed, rate-limited,
audited, and *secured* independently — and it connects to the database as a different, weaker
user. File 1's only obligation to File 2 is a **stable schema** (the view names/columns File 2
queries). Both now live in one repo as sibling services, but they share nothing but that schema
contract and the JWT signing key. **File 2's full story is Parts 10–16.**

### The domain rule everything hinges on
**A doctor can only ever see patients assigned to them.** This single rule shapes the auth
design, the database (`patients.assigned_doctor_id`), every doctor endpoint, and the future
File 2 (which must enforce the same scoping at query time). If you remember one thing, it's
this.

---

## Part 2 — Foundations: the stack and why

This project *extends an existing heart-disease predictor* — a FastAPI service wrapping a
scikit-learn model saved as a `(model, scaler)` tuple in a `.pkl`. The clinic platform reuses
that model unchanged and builds a clinic around it.

| Choice | Why | What was rejected |
|---|---|---|
| **FastAPI** | Async, Pydantic validation, auto OpenAPI docs; matches the original predictor | Flask/Django — heavier or less typed |
| **MySQL** (PyMySQL) | The spec mandated migrating from Postgres to MySQL | Postgres (original), SQLite (used only for tests) |
| **`CHAR(36)` UUIDs** | MySQL has no native UUID type; `str(uuid.uuid4())` is portable | Postgres `UUID` type — doesn't exist in MySQL and breaks on SQLite |
| **Generic `JSON` column** | Works on **both** MySQL and SQLite, so tests run without MySQL | Postgres `JSONB` — MySQL-only would break the SQLite test path |
| **React + Vite + Tailwind via CDN** | Fast dev, no PostCSS build step; the CDN compiles Tailwind in-browser | A full Tailwind build pipeline — unnecessary for this size |
| **JWT in localStorage** | Simple stateless auth matching the original project | Server sessions — more infra for no benefit here |

**Why portability to SQLite matters so much:** the test suite runs on SQLite so CI needs no
MySQL. That single requirement forced two decisions — `CHAR(36)` over native UUID, and generic
`JSON` over `JSONB`. Any MySQL-only column type would silently break the tests.

---

## Part 3 — Architecture deep-dive

### Backend layering (`backend/app/`)
```
core/        config (env-driven settings) + security (JWT, bcrypt hashing)
database.py  engine + SessionLocal + get_db() dependency
models/      SQLAlchemy ORM tables (users, patients, assessments, leads)
schemas/     Pydantic request/response shapes (validation boundary)
dependencies/auth.py  get_current_user + require_role factory
services/    ml_service (prediction + imputation), monitoring (risk trends)
routes/      auth, public, patients, doctor, admin, leads  (the HTTP surface)
main.py      app wiring: create_all(), CORS, include routers
```
This is a deliberate **layered** design: routes are thin (validate → call service/DB →
return), business logic lives in `services/`, and the DB shape lives in `models/`. A future
maintainer can change a route without touching the model, or swap the model without touching
routes.

### Authentication & roles (`dependencies/auth.py`)
- `get_current_user` decodes the JWT and loads the `User`.
- `require_role(*roles)` is a **dependency factory** — it returns a checker that 403s anyone
  whose role isn't allowed. Crucially, **admin passes every check**, so "assistant-only"
  routes are automatically admin-accessible. This avoids listing `("assistant", "admin")`
  everywhere.

**Why a factory and not a decorator or middleware:** FastAPI's `Depends()` system composes
cleanly — `Depends(require_role("doctor"))` is declarative, testable, and shows up in the
OpenAPI docs. Middleware would be global and clumsy; manual checks in each route would be
repetitive and easy to forget.

### The data flow for a public checkup
1. Browser posts 21 features to `POST /api/public/checkup` (no auth).
2. `CheckupRequest` validates ranges; the 6 cardiac fields may be `null`.
3. `ml_service.predict()` **estimates any missing cardiac fields** (see Part 4, the big bug),
   assembles the feature vector in the fixed `FEATURE_COLUMNS` order, scales, predicts.
4. The route adds department contact + an advice string and returns it. **Nothing is stored.**
5. If the user consents, `POST /api/public/lead` stores a `Lead` (separate from patients).

### Why `leads` is a separate table from `patients`
A lead is an *anonymous, consented* contact from the public checkup. A patient is a *clinically
onboarded* record. Keeping them separate means: (a) PII from un-onboarded leads never mixes
into the patient table, (b) File 2's read allowlist can exclude `leads` wholesale, and (c)
"converting" a lead is an explicit, auditable staff action — not an accident.

---

## Part 4 — The build journey (chronological, with the reasoning)

### Stage 1 — Scaffolding File 1 from the spec
Built the full tree as a **sibling directory** (`../clinic-platform`), not inside the
heart-disease repo.
**Why a sibling:** it's a self-contained project (its own Docker, CI, deps, git ignore) that
only *borrows* the model `.pkl`. Nesting it inside the heart-disease git repo would entangle
two unrelated projects' history. Copied the `.pkl` in; everything else is fresh.

**Two deliberate deviations from the spec**, both bug-fixes:
- Added `bcrypt==4.0.1`. The spec pinned `passlib[bcrypt]` but left bcrypt unpinned; modern
  bcrypt removed the `__about__` attribute passlib 1.7.4 reads, which crashes the first
  password hash. (This exact bug had bitten the sibling heart-disease project.)
- Added `pydantic[email]`. The schemas use `EmailStr`, which needs `email-validator`; the
  spec's requirements omitted it, which would crash on import.

Verified: 18 backend tests pass on SQLite, frontend builds clean.

### Stage 2 — Running it: four real problems, four decisions
Getting `docker compose up` to actually serve the app surfaced a chain of issues:

1. **Docker engine was down.** Started Docker Desktop and *polled* for the Linux engine
   pipe to come up before continuing — rather than guessing a fixed sleep.

2. **Host port 3306 was taken** by a local `mysqld`. **Decision: remap the container's host
   port to `3307:3306`** rather than stop the user's other MySQL. Why — stopping someone
   else's database is destructive and presumptuous; the backend talks to MySQL over the
   Docker *network* (`mysql:3306`), so the host-port remap is invisible to the app. Least
   disruption, zero risk.

3. **The model wouldn't load** — `ModuleNotFoundError: No module named '_loss'`. Root cause:
   the `.pkl` was created with **scikit-learn 1.8 / numpy 2.x**, but the spec pinned
   `scikit-learn==1.3.2 / numpy==1.24.4`, far too old to unpickle it.
   **Decision: bump the pins to match the model's environment** (`scikit-learn==1.8.0`,
   `numpy==2.4.6`, `scipy==1.17.1`, `pandas>=2.2.2`) and drop the unused, now-incompatible
   `imbalanced-learn`.
   **Why not the alternatives:** downgrading the model (re-pickling with old sklearn) would
   mean retraining or risky surgery on an artifact we don't own; pinning *up* to the known-good
   versions is reproducible and exactly what produced the file. Rebuilt the backend image.

4. **The seeded admin couldn't log in** — 422 on `admin@clinic.local`. Root cause:
   `email-validator` (behind `EmailStr`) rejects reserved domains like `.local`.
   **Decision: seed `admin@clinic.com`** (a real TLD).
   **Why not loosen validation** (a custom email type that allows `.local`): real clinic staff
   use real email domains; weakening validation to accommodate a fake domain is the wrong
   trade. A real TLD is simpler and correct. Updated the README/CLAUDE.md references.

After these four, login + checkup + the full stack worked end-to-end.

### Stage 3 — Making the public checkup honest and understandable
The first working version had three UX problems a real user would trip on:

- **Every field was pre-filled** with dummy values (`50 / Male / 25 …`). A real person might
  submit defaults without realizing. **Decision: required fields start *blank*; the user must
  enter their own.** The advanced *cardiac* fields stayed defaulted at first because a layperson
  won't have ECG/angiogram numbers (this evolved further in Stage 5).

- **No explanations or normal ranges.** Added per-field help text and a healthy range to each
  field (e.g. BMI → "Healthy: 18.5–24.9"). All this metadata lives in **one place**
  (`services/checkupFields.js`) so it can't drift between the public and staff forms.

- **Live color-coded borders.** As you type, a field's border turns green/amber/red by a
  per-field `status(value)` threshold function. **Why encode thresholds as functions in the
  config** rather than hardcode in the component: they're easy to tune and shared by both forms.

- **The result said "Class 0/1/2/3."** That's the model's internal label — meaningless to a
  patient. **Decision: map them to human-readable outcomes** ("No heart disease", "Mild risk —
  Angina", …) in `RiskResult.jsx`'s `CLASS_LABELS`, sort the breakdown highest-first, and add a
  heading explaining the percentages are "estimated chance of each outcome."

### Stage 4 — The full UI overhaul
The user wanted a big visual improvement and explicitly **no purple/violet**, "natural and
user-friendly." **Decision: a warm rose + slate palette** (the user picked it from options),
because rose ties to the cardiology/heart theme while staying calm, with rose reserved for
primary actions and *severe/emergency* states.

**Decision: build a real design system rather than restyle ad hoc.** In `index.html` the
Tailwind CDN config defines a `brand` (rose) palette + the Inter font, and a
`<style type="text/tailwindcss">` block defines reusable classes (`.card`, `.input`, `.label`,
`.btn-primary`, …). Every page then composes those classes. **Why** — consistency (one place
to change the look), less markup, and it makes new pages trivial. Added shared components:
`Brand` (logo), and later `CheckupField` and `LeadsPanel`.

### Stage 5 — The big correctness bug: optional fields masking risk
**Symptom the user caught:** a clearly high-risk person was shown "No Heart Disease."

**Root cause:** the 6 cardiac fields (`ca`, `thal`, `oldpeak`, `exang`, `slope`, `restecg`) are
the model's **strongest** predictors. The public form sent them as fixed *normal* values — so
the model saw "clean angiogram + clean ECG" for everyone and overrode the risk implied by age,
blood pressure, cholesterol, and chest pain.

**The fix (what the user asked for — derive them from the other answers):**
- Schema: the 6 fields became `Optional` (default `None`).
- `ml_service._risk_score()` builds a 0–1 risk estimate from the always-present fields
  (age, sex, chest-pain type, BP, cholesterol, fasting sugar, max heart rate, family history,
  smoking, BMI, activity, stress). `_impute_optional()` maps that score onto each missing
  field (high score → narrowed vessels, reversible defect, high ST depression, exercise
  angina, abnormal ECG). If a clinician supplies real values, estimation is skipped.
- Frontend: the public form leaves these blank ("Not sure"); `toPayload` sends `null`.

**Why a heuristic and not the "more correct" options:**
- *Retraining a model without those 6 features* is the statistically cleanest fix — but it's a
  much bigger change to an artifact shared with the other project, and the user explicitly
  asked to "take the values of the optional fields according to the rest of the fields."
- *Assuming normal* (the original behavior) is simply wrong — it hides real risk.
- The heuristic is transparent, tunable, and strictly better than normal-defaults. It's
  flagged in the code and docs as a heuristic, with retraining noted as a future option.

Verified the gradient: severe profile → Severe/MI 74%, moderate → Mild/Angina 53%, healthy →
No disease 91%.

### Stage 6 — Admin staff list, lead conversion, and the prefill fix
Three requests in one pass:
- **Admin "see all staff + positions"** → `GET /api/admin/staff` + a staff table with role
  badges in the admin dashboard.
- **Convert leads → patients (admin *or* assistant)** → new `routes/leads.py` with
  `GET /api/leads` and `POST /api/leads/{id}/convert`, both `require_role("assistant")` (admin
  passes). Convert copies contact info, fills age/sex from the lead's checkup, **re-runs the
  model to preserve that checkup as the patient's first assessment**, and marks the lead
  `followed_up`. Surfaced via a shared `LeadsPanel` in both the admin and assistant dashboards.
- **Assistant assessment form prefilled with dummy data** → `initialFromPatient()` prefills
  only what the record knows (age, sex) and leaves the rest blank; the staff form now validates
  required fields like the public one.

**Decision: extract `CheckupField` and `LeadsPanel` shared components** instead of duplicating.
Why — the public checkup and staff assessment render the same fields; the admin and assistant
both list/convert leads. One component each = one place to fix bugs and keep behavior identical.

---

## Part 5 — Decision log (quick reference)

| Decision | Chosen | Rejected & why |
|---|---|---|
| Where to build | Sibling `../clinic-platform` | Inside heart-disease repo — entangles two projects |
| How to run | Docker (MySQL+API+web) | Local SQLite run — wouldn't exercise the real MySQL stack |
| Port 3306 conflict | Remap host → 3307 | Stop the user's `mysqld` — destructive, presumptuous |
| sklearn mismatch | Pin up to 1.8 / numpy 2 | Downgrade/re-pickle model — risky, not our artifact |
| Admin email | Real TLD `admin@clinic.com` | Loosen `EmailStr` to allow `.local` — wrong trade-off |
| Cardiac fields | Estimate from risk score | Assume normal (hides risk); retrain (bigger, future) |
| Public form defaults | Required start blank | Pre-filled dummy values — users submit them blindly |
| Styling | Shared design system | Ad-hoc per-page styles — drift and duplication |
| Repeated UI | Shared components | Copy-paste — bugs fixed in one place only |
| bcrypt | Pin `==4.0.1` | Unpinned — breaks passlib on modern bcrypt |

---

## Part 6 — The frontend in depth

- **Design system** lives in `index.html` (Tailwind config + component classes). No
  purple/violet; rose = primary/severe, slate = neutrals.
- **`services/checkupFields.js`** is the single source of the 21-field config: labels, ranges,
  `help`, `status()` thresholds, `optional` flags, plus `STEPS` (4 wizard groups),
  `INITIAL_PUBLIC` (all blank), `DEFAULTS` (staff), `initialFromPatient()`, and `toPayload`
  (empty → `null`).
- **`components/CheckupField.jsx`** renders one field with all the above — used by both forms.
- **`components/LeadsPanel.jsx`** — leads list + convert — used by admin and assistant.
- **`components/RiskResult.jsx`** — `CLASS_LABELS` turns model classes into outcomes.
- **Auth/routing**: `authService` stores JWT + role; `apiClient` attaches the token and, on
  401, logs out and redirects to `/login` **only** from `/staff/*` (so the public page never
  bounces). `ProtectedRoute` takes an optional `role` (admins bypass). Login routes by role.

---

## Part 7 — Running, testing, and troubleshooting

### Run the full stack
```bash
cp backend/.env.example backend/.env       # set SECRET_KEY, DEPT_*
docker compose up -d --build
docker compose exec backend python seed_admin.py   # admin@clinic.com / admin12345
```
Frontend → http://localhost:3000 · API docs → http://localhost:8000/docs · MySQL on host **3307**.

### Tests (SQLite, no MySQL needed)
```bash
cd backend
DATABASE_URL=sqlite:///./test.db SECRET_KEY=test pytest tests/ -v
```

### Problems you might hit (and the fix)
| Symptom | Cause | Fix |
|---|---|---|
| `compose` can't reach the engine | Docker Desktop not running | Start it, wait for the Linux engine |
| `ports are not available: 3306` | A local MySQL owns 3306 | Already remapped to 3307; or stop the other one |
| `No module named '_loss'` on predict | sklearn/numpy too old for the `.pkl` | Use the pinned `requirements.txt` (sklearn 1.8 / numpy 2) |
| Login 422 on `*.local` email | `EmailStr` rejects reserved TLDs | Use a real domain (e.g. `.com`) |
| UI changes don't show | Tailwind config cached / bind-mount inotify | Hard-refresh; `usePolling` is on for hot-reload |

---

## Part 8 — File map

**Backend**
- `app/main.py` — wiring (create_all, CORS, routers).
- `app/core/config.py` — env settings (no defaults for `DATABASE_URL`/`SECRET_KEY`).
- `app/core/security.py` — bcrypt hashing + JWT encode/decode.
- `app/database.py` — engine (`pool_pre_ping`), `get_db`.
- `app/models/db_models.py` — `users`, `patients`, `assessments`, `leads`.
- `app/schemas/` — `auth`, `patient`, `checkup` (cardiac fields Optional), `lead`.
- `app/dependencies/auth.py` — `get_current_user`, `require_role`.
- `app/services/ml_service.py` — `predict` + `_risk_score`/`_impute_optional`.
- `app/services/monitoring.py` — `flag_worsening_patients`.
- `app/routes/` — `auth`, `public`, `patients`, `doctor`, `admin`, `leads`.
- `seed_admin.py` — bootstrap the first admin.
- `tests/` — `conftest`, `test_auth`, `test_public_checkup`, `test_patients`, `test_roles`.

**Frontend** (`frontend/src/`)
- `App.jsx`, `main.jsx` — routing + mount.
- `components/` — `Brand`, `Navbar`, `ProtectedRoute`, `RiskResult`, `DepartmentContact`,
  `CheckupField`, `LeadsPanel`.
- `pages/` — `PublicCheckup`, `Login`, `AssistantDashboard`, `DoctorDashboard`,
  `AdminDashboard`, `PatientForm`, `PatientDetail`.
- `services/` — `apiClient`, `authService`, `checkupFields`.

**Root** — `docker-compose.yml`, `.github/workflows/ci.yml`, `CLAUDE.md`, this guide.

---

## Part 9 — The hardening bundle that made File 2 possible

Before File 2 could be built, File 1 was hardened so that File 2 would be both *safe* and
*demoable*. This is the bridge between the two halves of the project — every item here exists
specifically so File 2 can lean on it.

1. **A read-only MySQL user + grants.** File 2 executes generated SQL, so the real guardrail is
   a least-privilege DB account (`clinic_readonly`) that *physically cannot* read `leads` or
   `password_hash` — not a prompt rule, an actual permission boundary.
2. **Read-only SQL views** (`v_staff`, `v_patients`, `v_assessments`) in
   `backend/db/readonly_setup.sql`. File 2 queries these, decoupled from table changes, with
   sensitive columns (`password_hash`, raw input/probability JSON) physically excluded.
3. **A machine-readable schema contract** (`backend/db/schema_manifest.json`) — column types,
   enums (e.g. `predicted_class` 0–3, `sex` 1/0), relationships, and modelling hints ("current
   risk = latest assessment by `created_at`"). File 2 injects this into the LLM prompt instead
   of hand-maintaining a schema description.
4. **The manual monitoring flag** (`patients.is_monitored` / `monitored_reason` /
   `monitored_at`) so staff can "shift" a serious patient into a watch-list — and so File 2 can
   answer "who is under monitoring?".
5. **A cardiac-free public model** so the public self-checkup is honest (it never asks for
   ECG/angiogram numbers a layperson can't have), while staff keep the full 21-feature clinical
   model. (See the model discussion in Part 4/5; this is why there are two `.pkl`s.)
6. **Realistic seed data + tests** — patients across doctors with multiple assessments over
   time, plus tests for the imputation gradient, lead conversion, staff list, monitoring, and
   role denials — to lock the contract before File 2 built on it.

All of this serves the one rule from Part 1: **File 2 must enforce the same doctor-scoping and
never touch what it shouldn't — and the cleanest way to guarantee that is at the database
layer, not in a prompt.** Parts 10–16 are File 2 itself.

---

# ════════════  FILE 2 — THE READ-ONLY NL→SQL QUERY SERVER  ════════════

## Part 10 — File 2: what it is and the one idea behind it

### In one paragraph
File 2 (`mcp_query_server/`) is a separate FastAPI service. A logged-in **doctor or admin**
types a question in plain English — *"how many of my patients have severe risk?"* — and the
service: (1) asks an LLM to turn it into a single SQL `SELECT`, (2) runs that SQL through a
**guard** that rejects anything unsafe, (3) **rewrites the table names onto read-only views**
so a doctor can only ever see their own patients, (4) runs it as a **SELECT-only database
user**, and (5) returns the rows as a table — logging every request. It can *only read*. There
is no code path in it that writes to the database.

### The one idea: never trust the LLM with the boundary
An LLM is a brilliant *translator* (English → SQL) and a terrible *security guard*. So the
design treats the LLM as untrusted: it proposes SQL, and **three independent layers that don't
involve the model** decide whether and how that SQL runs:

```
  English question
        │
        ▼
   [ LLM ]  ── proposes one SELECT ──►  (untrusted text)
        │
        ▼
   [ GUARD ]   single SELECT? no writes? only allowlisted tables/columns?   ──► reject if not
        │
        ▼
   [ SCOPING ] rewrite `patients`→a doctor-specific view that filters to THEIR patients
        │
        ▼
   [ DB USER ] clinic_readonly: SELECT on three views only; cannot write or read secrets
        │
        ▼
      rows  (+ the SQL that ran, for transparency)  ──►  audit log
```

If *every* Python check were bypassed, the database user still could not write, could not read
`leads`, and could not read `password_hash`. That "even if everything above fails, the floor
still holds" property is the whole point. It's called **defence in depth**.

### Why this shape (and not the obvious alternatives)
- **Why not let the LLM call the database directly (an "autonomous agent")?** Because then the
  model's output *is* the action. There's no place to stand between "model decided" and "row
  changed." A fixed pipeline with a guard in the middle is inspectable and testable.
- **Why read-only at all?** Letting an LLM generate writes against patient records is an
  unacceptable risk — a hallucinated `UPDATE`/`DELETE` could corrupt clinical data. File 1
  already provides every write via validated forms. File 2's job is *questions*, not changes.
- **Why a separate service and not a route inside File 1?** Isolation: different process,
  different port (8100), different — *weaker* — database user, independent audit log and rate
  limits. The blast radius is contained by construction.

---

## Part 10.1 — Concept primer (read this first if the words are new)

Every concept File 2 touches, shortest-useful-explanation first. If you can explain these, you
can explain File 2.

- **MCP (Model Context Protocol).** A simple convention for exposing "tools" an AI client can
  call. Here it's two HTTP endpoints: `GET /mcp/tools` (advertises one tool, `query_clinic`)
  and `POST /mcp/call` (runs it). You don't need the formal protocol to understand it — think
  "a tidy HTTP API that an LLM-powered client can discover and call."
- **NL→SQL (natural-language to SQL).** Turning "how many admitted patients?" into
  `SELECT COUNT(...) FROM ... WHERE admission_status = 'admitted'`. An LLM is good at this *if*
  you give it the exact schema and strict rules.
- **LLM / `ChatOpenAI(gpt-4o-mini, temperature=0)`.** The translator. `temperature=0` means
  "be deterministic / least random" — we want the *same* SQL for the same question, not
  creativity.
- **LangGraph.** A tiny library for building a **state machine of steps** (a graph of nodes
  sharing one state dict). We use it for a *fixed, inspectable* sequence —
  `generate_sql → guard` — not an autonomous loop. Why it matters: each step is explicit and
  unit-testable, which is what makes an AI feature auditable.
- **Allowlist vs denylist.** A denylist says "block these bad things" (and misses the ones you
  didn't think of). An **allowlist** says "permit *only* these known-good things; deny
  everything else by default." For patient data you always want the allowlist — the safe
  default is *deny*.
- **SQL injection / why a guard.** If untrusted text becomes SQL, an attacker (or a confused
  LLM) could try `; DROP TABLE` or `UNION SELECT password_hash`. The guard enforces "exactly
  one `SELECT`, no stacked statements, no comments, only allowlisted tables/columns."
- **Least privilege.** Give an account the *minimum* it needs. `clinic_readonly` has `SELECT`
  on three views — nothing else. It literally has no `INSERT`/`UPDATE`/`DELETE` grant, so a
  write is impossible regardless of code.
- **Defence in depth.** Multiple independent layers, so one failure isn't catastrophic: prompt
  rules → guard → scoping → DB grants. Each alone would be "okay"; together they're robust.
- **Row-level security (RLS).** Restricting *which rows* a principal can see (not just which
  tables). A doctor must see only their patients' rows. We achieve it with **per-principal
  views** (below).
- **SQL view.** A saved query that behaves like a virtual table. `v_patients` is
  `SELECT <safe columns> FROM patients`. Querying the view never exposes the columns it left
  out (like `password_hash`).
- **`SQL SECURITY DEFINER` (the trick that makes the views safe).** By default a view runs with
  the *creator's* privileges, not the caller's. So `v_patients`, created by an admin/root user,
  can read the base `patients` table even though the *caller* (`clinic_readonly`) has no
  permission on that base table. The caller can only reach data *through* the view's fixed
  column list. This is how we expose three safe windows while granting zero base-table access.
- **JWT (JSON Web Token).** A signed token proving "who you are + your role," issued by File 1
  at login. File 2 verifies the *same* token with the *same* secret key — so a doctor's
  existing login works across both services without File 2 having its own user database.
- **Audit log.** An append-only record (here JSON-lines) of every request: who asked, what
  they asked, the SQL generated, whether the guard passed, how many rows came back. Essential
  for a system that touches patient data.

---

## Part 11 — Building File 2, step by step (with the reasoning)

The spec for File 2 came as a single markdown brief. The build wasn't "type it in" — several
choices had to be made against what File 1 had *already* committed to. Here is the order it was
actually done, and why each piece is shaped the way it is.

### Step 1 — Verify the contract before writing a line
Before building, two facts about File 1 were checked, because the whole service depends on them:
- **The JWT carries `role` and `user_id`.** File 1 signs `{"user_id", "role", "email"}` at
  login. File 2's `auth.py` reads exactly those claims. If they hadn't matched, cross-service
  auth would silently fail. *Verified first* — cheap to check, expensive to discover later.
- **The read-only views and their columns** (from `readonly_setup.sql` /
  `schema_manifest.json`). The allowlist in File 2 must reference real columns; building it from
  the actual view definitions (not the brief's example) avoids "column doesn't exist" at runtime.

**Lesson worth saying in an interview:** *the first thing I did was confirm the integration
points, not the happy path.*

### Step 2 — The security core first: the allowlist (`schema_catalog.py`)
This is the most important file, so it was written first. It is a Python dict:
`ALLOWED_SCHEMA = { "patients": {...columns...}, "assessments": {...}, "users": {...} }`.
Anything not in it is invisible to the system. Deliberately excluded: `password_hash`,
`users.email`, the entire `leads` table, `patients.notes` (free-text may hold sensitive
remarks), and the raw `inputs`/`probabilities` JSON blobs.

**Why an allowlist and not "just block the bad columns":** a denylist is a promise to remember
every secret forever. An allowlist makes the *default* deny — add a new column to the DB and
File 2 can't see it until someone explicitly opts it in. For patient data, default-deny is the
only defensible posture.

It also produces the `schema_description_for_prompt()` text the LLM sees — so the model and the
guard reason about the *same* clean schema.

### Step 3 — The guard (`guard.py`): `validate_sql(sql) -> (ok, reason)`
Keeps the signature from the original write-server's guard, but inverted to the allowlist and
hardened. In order, it rejects anything that fails: exactly one statement (no stacked queries /
no internal `;`), must start with `SELECT`, no banned keywords anywhere
(`INSERT/UPDATE/DELETE/DROP/...`, plus `INTO`/`OUTFILE`/`LOAD_FILE` to block `SELECT … INTO
OUTFILE`), no SQL comments (`--`, `/* */`, `#`), no `SELECT *`, every `FROM`/`JOIN` table in the
allowlist, and every qualified `table.column` in that table's allowlist. (The bare-column
heuristic is explained in Part 14.)

**Why regex + `sqlparse` and not a full SQL parser/AST?** A complete MySQL grammar is huge and
still wouldn't *decide policy* for you. The guard only needs to answer a yes/no safety question
over a deliberately narrow shape (single SELECT, qualified columns — which the prompt instructs
the LLM to always produce). Combined with the **DB-level** SELECT-only grant underneath it, a
focused lexical guard is the right amount of rigor. The grant is the backstop; the guard is the
fast, friendly "no."

### Step 4 — Scoping (`scoping.py`): the doctor-can-only-see-their-own rule
After the guard proves the SQL is a safe shape, scoping guarantees *which rows* come back. We
**never** trust the LLM to add `WHERE assigned_doctor_id = …`; instead we rewrite the table
names so the query physically hits a pre-filtered view. (The deep decision here — *option A:
per-doctor views* — is Part 12.)

### Step 5 — The LLM pipeline (`pipeline.py`): LangGraph, like the prior agent
A two-node LangGraph: `generate_sql` (prompt the model with the schema + strict rules, strip
code fences) → `guard`. Deterministic, inspectable, `temperature=0`. Execution happens
*outside* the graph so scoping can be injected between "guard passed" and "run it."

**Why LangGraph for two nodes (isn't that overkill)?** Two reasons: it matches the existing
`sql_agent.py` stack (consistency across the codebase, and an honest "I reused our pattern"
story), and it makes the pipeline trivially extendable (add a "repair SQL on guard failure" node
later) without restructuring. The cost is one dependency we already use.

### Step 6 — Execution + audit (`executor.py`, `audit.py`) and the entrypoint (`main.py`)
`executor.run_select` runs the scoped SQL on a fresh `clinic_readonly` connection in a
`ThreadPoolExecutor` (DB calls are blocking; this keeps the async event loop free), capping rows
at `MAX_ROWS`. `audit.audit_log` appends one JSON line per request. `main.py` wires the flow in
`POST /mcp/call`: NL→SQL+guard → scope (doctor vs admin) → execute → return rows **plus the
pre-scoping SQL** (so the user sees what was asked, in clean logical-table form).

### Step 7 — Tests, then Docker, then the frontend
Tests were written to lock the security behaviour (Part 14/16). Then the `Dockerfile`,
`docker-compose` service (port 8100), the option-A DB grants, and finally the one frontend page
("Ask DB," doctor/admin only).

---

## Part 12 — The headline decision: scoping option A, but reconciled with File 1

This is the most interesting design decision in File 2 and the one most worth being able to
talk through.

### The requirement
A doctor must only ever see *their* patients' rows — even if the LLM forgets the filter. The
spec offered two strategies and asked us to pick:
- **Option A — per-doctor views.** For each doctor, create views
  `v_patients_<id>` / `v_assessments_<id>` that already filter to that doctor's patients, then
  rewrite the query's table names to those views. Database-enforced, clean.
- **Option B — query wrapping.** Wrap the LLM's SQL and try to append a doctor filter at
  execution time. The spec itself notes this is fragile (a subquery could still select all
  patients).

We were told to use **option A** — and it's the better "interview story" anyway: *row-level
security via per-principal views.*

### The conflict I had to resolve
File 1 had **already** shipped a strong guarantee (documented and tested): `clinic_readonly` has
`SELECT` on the three `v_*` views **only — zero base-table grants** — so it *physically cannot*
read `users.password_hash` or the `leads` table (`ERROR 1142`).

But the File-2 brief's version of option A had the read-only user run
`CREATE VIEW … AS SELECT … FROM patients` — i.e. build per-doctor views **directly on the base
tables**, which requires granting that user `SELECT` on the base tables. **That would quietly
undo File 1's guarantee:** once `clinic_readonly` can read base `users`, `password_hash` is
physically reachable again (only the Python guard would stand in the way).

So the literal spec and File 1's existing security posture were in tension. I had to choose.

### What I chose, and why
**I built the per-doctor views on top of the existing `v_*` views, not the base tables.** So:
- `v_patients_<id>` is `SELECT <cols> FROM v_patients WHERE assigned_doctor_id = <id>` — it
  reads the *view*, not the base table.
- `clinic_readonly` is granted `CREATE VIEW` (to make the per-doctor views) but **still no
  base-table `SELECT`**.

The key insight that makes this safe: **`CREATE VIEW` does not bypass the `SELECT` requirement
on the objects a view references.** You can only build a view over data you can already read.
Since `clinic_readonly` can only read the `v_*` views (which already exclude `password_hash` and
`leads`), every per-doctor view it builds is *also* confined to that safe surface. The
guarantee survives intact — verified the same way (`ERROR 1142` on `leads` and base `users`).

Admins, who aren't row-scoped, are rewritten onto the shared `v_*` views (all rows, still no
secrets). `users` references in any query are rewritten to `v_staff`.

### Why not the alternatives
| Alternative | Why rejected |
|---|---|
| **Follow the brief literally** (grant base-table SELECT, build views on base tables) | Silently weakens File 1's audited "can't read `password_hash`" guarantee. A regression disguised as "following the spec." |
| **Option B (query wrapping)** | The spec itself flags it as fragile; a doctor could craft/sub-select around the filter. Not defensible for patient privacy. |
| **Pre-create every doctor's views up front** | Doctors are added over time; you'd need a hook on staff creation and a privileged connection doing DDL eagerly. Lazy creation on first query is simpler and self-healing. |
| **Have File 2 hold a privileged DB account to create views** | Defeats the isolation — the service should hold the *weakest* credentials that work, not admin ones. |

### One more sub-decision: `CREATE VIEW`, not `CREATE OR REPLACE`
`CREATE OR REPLACE VIEW` needs the `DROP` privilege — and granting `DROP` to the read-only user
would let it drop base tables. Unacceptable. So `ensure_doctor_views()` uses plain `CREATE VIEW`
and **ignores the "already exists" error (errno 1050)**. This needs only `CREATE VIEW`, never
`DROP`. It's safe to re-run, and because the per-doctor view's `WHERE assigned_doctor_id = <id>`
is evaluated at *query* time, an existing view always reflects the current patient assignments —
so there's never a reason to replace it.

---

## Part 13 — Obstacles hit while building File 2 (and the fix each time)

Real problems, in the order they happened:

1. **Spec-vs-File-1 security conflict** (the big one, Part 12). *Fix:* build per-doctor views on
   the `v_*` views and grant `CREATE VIEW` without base-table `SELECT`, preserving File 1's
   isolation. *Why this and not "just do what the brief says":* the brief's way is a security
   regression; matching the brief's *intent* (DB-enforced row scoping) while keeping File 1's
   guarantee is strictly better.

2. **Word-boundary table rewriting could corrupt names.** Rewriting `patients` → `v_patients_x`
   must not also mangle `assessments`, and must not double-rewrite. *Fix:* replace longer names
   first and use `\bword\b` regexes; because `v_patients_x` has `patients` preceded by `_` (a
   word character), the boundary doesn't match inside it, so there's no double-substitution.
   Locked by `test_scoping.py`.

3. **`CREATE OR REPLACE` would require `DROP`** (Part 12). *Fix:* plain `CREATE VIEW` + ignore
   errno 1050.

4. **Local test environment couldn't install the pinned deps.** The service pins
   `pydantic==2.5.0`, whose `pydantic-core==2.14.1` has **no prebuilt wheel for Python 3.13**;
   building from source failed (`ForwardRef._evaluate() missing 'recursive_guard'` — a 3.13 API
   change the old Rust build hit). *Fix:* the service itself runs **Python 3.11 in Docker**
   (where the pins resolve), and for *local* verification I used a throwaway venv with current
   `pydantic`/`pydantic-settings`. *Why acceptable:* the guard and scoping logic don't depend on
   the pydantic version; the security-critical tests pass identically. The pins exist to match
   the LangChain stack in the container, not the local check.

5. **The shell mangled Windows paths.** The Bash tool ran under Git-Bash and stripped the
   backslashes in `.venv\Scripts\python.exe`. *Fix:* switched to PowerShell for venv/`pip`
   operations and quoted absolute paths. *Lesson:* on Windows, use the native shell for native
   paths.

6. **A transient outage of the environment's safety classifier** blocked file writes mid-task.
   *Fix:* waited (in the background) for it to recover rather than hammering it, then resumed.
   Not a code issue — noted only because it's part of the honest history.

---

## Part 14 — The guard in depth (the part interviewers probe)

The guard is where "is this safe?" is actually decided in code, so expect questions on it.

### What it checks, and the order (fail fast)
1. Non-empty.
2. **Exactly one statement** (via `sqlparse`) and **no internal `;`** — kills stacked queries
   like `SELECT … ; DROP TABLE …`.
3. **Starts with `SELECT`** — read-only shape.
4. **No banned keyword anywhere** (`INSERT/UPDATE/DELETE/DROP/ALTER/TRUNCATE/CREATE/REPLACE/
   GRANT/REVOKE/CALL/EXEC…`, plus `INTO/OUTFILE/LOAD_FILE/DUMPFILE` to stop file exfiltration).
5. **No comments** (`--`, `/* */`, `#`) — comments are a classic way to smuggle/obfuscate.
6. **No `SELECT *`** — columns must be named, so nothing leaks by wildcard.
7. **Tables allowlisted** — every `FROM`/`JOIN` target must be `patients`/`assessments`/`users`.
8. **Qualified columns allowlisted** — every `table.column` must be in `ALLOWED_SCHEMA`.

### The honest caveat: the bare-column heuristic
Fully validating *unqualified* columns (e.g. `WHERE age > 60` with no table prefix) without a
real SQL parser is hard — you can't always tell a column from an alias or a function name. The
guard handles this conservatively: it only **rejects** a bare identifier that's used in a
comparison (`ident =/<>/LIKE/IN …`) and isn't a known allowed column; aliases and functions pass.
To make this robust in practice, the **LLM prompt instructs the model to always qualify columns
with their table name** — so in the real flow the strict `table.column` check (rule 8) does the
heavy lifting. And underneath it all, the DB grant means even a column that slipped past can only
ever resolve against the three safe views.

**Why that's an acceptable design and not a hole:** it's defence in depth. The guard is one of
*four* layers. The lexical check is the fast, user-friendly rejection; the database's SELECT-only
grant on secret-free views is the hard guarantee. An interviewer who pushes on "but regex SQL
parsing is imperfect" is right — and the correct answer is "which is exactly why the real
boundary is the database account, not the regex."

### How it's tested
`test_guard.py` (15 cases) asserts the boundary directly: it **blocks** `SELECT *`, `DELETE`,
`UPDATE`, the `leads` table, `users.password_hash`, `users.email`, multi-statements, comments
(both styles), and `INTO OUTFILE`; it **allows** valid column selects, an aggregate `GROUP BY`,
and a patients-↔-users join on doctor name. `test_scoping.py` (6 cases) proves table names are
rewritten onto the per-doctor (doctor) / shared (admin) views and that UUIDs become safe
identifiers. These run with **no database and no OpenAI key** — pure functions — so they're fast
and CI-friendly. `test_pipeline.py` mocks the LLM and checks the guard rejects writes plus the
auth gating (assistant → 403, no token → 401).

---

## Part 15 — File 2 decision log (quick reference)

| Decision | Chosen | Rejected & why |
|---|---|---|
| Trust model | LLM is untrusted; 3 non-LLM layers decide | LLM-as-agent calling the DB — no place to enforce policy |
| Read/write | Read-only service, no write path | AI-generated writes to patient data — unacceptable risk |
| Where it lives | Separate service, port 8100, weaker DB user | A route inside File 1 — shares process & privileges |
| Column policy | **Allowlist** (default-deny) | Denylist — must remember every secret forever |
| Guard tech | `sqlparse` + regex over a narrow shape | Full SQL AST — huge, and still doesn't decide policy |
| Pipeline | LangGraph fixed `generate→guard` | Autonomous tool-loop — not inspectable/testable |
| Row scoping | **Option A: per-doctor views** | Option B (query-wrap) — spec calls it fragile |
| View base | Per-doctor views over the **`v_*` views** | Over base tables — needs base SELECT, breaks File 1's secret-isolation |
| View privilege | `CREATE VIEW` only, ignore errno 1050 | `CREATE OR REPLACE` — needs `DROP`, lets readonly drop tables |
| View creation timing | Lazy, on a doctor's first query | Eager pre-creation — needs a staff-creation hook + privileged DDL |
| Admin scoping | None (sees all), but rewritten onto `v_*` | Base tables — readonly has no base grants anyway |
| Auth | Verify File 1's JWT with shared secret | Its own user table — duplicate of File 1 |
| DB calls | `ThreadPoolExecutor` (blocking off the loop) | Blocking the async event loop directly |
| Local test deps | Current pydantic in a throwaway venv | The 3.13-incompatible pins — service runs 3.11 in Docker |

---

## Part 16 — File 2 file map, run, and test

### File map (`mcp_query_server/`)
- `app/config.py` — env settings (`MCP_DB_*`, shared `SECRET_KEY`, `OPENAI_*`, `MAX_ROWS`).
- `app/schema_catalog.py` — **the allowlist** + the prompt's schema description.
- `app/guard.py` — `validate_sql()` (Part 14).
- `app/scoping.py` — per-doctor views over `v_*`; `scope_query_for_doctor/_admin`,
  `ensure_doctor_views` (Part 12).
- `app/pipeline.py` — LangGraph `generate_sql → guard`, `ChatOpenAI(gpt-4o-mini, temp=0)`.
- `app/auth.py` — verify clinic JWT; only `doctor`/`admin` (else 403/401).
- `app/executor.py` — read-only execution on `clinic_readonly`, row cap, thread pool.
- `app/audit.py` — JSON-lines audit log.
- `app/main.py` — `/health`, `/mcp/tools`, `/mcp/call` (the orchestration).
- `db/scoping_grants.sql` — option-A grants (`CREATE VIEW` + `SHOW VIEW`, no base SELECT).
- `tests/` — `test_guard.py`, `test_scoping.py`, `test_pipeline.py`, `conftest.py`.
- `Dockerfile`, `requirements.txt`, `.env.example`, `README.md`.
- **Frontend:** `frontend/src/pages/AskDb.jsx` + `services/mcpClient.js`; "Ask DB" link in
  `Navbar.jsx` (doctor/admin only); route `/staff/ask`; `ProtectedRoute` now accepts a role array.

### Run it
```bash
# (once) read-only surface + option-A grants, in this order:
docker compose exec -T mysql mysql -uroot -prootpass clinicdb < backend/db/readonly_setup.sql
docker compose exec -T mysql mysql -uroot -prootpass clinicdb < mcp_query_server/db/scoping_grants.sql
# configure (SECRET_KEY MUST match File 1; set OPENAI_API_KEY) and start:
cp mcp_query_server/.env.example mcp_query_server/.env
docker compose up -d --build mcp_query_server
# → service on http://localhost:8100 ; "Ask DB" appears in the frontend for doctor/admin.
```

### Test it (no DB, no OpenAI key needed for the security tests)
```bash
cd mcp_query_server
pip install -r requirements.txt
pytest tests/ -v
# security-only (need just sqlparse): 
pytest tests/test_guard.py tests/test_scoping.py -v   # 21 cases
```

---

## Part 17 — Interview prep pack

Read this last, the night before. It assumes you've skimmed Part 10.1 (concepts) and Part 12
(the headline decision).

### 17.1 — The 2-minute pitch (say this when asked "tell me about the project")
> "It's a cardiology clinic platform in two parts. **Part one** is a FastAPI + React app over a
> MySQL database: a public, no-login heart-risk self-checkup powered by a scikit-learn model,
> and a staff portal with three roles — assistant, doctor, admin — where every write goes
> through a validated form. The load-bearing rule is *a doctor can only see patients assigned to
> them*. **Part two** is a separate read-only service: a doctor or admin asks a question in
> plain English, an LLM turns it into a single SQL `SELECT`, and then — because you can't trust
> an LLM with security — three non-AI layers take over: a guard that allows only safe
> single-SELECTs over an allowlist of columns, row-scoping that rewrites the query onto
> per-doctor database views so a doctor physically can't see other patients, and a least-
> privilege database user that has SELECT on three views only and literally cannot write or read
> secrets like password hashes. Every request is audit-logged. The theme of the whole thing is
> **defence in depth**: even if the AI and every code check failed, the database account itself
> still couldn't do harm."

### 17.2 — The five questions you're most likely to get
**Q: How do you stop the LLM from doing something dangerous with SQL?**
A: I treat the LLM as an untrusted translator. Its output passes through a guard (single SELECT,
no writes/comments/`SELECT *`, allowlisted tables *and* columns), then scoping rewrites the
tables onto read-only views, then it runs as a SELECT-only DB user. Four independent layers; the
LLM controls none of them. The hard guarantee is the database grant — the regex guard is just
the fast, friendly rejection on top.

**Q: A doctor asks a question and the LLM forgets to filter to their patients. What happens?**
A: Nothing bad — I never rely on the LLM for that. After the guard passes, I rewrite the table
names: `patients` becomes a per-doctor view `v_patients_<id>` that's defined as
`… WHERE assigned_doctor_id = <that doctor>`. The filter lives in the view, which the doctor
can't influence. Admins get the unscoped shared views.

**Q: Why per-doctor *views* and not just appending a WHERE clause?**
A: Appending is fragile — a subquery can sidestep it, which the spec itself warned about. A
per-principal view is row-level security enforced by the database: the doctor's query simply
*cannot* reference rows outside the view. It's also a cleaner story and easy to test.

**Q: Walk me through the trickiest decision.** *(This is your best moment — Part 12.)*
A: The brief's version of per-doctor views built them on the base tables, which needs granting
the read-only user SELECT on base tables — but that would undo a guarantee File 1 already
shipped: that account physically can't read `password_hash` or the `leads` table. So I built the
per-doctor views *on top of the existing safe views* instead, and granted only `CREATE VIEW`.
The insight is that `CREATE VIEW` doesn't bypass the SELECT requirement on referenced objects —
so the account can only build views over data it can already see, which is the secret-free
surface. I matched the spec's *intent* (DB-enforced scoping) without regressing security.

**Q: How do the two services share login?**
A: File 1 issues a JWT at login signed with a secret key, carrying the user's id and role. File
2 verifies the *same* token with the *same* key and algorithm, and only accepts `doctor`/`admin`
(assistants and the public get 403). No second user database — the token is the shared contract.

### 17.3 — Rapid-fire facts (the things that sound impressive and are true)
- **Defence in depth:** prompt rules → lexical guard → view-based scoping → least-privilege DB
  user. Each independent; the floor is the DB grant.
- **Allowlist, not denylist** — default-deny on tables *and* columns.
- **`SQL SECURITY DEFINER` views** let a weak user read three safe windows with zero base-table
  grants.
- **Two ML models** — a 21-feature clinical model (staff, with imputation of missing cardiac
  fields) and, after Phase Three, a **calibrated risk-tier public screener** trained on a real
  ~70k-patient dataset (10 objective inputs → Low/Medium/High, ROC-AUC ≈ 0.81). See Part 18.
- **Conservative monitoring threshold** in the clinical flow biases toward *sensitivity*
  (flagging disease) over specificity — the right error to make in medicine.
- **`temperature=0`** for reproducible SQL; **LangGraph** for an inspectable, testable pipeline.
- **Tests run with no DB and no API key** — the security-critical guard/scoping tests are pure
  functions (21 cases), so CI is fast and the boundary is locked.
- **`ThreadPoolExecutor`** keeps blocking DB calls off the async event loop.
- **Audit log** (JSON-lines) records who asked what, the SQL, the guard verdict, and row counts.

### 17.4 — If asked "what would you improve / what are the limits?" (honest answers score points)
- The guard's *bare-column* check is heuristic (Part 14); a real SQL AST would be stricter — but
  the DB grant is the actual boundary, so it's defence in depth, not a hole.
- The rate-limiter (File 1) and any per-process caches are in-memory — a multi-instance
  deployment would need a shared store (e.g. Redis).
- The public screener (Phase Three, Part 18) is a *population* risk estimate from self-reportable
  inputs — deliberately **not** a diagnosis and never a disease subtype; the clinical 21-feature
  model + imputation remains the higher-fidelity, lab-confirmed path.
- Per-doctor views accumulate one pair per doctor; harmless at clinic scale, but you'd add a
  cleanup job at very large staff counts.
- Secrets (`readonly_pass`, `SECRET_KEY`) are local-dev defaults — rotate and inject via a
  secrets manager before any real deployment.

### 17.5 — Glossary you can rattle off
**Defence in depth** · **Least privilege** · **Allowlist (default-deny)** · **Row-level
security** · **`SECURITY DEFINER` view** · **SQL injection / stacked queries** · **JWT** ·
**NL→SQL** · **MCP tool** · **LangGraph state machine** · **idempotent (re-runnable) SQL** ·
**audit log**. For each, you have a one-sentence definition in Part 10.1 and a concrete place
it's used in this project — that pairing (definition + "and here's where I used it") is what
makes an answer land.

---

# ════════════  PHASE THREE — ACCURACY, HONESTY & ACCOUNTABILITY  ════════════

> Everything below was done *after* both files were complete. It does **not** touch File 2 and it
> does **not** change the clinical 21-feature model or the `assessments` table. The theme is no
> longer "build the thing" but "make the thing honest, accountable, and fast." Every decision is
> written as **Decision → Why → Benefit → Feature** so each one's payoff is explicit.

## Part 18 — Rebuilding the public self-checkup as a calibrated risk-tier screener

### 18.0 — The problem that triggered the whole rebuild
The original public model (Part 9, item 5 / Part 4 Stage 5) was the *clinical* model with its six
cardiac features **amputated** — it kept the 15 self-report features and still tried to predict the
**4-class disease subtype** (none / angina / CAD / MI). That task is **unlearnable from risk
factors**: the cardiac features (ECG, angiogram) literally *define* the subtype, so removing them
and asking the leftover features to recover it is asking the impossible. Measured result: accuracy
barely above the majority-class baseline (class 0 ≈ 52% of rows), and worse, the UI **over-claimed
a specific disease** to a layperson. It was both inaccurate *and* dishonest.

The cardiac features can't be recovered from any public dataset (they need a hospital). So the only
honest, higher-accuracy path is to stop pretending the public flow is a diagnosis and turn it into
what it actually is: a **risk-factor screener**, the same category as Framingham / ASCVD scores.

> **Out of scope, explicitly rejected by the user before this work began (the "idea 3 / idea 4"
> line):** treating any public model output as a *confirmed diagnosis*, and *auto-writing* public
> results into the clinical `assessments` table as ground truth. The clinical model and
> `assessments` stay the lab-confirmed world; the public flow stays a population estimate.

### 18.1 — Decision: adopt a real, large dataset and reshape the feature set to match it
- **Decision.** Train the public model on the **Kaggle "Cardiovascular Disease" dataset**
  (`cardio_train.csv`, ~70,000 real patients), and define the public feature set as *that
  dataset's* objective columns — not the clinic's schema. Harmonize toward the data, not the data
  toward us.
- **Why.** The dataset is real, large, ~balanced (~50/50, so a strong AUC is achievable), and its
  columns are **exactly the obtainable, non-invasive inputs** a member of the public can supply:
  age, sex, height, weight, systolic/diastolic blood pressure, cholesterol band, glucose band,
  smoking, alcohol, physical activity. No ECG, no angiogram. Borrowing a real population's outcomes
  is how you "get accuracy without per-patient labs."
- **Benefit.** A genuinely learnable task on real data → hold-out **ROC-AUC ≈ 0.81** (vs the old
  ~52% baseline). The model now separates disease-vs-no-disease meaningfully instead of guessing.
- **Feature added.** The public wizard asks **obtainable objective numbers** (BP, cholesterol/
  glucose bands) it never used to — a materially more informative checkup.

### 18.2 — Decision: predict a binary target, then map to 3 risk tiers (not 4 subtypes)
- **Decision.** Train a **binary** classifier on the dataset's `cardio` label, then convert the
  predicted probability into **3 tiers** — Low (`p < 0.30`), Medium (`0.30 ≤ p < 0.55`), High
  (`p ≥ 0.55`). Constants `_PUBLIC_TIER_LOW_MAX` / `_PUBLIC_TIER_MED_MAX` live in `ml_service.py`,
  mirrored in the training script.
- **Why.** "Does this person carry cardiovascular risk?" is answerable from risk factors; "which
  *subtype*?" is not. Tiers are also the honest unit for a screener — they communicate *graded
  concern*, not a label that implies certainty.
- **Benefit.** The tiers separate cleanly by **actual disease rate** in the held-out set:
  ~**19% / 41% / 79%** for Low / Medium / High — i.e. the tiers mean something real, monotonically.
- **Feature added.** The result screen shows **Low / Medium / High risk + a probability**, never
  "Class 0–3" or a disease name.

### 18.3 — Decision: HistGradientBoosting wrapped in calibration (isotonic, 5-fold)
- **Decision.** `CalibratedClassifierCV(HistGradientBoostingClassifier(...), cv=5,
  method="isotonic")`, `random_state=42` (deterministic).
- **Why.** Tiering on a probability is only valid if the probability is **trustworthy** — a raw
  boosted-tree score isn't well-calibrated. Isotonic calibration over 5 folds makes "0.55" actually
  mean "~55% of such patients have disease," which is exactly what the cut-points rely on.
- **Benefit.** The cut-points become principled, the borderline flag (Part 19) becomes meaningful,
  and the tier→disease-rate alignment above is what you'd expect from a calibrated model.
- **Feature added.** A reproducible retrain path: `prepare_public_dataset.py` (clean raw →
  `public_risk_dataset.csv`) then `train_public_model.py` (→ `heart_disease_public_model.pkl`,
  printing ROC-AUC / PR-AUC / tier distribution).

### 18.4 — Decision: evaluate with ROC-AUC / PR-AUC / recall, not accuracy
- **Decision.** The training script reports **ROC-AUC, PR-AUC, and recall**, plus the per-tier
  disease rate — not a single accuracy number.
- **Why.** Accuracy is the metric that *hid* the original model's failure (52% "accuracy" was just
  predicting the majority class). For a screener you care about **ranking** (AUC) and **catching
  true cases** (recall/PR-AUC), because a missed high-risk patient is the costly error.
- **Benefit.** The metric now reflects the clinical goal (sensitivity-leaning triage), and a future
  regression in ranking quality is visible instead of masked.
- **Feature added.** Honest, medically-appropriate evaluation output every retrain.

### 18.5 — Decision: collect height + weight, derive BMI on the backend
- **Decision.** `PublicCheckupRequest` takes `height_cm` + `weight_kg`; the route computes
  `bmi = weight / (height/100)²` before calling `predict_public`.
- **Why.** A layperson knows their height and weight, not their BMI. Asking for the derived value
  is a worse UX and invites arithmetic errors.
- **Benefit.** Lower friction, fewer bad inputs, and BMI is computed one consistent way.
- **Feature added.** The "About you" wizard step asks the two numbers people actually know.

### 18.6 — Decision: keep the public and clinical feature sets deliberately disjoint
- **Decision.** `PUBLIC_FEATURE_COLUMNS` (10 objective inputs) is **separate** from the clinical
  `FEATURE_COLUMNS` (21). On the frontend, a separate `PUBLIC_STEPS` config drives the public
  wizard; the staff 21-field `STEPS` is untouched.
- **Why.** The two models answer different questions on different data. Overloading one field config
  for both (the old approach) is how a "public reshape" accidentally breaks the staff form.
- **Benefit.** Each form evolves independently; the clinical assessment path carries **zero risk**
  from public-model changes.
- **Feature added.** A public wizard (`PublicRiskResult` tier card with a probability bar) visibly
  distinct from the staff assessment UI.

### 18.7 — Decision: bridge public→clinical inputs at lead conversion (the trickiest integration)
- **Decision.** Because a public lead's stored `inputs` are now the *disjoint* public schema,
  `convert_lead` first runs `_public_inputs_to_clinical()` to map them into the 21-feature clinical
  schema (`systolic_bp → trestbps`, `cholesterol_band → chol` proxy, BMI/smoking/activity carry
  over) and leaves the six cardiac fields `None` so the clinical `_impute_optional()` estimates
  them. The bridge is keyed on the presence of `systolic_bp`, so old-format leads still pass
  straight through.
- **Why.** Conversion re-runs the **clinical** model to seed the patient's first assessment. With
  disjoint inputs that call would otherwise crash (and the `try/except` would silently swallow it,
  producing a patient with no first assessment).
- **Benefit.** Lead→patient conversion keeps working end-to-end, preserving the "first assessment
  from the checkup they ran" behaviour while honouring the clinical model's "don't assume normal"
  rule.
- **Feature added.** Seamless conversion of the new objective-input leads into real patients.

### 18.8 — Decision: git-ignore both the raw and derived datasets
- **Decision.** `cardio_train.csv` (raw) and `public_risk_dataset.csv` (derived) are git-ignored,
  like the `.pkl`s.
- **Why.** The raw file is re-downloadable from Kaggle; the derived file and model are reproducible
  from it via the two scripts. Committing 100+ MB of data into the repo is wasteful and pointless.
- **Benefit.** A lean repo; a clone regenerates everything deterministically.
- **Feature added.** A documented, one-command reproduce path in `CLAUDE.md`.

## Part 19 — Honesty signal: the "borderline" flag (Hand-off #1, part A)

- **Decision.** `predict_public` returns `borderline: True` when the calibrated probability sits
  within `_PUBLIC_TIER_BORDERLINE_BAND = 0.05` of either cut-point; `PublicCheckupResult.borderline`
  carries it; `PublicRiskResult.jsx` shows a "your result sits close to a tier boundary" note.
- **Why.** A probability of 0.31 is reported as "Medium" and 0.29 as "Low," but they're
  statistically almost identical. Presenting a hard tier with no caveat implies a confidence the
  model doesn't have. This signal is **only meaningful because the model is calibrated** (Part 18.3)
  — the distance to the cut-point is only trustworthy if the probability is.
- **Benefit.** Honest uncertainty communication; a near-boundary user is nudged toward a
  professional checkup rather than over-trusting the tier.
- **Feature added.** A borderline notice on the public result, plus a `borderline` field other
  clients can consume.

## Part 20 — Provenance: never mistake proxied data for measured data (Hand-offs #1B + #2)

### 20.1 — Decision: stamp `_provenance` into a converted lead's first assessment
- **Decision.** When `convert_lead` builds the first assessment, it stores
  `inputs["_provenance"] = {derived_from, proxied_fields, estimated_fields, note}` —
  `derived_from = "public_screening"` for bridged leads, `"clinical_input"` otherwise. It rides
  inside the existing `inputs` JSON, so **no schema migration**.
- **Why.** After the Part 18.7 bridge, a converted-lead assessment is built from *proxied* clinical
  values (e.g. cholesterol band → a representative mg/dl), not measured ones. Nothing recorded that
  fact — a clinician could read a proxied estimate as if it were lab data. That's a patient-safety
  gap.
- **Benefit.** Proxied/estimated assessments are self-describing and auditable; the proxy decision
  is traceable per assessment.
- **Feature added.** A provenance record on every converted-lead assessment.

### 20.2 — Decision: centralize the proxy constants
- **Decision.** The magic numbers became named module constants in `leads.py`:
  `CHOL_BAND_TO_MGDL`, `GLUC_BAND_TO_FBS`, `_THALACH_AGE_FACTOR`.
- **Why.** Clinical assumptions buried inside a function body are invisible to the clinician who
  should review them. They're assumptions, not learned values, and deserve to be reviewable in one
  place.
- **Benefit.** A reviewer can audit and tune every public→clinical assumption without reading the
  function logic.
- **Feature added.** A single auditable home for the proxy mapping.

### 20.3 — Decision: surface provenance to doctors (and only doctors) in the UI
- **Decision.** `GET /api/doctor/patients/{id}/assessments` now returns `provenance` +
  `estimated_fields`; `PatientDetail.jsx` adds an **Assessment history** panel that badges
  public-screening assessments in amber ("Derived from public screening … proxied: cp, chol, fbs,
  thalach"). The history fetch only runs for the `doctor` role.
- **Why.** A record is only useful if it's *visible* where decisions are made. The only existing
  endpoint that lists a patient's assessments is doctor-only and **ownership-scoped** (the patient
  must be assigned to that doctor) — and that scoping is correct and must not be weakened. So the
  panel populates for doctors viewing their own patients; for other roles it simply doesn't render.
- **Benefit.** A doctor sees at a glance which assessments are built on measured vs proxied data —
  the provenance is actionable, not just stored. The doctor-only scoping (the load-bearing rule from
  Part 1) is preserved.
- **Feature added.** An assessment-history timeline on the patient page with a clear
  not-measured-data badge.

## Part 21 — Patient-data audit logging (Hand-off #3)

File 2 always had an audit log; File 1 — the service that actually reads and writes patient data —
logged nothing about *access*. This closes that gap. The sub-decisions:

### 21.1 — Decision: store the trail in a DB table (`audit_logs`), not a flat file
- **Why.** The whole point is to *answer questions* — "who accessed patient X?" — which means it
  must be queryable. A flat file isn't.
- **Benefit.** `GET /api/admin/audit?target_id=…` answers access questions directly.
- **Feature added.** A queryable `audit_logs` table + admin reader endpoint.

### 21.2 — Decision: log metadata only, never the sensitive values
- **Why.** If the audit log stored patient names / contact info / assessment inputs, it would become
  a *second copy of PII* to secure — doubling the attack surface to add accountability is a bad
  trade. So each row holds only: actor id+role, action verb, target type+id, client IP, timestamp.
- **Benefit.** Full accountability with **no new PII store**; the audit table is safe to expose to
  admins.
- **Feature added.** A privacy-preserving audit trail (`patient.view`, `patient.update`,
  `assessment.create`, `lead.convert`, `auth.login_success/_failure`, …).

### 21.3 — Decision: audit reads, not just writes
- **Why.** In healthcare, *viewing* a chart you shouldn't (the "snooping" scenario) is itself the
  event you most want to catch. Logging only mutations would miss it.
- **Benefit.** The trail captures unauthorized-looking access patterns, not just changes.
- **Feature added.** GET routes (e.g. `patient.view`, `patient.search`) are instrumented.

### 21.4 — Decision: fail-open (an audit failure must never break the user's action)
- **Why.** A logging fault must never block patient care. `record_audit` commits its own row and
  swallows+logs any exception. A stricter compliance system would fail-*closed*; for this project
  the documented choice is fail-open, and that choice is stated, not hidden.
- **Benefit.** Audit logging can never become an availability risk for the clinic app.
- **Feature added.** A resilient `record_audit` helper that's safe to call from any route.

### 21.5 — Decision: explicit helper calls in routes, not middleware
- **Why.** Middleware can't reliably know *which patient* a request touched or *who* the
  authenticated user is without re-parsing the route and token. Explicit calls know exactly the
  actor and target. The accepted cost — a new sensitive route must remember to call `record_audit`
  — is documented as a known limitation (a future auto-audit dependency could remove it).
- **Benefit.** Precise, correct audit rows (right actor, right target) instead of guessed ones.
- **Feature added.** Per-route audit instrumentation with accurate targets.

(Schema note: `audit_logs` is a *whole new table*, so `create_all` builds it on next startup — no
`_ensure_column` entry needed, which is only for columns added to pre-existing tables. And it is
**not** part of File 2's read-only surface — it stays off the `v_*` views and the allowlist.)

## Part 22 — Performance: killing the monitoring N+1 (Hand-off #4)

- **Decision.** Rewrite `flag_worsening_patients` and `monitored_patients` so each issues a
  **constant** number of queries: fetch the patients, then **one** `IN (...)` query for all their
  assessments newest-first, then stitch in Python (keep the latest 1–2 per patient). Signatures and
  return shapes are byte-for-byte unchanged.
- **Why.** Both functions previously ran one assessment query **per patient** inside a loop — the
  classic **N+1** pattern (21 queries for 20 patients). It scales linearly with the patient count
  and quietly gets slower as the clinic grows.
- **Why not `joinedload`?** That would eagerly load *every* assessment for every patient, but these
  functions only need the latest one or two. Pulling all of them and sorting in Python wastes
  transfer. The `IN (...)`-newest-first approach is constant queries *and* minimal data.
- **Benefit.** Constant query count regardless of clinic size (measured: **2–3 SELECTs for 15
  patients** instead of ~16) — the monitoring widgets stay fast at scale. Behaviour identical, so
  no route/frontend change.
- **Feature added.** A scalable monitoring section, plus a **regression guard**
  (`test_monitoring_uses_constant_queries_no_n_plus_1`) that counts queries so the N+1 can't
  silently return.
- **One subtlety worth knowing.** The regression test binds its query counter to `db.get_bind()`
  (the engine the *test session* actually uses), **not** `app.database.engine` — because conftest
  creates its own separate engine. The original hand-off listened on the app engine, which would
  have counted **zero** queries and passed vacuously; binding to the session's real engine was
  proven to count the genuine queries (so the guard actually guards).

## Part 23 — Phase-Three decision log (quick reference)

| Decision | Chosen | Rejected & why |
|---|---|---|
| Public model task | Risk-tier screener (binary→3 tiers) | 4-class subtype from risk factors — unlearnable, ~52% baseline, over-claims a diagnosis |
| Public training data | Real Kaggle ~70k dataset | The small ~746-row clinical file with cardiac features amputated |
| Public features | 10 objective inputs, disjoint from clinical | Overloading the clinical 21-field config — risks breaking the staff form |
| Calibration | `CalibratedClassifierCV` isotonic, cv=5 | Raw boosted-tree scores — not trustworthy enough to threshold into tiers |
| Eval metric | ROC-AUC / PR-AUC / recall | Accuracy — the very metric that masked the old model's failure |
| BMI | Derived on backend from height+weight | Asking the user for BMI — worse UX, error-prone |
| Diagnosis claim | Population estimate, never a diagnosis | "Real diagnosis" / auto-write to `assessments` (idea 3/4) — rejected upfront |
| Lead conversion | Bridge public→clinical + impute cardiac | Letting `predict()` crash on disjoint inputs (silently swallowed) |
| Borderline flag | Flag within 0.05 of a cut-point | Presenting a hard tier with no uncertainty caveat |
| Provenance | Stamp `_provenance` into `inputs` JSON | A schema migration / a parallel table — heavier, unnecessary |
| Proxy constants | Named, centralized in `leads.py` | Magic numbers inside the function — unreviewable |
| Provenance UI | Doctor-only, ownership-scoped history panel | Broadening the doctor endpoint to other roles — weakens the core scoping rule |
| Audit storage | DB table `audit_logs` | Flat file — not queryable ("who accessed X?") |
| Audit content | Metadata only | Logging values — creates a second PII store to secure |
| Audit scope | Reads **and** writes | Writes only — misses chart-snooping, the key healthcare case |
| Audit failure mode | Fail-open (never break the action) | Fail-closed — a logging fault could block patient care |
| Audit instrumentation | Explicit per-route helper calls | Middleware — can't know the precise patient/actor |
| Monitoring queries | Constant (`IN (...)` + stitch) | N+1 (per-patient query); `joinedload` (loads all assessments) |
| N+1 regression test | Counter bound to `db.get_bind()` | Listening on `app.database.engine` — vacuous (counts 0, conftest uses its own engine) |

---

## Part 24 — Token lifecycle: short-lived access + refresh + revocation (Hand-off #5)

The original auth used a single JWT with a 120-minute expiry — the same token on every
request, valid for two hours, with no way to cut it off early. Two consequences: a leaked
token stayed dangerous for up to two hours, and at minute 121 the user was hard-logged-out
mid-task. This hand-off replaces it with a standard two-token system plus per-user
revocation, and — crucially — keeps the common request path stateless.

### 24.1 — Decision: split into a short access token + a long refresh token
- **Decision.** Login now issues **two** tokens: an **access token** (15 min, sent on every
  request) and a **refresh token** (7 days, used *only* at `POST /api/auth/refresh` to mint a
  new access token). Lifetimes live in `config.py` (`ACCESS_TOKEN_EXPIRE_MINUTES = 15`,
  `REFRESH_TOKEN_EXPIRE_DAYS = 7`).
- **Why.** A single long-lived token forces a bad trade: long enough to be convenient means
  long enough to be dangerous if it leaks. Splitting the concern lets the *access* token be
  short (small exposure window) while the *refresh* token keeps the user logged in across
  days. Most requests stay a pure stateless JWT check — no DB hit on the hot path.
- **Benefit.** The exposure window of a leaked access token drops from 120 minutes to 15,
  with **no** loss of session convenience.
- **Feature added.** `create_refresh_token` in `security.py`; `/api/auth/refresh` endpoint;
  `TokenResponse` now carries both tokens.

### 24.2 — Decision: type-tag the tokens so they can't be swapped
- **Decision.** Each token carries a `type` claim (`"access"` / `"refresh"`). The auth
  dependency rejects anything whose type isn't `"access"`; the refresh endpoint rejects
  anything whose type isn't `"refresh"`.
- **Why.** Without this, a 7-day refresh token could be presented as a bearer access token on
  normal requests — which would completely defeat the point of the 15-minute access lifetime.
  The two token types must not be interchangeable.
- **Benefit.** A long-lived credential can never be used to authenticate ordinary requests;
  the short-access guarantee actually holds.
- **Feature added.** `type` enforcement in both `dependencies/auth.py` and the refresh route
  (verified by tests: refresh-as-access → 401, access-as-refresh → 401).

### 24.3 — Decision: revocation via a per-user `token_version`, not a session table
- **Decision.** Add an integer `token_version` to `User`. Every token embeds the version it
  was minted under (`ver`). On each request the auth dependency checks the token's `ver`
  against the user's current `token_version`; a mismatch is a 401. Bumping the user's version
  invalidates **all** their tokens instantly.
- **Why.** With no revocation, deactivating a user (`is_active = False`) still leaves their
  existing token valid until it expires — there's no way to *actively* cut off a compromised
  account. Two designs were weighed:
  - **Token versioning (chosen):** one integer on the user; the check rides along with the
    `is_active` lookup the dependency *already* does, so the hot path gains **no extra query**.
    It's revoke-all-per-user (you can't kill one device while keeping another).
  - **A refresh-token table (rejected for this project):** stores each issued token with a
    `revoked` flag, allowing *per-device* revocation and a session list — but adds a DB write
    on login, a DB lookup on every refresh, and a table to manage. The per-device granularity
    is a feature a clinic admin rarely needs, and the complexity isn't worth it here.
- **Benefit.** An admin can force-logout a user **everywhere, immediately** (password
  compromise, offboarding) for the cost of a single integer and no hot-path query.
- **Feature added.** `token_version` column; admin endpoint
  `POST /api/admin/users/{id}/revoke-sessions` that bumps it; the version check in the auth
  dependency and the refresh route (so a revoked user can't even mint new access tokens).

### 24.4 — Decision: re-validate the user at refresh time
- **Decision.** `/api/auth/refresh` doesn't just trust a well-formed refresh token — it
  re-loads the user and re-checks `is_active` **and** `token_version` before issuing a new
  access token.
- **Why.** The refresh token lives 7 days. If a user is deactivated or revoked on day 2, a
  stale refresh token must not be able to keep minting fresh 15-minute access tokens for the
  remaining 5 days. Revocation has to be honoured at the mint point, not just on normal
  requests.
- **Benefit.** Revocation and deactivation are effective within one access-token lifetime
  (≤15 min) across the *whole* system, including the refresh path.
- **Feature added.** Full user re-validation inside the refresh endpoint.

### 24.5 — Decision: silent refresh in the frontend (the piece that makes 15 minutes usable)
- **Decision.** The axios response interceptor in `apiClient.js` catches a 401, performs **one**
  silent `POST /api/auth/refresh`, retries the original request with the new access token, and
  only logs the user out if the refresh itself fails. Concurrent 401s share a single in-flight
  refresh (de-duped), and the refresh endpoint's own 401 never triggers a refresh loop.
- **Why.** With a naïve interceptor (the original "401 → logout"), a 15-minute access token
  would log the user out every 15 minutes — turning a security improvement into a UX
  regression. The refresh has to be invisible.
- **Benefit.** Short-lived tokens become completely transparent to the user; they stay logged
  in for days while every individual token is short-lived.
- **Feature added.** A refresh-and-retry response interceptor; `authService` stores the refresh
  token and exposes `getRefreshToken` / `setAccessToken`. (This logic was later extracted into a
  pure, dependency-injected `authErrorHandler` so it could be unit-tested — see Part 25.3.)

### 24.6 — Decision: keep File 2 compatible by *adding* claims, not changing them
- **Decision.** The access token keeps its existing claims (`user_id`, `email`, `role`) and only
  *adds* `type` and `ver`. File 2 is **not** modified.
- **Why.** File 2 decodes the same JWTs with the shared secret. Changing or removing a claim
  could break cross-service auth; *adding* claims is safe because File 2 ignores fields it
  doesn't check. A refresh token won't normally reach File 2 anyway (it's only sent to
  `/api/auth/refresh` on File 1).
- **Benefit.** The whole token redesign ships without touching File 2 — the services stay
  decoupled.
- **Feature added.** (Documented limitation, intentionally out of scope:) File 2 does **not**
  check `token_version`, so a revoked token could still be accepted *by File 2 only* until it
  expires (≤15 min). Making File 2 honour revocation instantly would require it to look up the
  user's version per call — turning it stateful, a deliberate trade-off declined here.

### 24.7 — The migration subtlety
`token_version` is a **new column on an existing table** (`users`), so unlike `audit_logs`
(a whole new table that `create_all` builds automatically), it needs an `_ensure_column`
entry in `main.py` for pre-existing MySQL databases. On fresh databases and the SQLite test
DB, `create_all` adds it automatically. (This is the mirror image of the Part 21 schema note:
new *table* → automatic; new *column* on an old table → needs `_ensure_column`.)

## Part 25 — Frontend testing: Vitest + React Testing Library (Hand-off #6)

The backend had a strong test suite from the start; the ~2,700-line frontend had **zero**
automated tests. This hand-off establishes the tooling and covers the highest-value pieces.
The theme is less "new feature" and more "make the most bug-prone UI logic verifiable."

### 25.1 — Decision: Vitest + React Testing Library + jsdom
- **Decision.** Use **Vitest** as the runner (it shares the project's Vite config), **React
  Testing Library** (RTL) to render and query components, and **jsdom** as the in-memory
  browser environment. A `test` block in `vite.config.js` sets `environment: "jsdom"` and a
  setup file loads `@testing-library/jest-dom` matchers.
- **Why.** Vitest is the natural fit for a Vite project (no separate build config, fast). RTL's
  philosophy — *test what the user sees and does, not the component's internals* — produces
  tests that survive refactors: you query by visible text and roles, not by implementation
  details, so a component can be rewritten internally and the tests still pass as long as the
  user-facing behaviour is unchanged.
- **Benefit.** A fast, low-maintenance frontend suite that runs anywhere and doesn't break on
  cosmetic refactors.
- **Feature added.** Frontend test tooling + `npm test` / `npm run test:watch` scripts.

### 25.2 — Decision: test the highest-value, logic-bearing components first
- **Decision.** Cover three things: the **public risk result** rendering (`PublicRiskResult`),
  the **`ProtectedRoute`** access guard, and the **token-refresh logic**. Skip trivial display
  components, library behaviour, and exact CSS classes.
- **Why.** Tests are only worth their maintenance cost where a bug would actually hurt and the
  logic is non-trivial. `RiskResult` has conditional rendering (the borderline notice show/hide)
  — a pure render test, no mocking. `ProtectedRoute` is security-critical (does it redirect the
  unauthenticated, bounce the wrong role, let admin through?). The refresh logic is the trickiest,
  most bug-prone code in the frontend. Testing styling or third-party libraries adds brittleness
  for no signal.
- **Benefit.** Maximum confidence per test; the suite documents the *intended behaviour* of the
  security- and honesty-critical UI.
- **Feature added.** `RiskResult.test.jsx` (4 cases, incl. borderline show/hide via
  `getByText`/`queryByText`) and `ProtectedRoute.test.jsx` (4 cases, with `authService` mocked
  to control auth state).

### 25.3 — Refactor the refresh logic for testability (the real lesson)
- **Status.** *Applied (Hand-off #6).* The two component suites (25.2) are in place, and this
  refactor — the natural follow-on — was carried out: the extraction below ships with its own
  unit tests, bringing the suite to 12 tests across 3 files.
- **Decision.** The token-refresh logic previously lived *inside* the axios response interceptor
  in `apiClient.js`, where it could only be tested by reaching into axios internals. It was
  extracted into a pure function `makeAuthErrorHandler(deps)` that takes its dependencies
  (`getRefreshToken`, `doRefresh`, `retry`, `logout`, `setAccessToken`) **injected**;
  `apiClient.js` then wires the real dependencies in. Behaviour is identical; the logic became
  trivially unit-testable.
- **Why.** When something is hard to test, that's usually a design smell — code that's hard to
  test is over-coupled. Rather than write a brittle test that pokes at axios's interceptor
  machinery (which would violate "test behaviour, not implementation"), inject the dependencies
  so the *logic* can be exercised in isolation with fakes.
- **Benefit.** Four behaviours that matter are now locked by fast, deterministic tests:
  (1) a 401 triggers refresh-and-retry, (2) a failed refresh logs out, (3) a 401 from the
  refresh endpoint itself doesn't loop, (4) it never retries more than once. The production code
  also got cleaner (a pure function with explicit dependencies) as a side effect.
- **Feature added.** `services/authErrorHandler.js` (the extracted handler), `apiClient.js`
  rewired to use it, and `authErrorHandler.test.jsx` (4 cases). This "refactor for testability by
  injecting dependencies" is itself a point worth making in an interview — and here it's actually
  done, with the handler unit-tested in isolation.

### 25.4 — Wire `npm test` into CI
- **Decision.** The existing frontend job in `.github/workflows/ci.yml` was extended to run
  `npm ci && npm test && npm run build` in `frontend/`, alongside the backend job.
- **Why.** A test suite that only runs locally rots. Running it on every push is what makes
  "full-stack testing" a real, enforced property rather than a one-time effort.
- **Benefit.** Frontend regressions are caught at push time, on both ends of the stack.
- **Feature added.** CI coverage for the frontend suite — the `frontend` job now tests before it
  builds, so a failing test fails the build.

## Part 26 — Phase-Three (continued) decision log

| Decision | Chosen | Rejected & why |
|---|---|---|
| Token model | Short access (15m) + refresh (7d) | One long-lived token — leak window too large, or hard logout mid-task |
| Token swap defence | `type` claim, enforced both ways | No type — a refresh token could authenticate requests, defeating short access |
| Revocation | Per-user `token_version` (rides the `is_active` lookup) | Refresh-token table — per-device granularity not worth the write/lookup/table cost here |
| Refresh validation | Re-check `is_active` + `ver` at refresh | Trusting a well-formed refresh token — would let a revoked user mint tokens for days |
| Frontend on 401 | Silent refresh + single retry, de-duped | Naïve "401 → logout" — would log users out every 15 minutes |
| File 2 + new claims | Only *add* `type`/`ver`; don't touch File 2 | Changing claims — risks breaking cross-service auth |
| Frontend test stack | Vitest + RTL + jsdom | Heavier setups; testing CSS/library internals — brittle, low signal |
| What to test | Render logic, route guard, refresh logic | Trivial components / styling — maintenance cost without payoff |
| Refresh testability | Extract pure `makeAuthErrorHandler(deps)` | Testing through axios internals — brittle, tests implementation not behaviour |
| `token_version` migration | `_ensure_column` (new column on old table) | Relying on `create_all` — it doesn't add columns to existing tables |

---

## Part 27 — Model-evaluation graphs: why these three, what they prove, how to explain them

The public screener's accuracy is the question a reviewer is most likely to challenge
("~0.81 — is that safe for a heart tool?"). Rather than answer with a single number,
the project ships three evaluation plots (generated by
`backend/app/ml/evaluate_public_model.py`) that together make a complete, honest case.
This part records *why these three plots*, what each one signifies, and how to defend
them in an interview.

### 27.1 — Framing decision: evaluate as a SCREENER, not a classifier
- **Decision.** Judge the public model by **ranking quality (ROC-AUC)** and especially
  **sensitivity/recall**, not by headline accuracy.
- **Why.** Accuracy is misleading for a screening task, particularly on an imbalanced or
  consequential target. A model that never flags anyone can still post a high accuracy on
  a low-prevalence population while being useless — and dangerous. For a heart screener the
  costs are asymmetric: a **false negative** (a truly at-risk person told they're fine) is
  far worse than a **false positive** (a healthy person sent for an unnecessary checkup).
  So the metric that matters is recall: *of the people who truly have elevated risk, what
  fraction did we flag?*
- **Benefit.** The evaluation reflects the real-world stakes of the tool, and pre-empts the
  naïve "is 81% good enough?" question with the correct lens.

### 27.2 — Graph 1: the confusion matrix (at the screening operating point)
- **What it shows.** A 2×2 grid of *counts of people* from the held-out test set: true
  negatives, false positives, **false negatives**, true positives. Rows = actual
  (had CVD or not); columns = predicted (flagged or not). Computed at the **screening
  threshold of 0.30** (the point at which the tool starts advising follow-up), not the
  default 0.50.
- **Why this graph.** It exposes *how* the model errs, not just how often — and the
  decisive cell is false negatives (bottom-left), the dangerous misses. Showing it at the
  0.30 threshold makes the sensitivity-tuning *visible*: a lower flag threshold shrinks the
  false-negative cell at the cost of more false positives — exactly the trade we want.
- **What it signifies for the project.** Direct, countable evidence that the screener is
  tuned to minimise dangerous misses. The annotated **recall = TP / (TP + FN)** is the
  headline number.
- **Why not just report accuracy.** Accuracy collapses the two error types into one number
  and hides the asymmetry that matters most here.

### 27.3 — Graph 2: the ROC curve (and AUC)
- **What it shows.** True-positive rate (sensitivity) vs. false-positive rate as the
  decision threshold is swept across its whole range; the dashed diagonal is random
  guessing. The **AUC ≈ 0.81** summarises the curve: the probability that a random
  truly-at-risk person is scored higher than a random healthy one.
- **Why this graph.** The confusion matrix is one threshold; the ROC curve is *every*
  threshold at once, so it measures the model's **intrinsic** ability to separate risk
  classes — independent of where the Low/Medium/High lines happen to be drawn. It cleanly
  separates "is the model good?" from "did I pick good cut-points?".
- **What it signifies.** 0.81 AUC is solid for a screener built only on self-reportable
  inputs (no ECG, no bloodwork) — comparable in spirit to established clinical risk scores.
- **Why not a precision-recall curve instead.** A PR curve is also defensible (and arguably
  better under heavy class imbalance); ROC was chosen because it is the most widely
  recognised single summary and the Kaggle target is fairly balanced. Worth being ready to
  say "I'd add a PR curve if the prevalence were low."

### 27.4 — Graph 3: the per-tier disease-rate bar chart
- **What it shows.** For each tier (Low / Medium / High), the *actual* percentage of people
  in that bucket who turned out to have CVD.
- **Why this graph.** It validates the *user-facing* output. The model emits a continuous
  probability, but users see a three-way label; this chart asks "do those labels track real
  risk?" If the bars rise **monotonically** (Low < Medium < High), the labels mean what a
  user assumes. It also makes the payoff of **calibration** (the isotonic step) concrete:
  trustworthy probabilities, bucketed, yield trustworthy tiers.
- **What it signifies.** Evidence that "High risk" genuinely corresponds to higher real risk
  than "Low" — i.e., the tiers are honest, not arbitrary.
- **Why not a calibration reliability diagram.** A reliability curve is the textbook way to
  show calibration, but it's harder for a non-specialist reviewer to read. The per-tier bar
  chart conveys the same "the labels are trustworthy" message in a form anyone understands —
  a deliberate choice for a portfolio audience. (Mentioning the reliability diagram as the
  more rigorous alternative is a good interview note.)

### 27.5 — How the three fit together (the one-paragraph story)
They answer three escalating questions. **ROC/AUC:** is the model any good at separating
at-risk from not, at all? (intrinsic quality, ~0.81). **Confusion matrix:** at the cut-point
I actually chose for screening, how do my errors split between dangerous misses and harmless
false alarms? (my operating-point decision, high recall). **Per-tier chart:** do the three
labels I show users actually correspond to rising real risk? (the output is honest). Decent
screener → tuned against dangerous misses → producing honest labels → never claiming to be a
diagnosis.

### 27.6 — How to explain them to an interviewer (script)
- **Opening reframe:** "It's a *screener*, not a diagnostic, so I evaluate it by sensitivity
  and ranking quality, not raw accuracy — because a missed at-risk person is far worse than a
  false alarm."
- **Confusion matrix:** "Counts of people at my screening threshold of 0.30. The cell I care
  about is false negatives — the misses. I set the threshold low on purpose to shrink it,
  accepting more false positives, because in this domain a false alarm just means an extra
  checkup."
- **ROC/AUC:** "AUC 0.81 means that for a random at-risk/healthy pair, the model ranks the
  at-risk person higher ~81% of the time. ROC is threshold-independent, so it measures the
  model itself, separate from where I drew the tier lines."
- **Per-tier chart:** "The actual disease rate rises across Low→Medium→High, so the labels
  users see are meaningful — that's the payoff of calibrating the probabilities."
- **Pre-empt the trap question ("is 81% safe?"):** "For a diagnostic, no. For a screener
  whose only action is to recommend professional follow-up — and that never presents output
  as a diagnosis — yes. The architecture guarantees a model output never reaches a patient as
  a verdict."
- **Volunteer the limitation (shows maturity):** "All three are measured on the Kaggle
  population, so they describe performance on people like that population; real clinic
  visitors could differ. I'd want prospective validation before trusting it on a new
  population."

### 27.7 — Implementation note
`evaluate_public_model.py` re-creates the *same* stratified `random_state=42` split that
training used, so these plots describe the genuine held-out test set (no train/test leakage)
and the numbers line up with what training reported. The plots are regenerated, never
hand-edited — and the README must show the **real** recall printed by the script, never a
placeholder.

## Part 28 — Database concurrency: two races, two different locks (Hand-off #12)

Two write paths in File 1 have a **check-then-act** gap that two near-simultaneous requests
can slip through. The fix is the same idea each time — make the safe guarantee live in the
*database operation*, not in an application-level "if" — but the *kind* of lock differs by
the shape of the problem. The headline lesson is choosing the right one for each.

### 28.1 — The two races
- **Double-convert on a lead.** `convert_lead` did `if lead.followed_up: 400` and then,
  separately, created a `Patient` and set `followed_up = True`. Two requests (a double-click,
  a retried POST) can both read `followed_up == False` before either writes it, and both
  create a patient — **one lead becomes two patient records.**
- **Lost update on a patient edit.** Two staff load the same patient, both edit, both PATCH.
  The second commit silently overwrites the first; the first editor's change vanishes with no
  error. This is the classic **lost-update** problem.

### 28.2 — Decision: pessimistic (atomic claim) for lead conversion
- **Decision.** Replace the read-then-check with a single conditional UPDATE that flips
  `followed_up` `False → True` and reports how many rows it changed:
  ```python
  claimed = db.query(Lead).filter(
      Lead.id == lead_id, Lead.followed_up == False
  ).update({"followed_up": True}, synchronize_session=False)
  if not claimed:           # rows == 0 -> someone else already claimed it
      db.rollback(); raise HTTPException(400, "Lead has already been converted")
  ```
- **Why pessimistic here.** Conversion **must happen exactly once** — the cost of getting it
  wrong is a duplicate patient, which is real damage. The database guarantees that only one
  concurrent statement can match `followed_up == False` and change the row; the loser sees
  `rows == 0` and is rejected. The decision is atomic *at the database*, so there is no window
  between the check and the act for a second request to exploit.
- **Why a conditional UPDATE rather than `SELECT … FOR UPDATE`.** `FOR UPDATE` row-locking
  also works on MySQL, but it is **not portable to SQLite**, and the whole test suite runs on
  SQLite. The conditional UPDATE gives the identical exactly-once guarantee, needs no new
  column, and behaves the same on both engines — so the tests still exercise the real code
  path. The redundant `lead.followed_up = True` later in the function was removed; the claim
  already set it.
- **Feature added.** Converting the same lead twice now reliably returns `400` the second
  time (`test_lead_converts_exactly_once`), and can never produce two patients from one lead.

### 28.3 — Decision: optimistic (version + 409) for patient edits
- **Decision.** Add an integer `version` counter to `Patient`. `PatientOut` returns it so a
  client knows what it read; `PatientUpdate` accepts it back. On PATCH, if the client sent a
  version and it no longer matches the row, reject with **409 Conflict**; otherwise apply the
  change and increment the counter:
  ```python
  expected = data.pop("version", None)
  if expected is not None and (p.version or 0) != expected:
      raise HTTPException(409, "This patient was changed by someone else. Reload and try again.")
  ... apply fields ...
  p.version = (p.version or 0) + 1
  ```
- **Why optimistic here.** Edit conflicts on the same patient are **rare**, and *blocking* a
  reader for the whole duration of someone else's edit form would hurt UX for no real benefit.
  Optimistic locking lets both editors proceed freely and only intervenes at the moment of
  the conflicting write — it **detects** the stale write instead of preventing concurrency.
  The second writer gets a clean 409 ("reload and try again") rather than silently clobbering
  the first.
- **Why backward-compatible.** If a client doesn't send `version`, the check is skipped and
  the behaviour falls back to last-write-wins — so old/other clients keep working and the
  guarantee protects exactly the clients that opt in by round-tripping the token.
- **Migration.** `version` is a new column on the existing `patients` table, so — like
  `token_version` (Part 24) — it is added by a guarded `_ensure_column` ALTER on MySQL
  startup; SQLite test DBs get it from `create_all`. No migration tool.
- **Feature added.** A stale edit is now rejected with 409 instead of overwriting
  (`test_stale_version_is_rejected_409`); every successful edit bumps the version
  (`test_update_increments_version`); versionless edits still succeed
  (`test_update_without_version_still_works`).
- **Follow-up (frontend).** For the lock to protect real users and not just be *available*,
  the patient edit form should read `patient.version`, send it in the PATCH body, and on a 409
  show a "this record changed — reload" message. The backend already defends any client that
  sends a version; wiring the form is a small, separable follow-up.

### 28.4 — The transferable idea
The same root cause — *check-then-act across two statements* — has two correct fixes, and
which one to reach for depends on the cost of a conflict and how often it happens:

| | Lead conversion | Patient edit |
|---|---|---|
| Frequency of conflict | rare, but catastrophic (duplicate record) | rare, recoverable (lost edit) |
| Strategy | **Pessimistic** — block the second writer | **Optimistic** — let both run, detect the stale one |
| Mechanism | atomic conditional `UPDATE` (rows affected) | `version` counter compared on write → 409 |
| On conflict | loser gets 400 | loser gets 409 "reload" |

Knowing *which* lock fits *which* problem — and that the guarantee must live in the database
operation, never in an application-level `if` — is the systems-thinking signal this hand-off
is about. All changes are backward-compatible; 61 backend tests pass (56 + 5 new in
`backend/tests/test_concurrency.py`).

---

## Part 29 — Going live and staying live: deployment, the July outage, and the December database move

Parts 1–28 are about building the system. This part is about running it on the public internet
for $0, and what that taught. The runbook is `DEPLOYMENT.md`. This part explains the *why*.

### 29.1 — The free-tier stack (July 2026)

| Piece | Choice | Why |
|---|---|---|
| Frontend | **Vercel** | The React app builds to static files, so a CDN can serve them free, with HTTPS and no sleeping. `frontend/vercel.json` rewrites every path to `index.html`, so client-side routes like `/staff/admin` survive a refresh. |
| Backend | **Render** free web service, Docker | The backend needs scikit-learn, numpy and scipy pinned to the versions the models were trained with (Part 4). Building `backend/Dockerfile.prod` from GitHub gives the deployed backend exactly those versions. `render.yaml` (a Render "blueprint") keeps the infrastructure reviewable in the repo. |
| Database | **Aiven** free MySQL (replaced in December, 29.3) | File 1's schema is MySQL, and File 2's whole isolation story is MySQL grants on views. |

Decisions inside that:
- **One uvicorn worker (`WEB_CONCURRENCY=1`).** Each worker loads scikit-learn, pandas and both
  models into its own memory, and four workers exceeded the free instance's 512 MB. One worker
  is plenty for demo traffic, and it keeps the in-memory rate limiter correct, since that
  limiter is per-process.
- **Force-add the two `.pkl`s.** Render builds from GitHub, and a git-ignored model means a
  backend that boots but can't predict. They're small (266 KB and 2.2 MB), so tracking them is
  cheaper than any artifact store.
- **`seed_admin.py` reads `ADMIN_EMAIL` / `ADMIN_PASSWORD`.** Production must never be seeded
  with the demo password `admin12345`. Render's free plan has no shell, so seeding runs once from
  a developer machine against the production URL.
- **`VITE_API_URL` is baked in at build time.** Vite substitutes it during the build, so changing
  the backend URL means redeploying the frontend, not restarting it.
- **CORS is an explicit allow-list (`ALLOWED_ORIGINS`)** set to the exact Vercel origin, with no
  wildcard.

### 29.2 — The July outage: the database vanished and everything hung (13–16 July 2026)

**What happened.** The Aiven database disappeared. It turned out to be powered off, not deleted.
The symptom was the worst kind: no error anywhere, just a public checkup button stuck on
"Analysing…" forever. Three faults were stacked:

1. **Schema setup ran at import time.** With the database unreachable, the process died before it
   could serve. Render's edge then held connections open with nothing behind them, so requests
   neither failed nor succeeded.
2. **The health check asked the wrong question.** `render.yaml` pointed Render's health check at
   `/health`, which returns 503 when the database is down. Render only routes traffic to healthy
   instances, so a database outage made it stop sending *any* traffic, even to routes that need
   no database.
3. **Deploys had silently stopped.** Render was crash-looping an old commit instead of building
   new pushes, and Vercel was connected to a stub repo with the same project name. The fixes sat
   on GitHub, unbuilt.

**Decisions and why.**
- **Move schema setup into a startup (lifespan) handler that retries briefly, then boots anyway
  in degraded mode.** A missing dependency should degrade the service, not kill it. The public
  screener touches no table, so it keeps working with the database entirely absent, and the
  clinic's free front door stays open through a database outage.
- **Return 503, not 500, for database-connection errors.** 503 says "infrastructure unavailable,
  retry later". 500 would blame the request.
- **Give the MySQL engine a 5-second connect timeout.** Without one, a dead host ties up the
  worker for the operating system's TCP timeout, which can be minutes. Fail fast and say why.
- **On the frontend: a 60-second request timeout, a "server may be waking up" hint after 8
  seconds, and an error that names the real fault.** 60 seconds because a legitimate free-tier
  cold start takes about 50. The hint because a silent spinner can't be diagnosed.
- **Split liveness from readiness.** `/livez` ("is the process up?") never touches the database
  and always returns 200, and the platform health check uses it. `/health` ("can we reach the
  database?") keeps its 200/503 contract for monitoring and File 2. Conflating the two questions
  is what turned a partial outage into a total one.
- **Declare `autoDeploy: true` in `render.yaml`** instead of inheriting the platform default, so
  the intent is visible in review and a silent regression is harder to miss.

**The transferable idea:** design for the dependency failing. A partial outage that is loud (a
503 in milliseconds with a clear message) beats a total outage that is silent (an infinite
spinner).

### 29.3 — The December move: Aiven to TiDB Cloud Starter (24–28 December 2026)

**What happened.** The site went down again with the same database symptom, but this time the
July work paid off. `/livez` returned 200, `/health` returned 503 `database: unreachable`, login
returned 503, and the public checkup **kept working**. The outage was partial and diagnosable in
a single request. Powering the database back on failed, though. The Aiven console said *"Free
MySQL plans are no longer available. Upgrade the service to the MySQL developer-1 plan to keep
using it."* Aiven had ended free MySQL.

**Decision 1: move instead of paying.** Upgrading Aiven would have restored the old data with no
work, but it costs a monthly fee, and the requirement was $0. Free MySQL hosting had narrowed:
PlanetScale had also dropped its free plan, Oracle's Always Free MySQL is reported to be
reachable only from inside Oracle Cloud, and the remaining tiny plans (around 10 MB) are too
small. **TiDB Cloud Starter** was chosen because it's free with a $0 spending limit and no card,
offers about 5 GiB, speaks the MySQL protocol, enforces TLS, and has a region (AWS Oregon) next
to Render's.

**Decision 2: no code change, because the code was already portable.** The models use generic
SQLAlchemy types (`String(36)` UUIDs, generic `JSON`). There are no stored procedures or
triggers, and the lead claim is a conditional `UPDATE` rather than `SELECT … FOR UPDATE` (Part
28). All of that was originally chosen so the test suite could run on SQLite. The same
discipline meant a different database engine accepted the schema unchanged, and `create_all`
built every table on first boot. Swapping the host took one environment variable.

**Decision 3: don't migrate the old data.** It was demo data (seeded patients and leads), and
reading it out of Aiven would have meant paying for the upgrade first. The new database started
empty, and the admin was re-seeded with a fresh password that was never pasted into a chat.

**Decision 4: trust the system CA bundle and delete the committed Aiven certificate.** Aiven used
a private certificate authority, so its CA file had to be committed and referenced
(`ssl_ca=certs/aiven-ca.pem`). TiDB's certificate chains to a public root, so
`ssl_ca=/etc/ssl/certs/ca-certificates.crt` (shipped in `python:3.11-slim`) plus
`ssl_verify_cert` and `ssl_verify_identity` gives full verification with nothing in the repo.
`backend/certs/aiven-ca.pem` was removed.

**Decision 5: open TiDB's IP access list to `0.0.0.0/0`.** Render's free plan has no static
outbound IP, so there's nothing narrower to allow. The database stays protected by mandatory TLS
and a generated password. A paid plan with static outbound IPs would allow a tighter rule.

**Obstacles (each cost one round-trip):**

| Symptom | Cause | Fix |
|---|---|---|
| `Access denied … (using password: YES)` | "Generate Password" was clicked again, which cancelled the copied password | Reset it once and copy it immediately |
| Connects from a laptop but not from Render | TiDB's access list held only the laptop's IP | Allow `0.0.0.0/0` |
| TiDB's suggested URL didn't work | It used `mysql+mysqldb://` (that driver isn't installed), `ssl_mode=` (PyMySQL doesn't recognise it) and a `<CA_PATH>` placeholder | `mysql+pymysql://…?ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true` |

**Verified after the move:** `/health` returned `{"status":"ok","database":"ok"}`, admin login
returned 200, CORS allowed the Vercel origin, and the admin staff and monitoring endpoints
returned 200. Every suite passes: 67 backend, 28 File 2 and 12 frontend tests.

**A caveat carried forward for File 2:** on TiDB Starter every database user name must start with
the cluster's prefix, so the `clinic_readonly` user in `readonly_setup.sql` needs adapting, and
File 2's connector needs TLS settings, before File 2 can be deployed against it
(`FILE2_READINESS.md` §2).

### 29.4 — Decision log (quick reference)

| Decision | Chosen | Instead of | Why |
|---|---|---|---|
| Frontend host | Vercel | — | Free static CDN, HTTPS, never sleeps |
| Backend host | Render free (Docker) | — | $0, and it builds the production image from GitHub with the pinned ML versions |
| Worker count | 1 | 4 | 512 MB can't hold four copies of the models |
| Platform health check | `/livez` (liveness) | `/health` (readiness) | A database outage mustn't stop traffic to routes that need no database |
| Behaviour when the DB is down | Boot degraded and return 503 fast | Crash at import, then hang | A partial, loud outage beats a total, silent one |
| Database host (December) | TiDB Cloud Starter | Paying for Aiven; Oracle Always Free; tiny free plans | Free, MySQL-compatible, enough storage, public TLS endpoint |
| Old data | Start fresh | Pay to export it from Aiven | It was demo data |
| TLS trust | System CA bundle | A committed cert file | A public CA leaves nothing to commit or rotate |
| Database access list | `0.0.0.0/0` | An IP allow-list | Render free has no static outbound IP; TLS and the password protect it |

---

*End of guide. Parts 1–9: File 1. Parts 10–17: File 2. Parts 18–23: Phase Three (accuracy,
honesty, accountability). Parts 24–26: hardening the auth lifecycle and adding full-stack
test coverage. Part 27: evaluating the screener honestly and being able to defend it. Part 28:
closing the two concurrency races with the right lock for each. Part 29: getting it live for $0
and keeping it live through two database outages. Six sentences tie it all together —
**never trust the model with the security boundary; enforce it in the database**;
**never let a model output (or a proxied input) claim more certainty than it has; record what
was estimated and audit who saw it**; **make the credentials short-lived and revocable, and
make the bug-prone logic testable by isolating it**; **measure an ML feature by the metric
that matches its real-world stakes — for a screener, sensitivity over accuracy — and show the
evidence rather than asserting a number**; **put concurrency guarantees in the database
operation itself, choosing pessimistic locking when an action must happen exactly once and
optimistic locking when conflicts are rare but silent overwrites are unacceptable**; and
**design for the platform failing: separate "is the process up" from "is the database
reachable", keep the database-free paths working, and keep the code portable enough that losing
a provider costs one environment variable.***
