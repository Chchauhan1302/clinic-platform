# Deploying the clinic platform (free tier)

This guide deploys **File 1 only** (the clinic app) for **$0/month**:

| Piece | Where | Why |
|---|---|---|
| Frontend (React/Vite) | **Vercel** (Hobby, free) | Static build, global CDN, HTTPS |
| Backend (FastAPI) | **Render** (free web service) | Runs `backend/Dockerfile.prod` |
| Database (MySQL-compatible) | **TiDB Cloud Starter** (free) | Speaks the MySQL protocol, requires TLS, about 5 GiB free, no credit card |

**Live deployment:** frontend https://cardio-clinic-platform.vercel.app · backend
https://clinic-backend-x83t.onrender.com (`/livez` for liveness, `/health` for database readiness).

> **History.** The database started on Aiven's free MySQL plan (July 2026). Aiven ended free
> MySQL in December 2026, and the service could no longer be powered on without upgrading to a
> paid plan. On 2026-12-28 the database moved to TiDB Cloud Starter. The app needed **no code
> change**, only a new `DATABASE_URL`. The old Aiven data (demo patients and leads) was **not**
> carried over. `PROJECT_GUIDE.md` Part 29 explains why.

File 2 (`mcp_query_server/`) is **not** deployed, because it needs a funded `OPENAI_API_KEY`.
Everything except the Ask DB page works without it.

**How long it stays up with no visitors:**

| Piece | When idle |
|---|---|
| Vercel | A static site. It never sleeps. |
| Render | Spins down after **15 minutes** without traffic. The next request takes **about a minute** to wake it. 750 free hours a month covers one service running all the time. |
| TiDB Starter | Scales to zero when idle and wakes on the next query. |

---

## Step 0: Make the repo deploy-ready (one-time, already done)

The two model `.pkl`s are git-ignored, but Render builds from GitHub, so the backend image
needs them **in the repo**. They're small (266 KB and 2.2 MB):

```bash
git add -f backend/app/ml/heart_disease_multiclass_model.pkl \
           backend/app/ml/heart_disease_public_model.pkl
git add render.yaml frontend/vercel.json DEPLOYMENT.md backend/Dockerfile.prod backend/seed_admin.py
git commit -m "Add free-tier deployment config"
git push origin main
```

`git add -f` force-adds past the `*.pkl` ignore rule once; after that they're tracked
normally. The raw and derived CSVs stay ignored because the app doesn't need them at runtime.

## Step 1: Create the database on TiDB Cloud Starter

1. Sign up at https://tidbcloud.com and click **Create Resource**. Choose these settings:
   - **Plan:** Starter.
   - **Compatibility mode:** **MySQL Compatible**. Don't choose PostgreSQL; the app is MySQL-only.
   - **Instance name:** anything you like, for example `clinic-db`.
   - **Cloud provider and region:** **AWS, Oregon (us-west-2)**, the same region as Render's
     default, so every query has a short trip.
   - **Spending limit:** **$0**. With this it can never bill you ("No credit card required").
2. When the cluster is ready, click **Connect** and choose:
   - **Connection type:** **Public**
   - **Connect with:** **SQLAlchemy**
   - **Operating system:** **Debian / Ubuntu / Arch**, which is what the Render image runs.

   Then click **Generate Password** and copy it immediately. **Each click cancels the previous
   password**, so click it once. Note the **host**
   (`gateway01.us-west-2.prod.aws.tidbcloud.com`), the **port** (`4000`) and the **user**
   (`<prefix>.root`).
3. **Let Render in.** TiDB's IP access list may allow only the address you set it up from.
   Render's free plan has no fixed outbound IP, so add a rule allowing **`0.0.0.0/0`** (for
   example, named `render`). The database is still protected by TLS and the generated password.
4. Open the cluster's **SQL Editor** and run `CREATE DATABASE clinicdb;`

Your production `DATABASE_URL` (used in steps 2 and 3) is:

```
mysql+pymysql://<prefix>.root:PASSWORD@gateway01.us-west-2.prod.aws.tidbcloud.com:4000/clinicdb?ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true
```

TiDB's dialog shows a slightly different string. Change three things in it:

| TiDB shows | Use instead | Why |
|---|---|---|
| `mysql+mysqldb://` | `mysql+pymysql://` | The backend installs PyMySQL, not `mysqlclient` |
| `/test` | `/clinicdb` | The database you created in step 4 |
| `ssl_mode=VERIFY_IDENTITY&ssl_ca=<CA_PATH>` | `ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true` | PyMySQL doesn't understand `ssl_mode`, and `<CA_PATH>` is a placeholder |

Leave out the `<` `>` brackets and quotes. If a password ever contains `@ : / ? # %`, regenerate
it, because those characters break the URL.

**Why there's no certificate file in the repo:** TiDB's server certificate is issued by a public
certificate authority, so the system CA bundle in `python:3.11-slim`
(`/etc/ssl/certs/ca-certificates.crt`) can verify it. Aiven used a private CA, which is why the
old setup committed `backend/certs/aiven-ca.pem`. That file was removed in the move. TLS stays
mandatory either way: TiDB refuses unencrypted connections.

## Step 2: Deploy the backend on Render

1. Sign up at https://render.com, choose **New**, then **Blueprint**, and connect the GitHub repo.
   Render reads [`render.yaml`](render.yaml) and proposes the `clinic-backend` service.
2. Fill in the two environment variables it asks for:
   - `DATABASE_URL`: the URL from step 1.
   - `ALLOWED_ORIGINS`: a placeholder for now (for example `http://localhost:3000`). You'll set
     the real Vercel URL in step 5.
3. Deploy. The first build takes a few minutes because it installs scikit-learn and its
   dependencies. On boot, the startup handler runs `create_all` and the guarded column
   migrations, which creates every table in the empty database. There's no separate migration
   step. If the database is unreachable, the backend retries briefly, then starts anyway in
   **degraded mode**: the public checkup still works and database routes return 503.
4. Check both endpoints and note the URL:
   - `/livez` returns `{"status":"alive"}`. This means the process is up, and it's what Render's
     health check uses.
   - `/health` returns `{"status":"ok","database":"ok"}`. This means the database is reachable.

To change `DATABASE_URL` later, go to **Environment**, edit the value, then click **Save, rebuild
and deploy**.

**Don't point Render's health check at `/health`.** Render stops sending traffic to an instance
whose health check fails, so a database outage would take down even the public screener, which
needs no database (see `PROJECT_GUIDE.md` Part 29.2).

## Step 3: Seed the first admin (run locally, once)

Render's free plan has no shell, so run the seeder on your own machine in a one-off container of
the backend image. This needs Docker Desktop running, but you don't have to install
scikit-learn locally. Run it from the repo root.

**PowerShell (one line):**

```powershell
docker compose run --rm --no-deps -T -e DATABASE_URL='mysql+pymysql://<prefix>.root:PASSWORD@gateway01.us-west-2.prod.aws.tidbcloud.com:4000/clinicdb?ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true' -e SECRET_KEY=seed-only -e ADMIN_EMAIL=admin@clinic.com -e ADMIN_PASSWORD='a-long-strong-password' backend python seed_admin.py
```

**bash:**

```bash
docker compose run --rm --no-deps -T \
  -e DATABASE_URL='mysql+pymysql://<prefix>.root:PASSWORD@gateway01.us-west-2.prod.aws.tidbcloud.com:4000/clinicdb?ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true' \
  -e SECRET_KEY=seed-only -e ADMIN_EMAIL=admin@clinic.com -e ADMIN_PASSWORD='a-long-strong-password' \
  backend python seed_admin.py
```

Keep the URL in **single quotes**. It contains `&`, which the shell would otherwise treat as an
operator. `--no-deps` stops Compose from starting the local MySQL container, and `SECRET_KEY` is
needed only so the app's config imports. On success it prints
`Created admin@clinic.com / (from ADMIN_PASSWORD env)`.

**Pick a strong password.** There's no change-password endpoint yet, so the seeded password is
permanent. `ADMIN_EMAIL` must use a real top-level domain (`.local` and `.example` are rejected).

**Don't run `seed_data.py` against production.** Its demo doctors and patients all use the
public password `demo12345`.

## Step 4: Deploy the frontend on Vercel

1. Sign up at https://vercel.com, choose **Add New**, then **Project**, and import the repo.
2. Set **Root Directory** to `frontend`. The framework is detected as Vite automatically.
3. Add one environment variable:
   - `VITE_API_URL`: the Render URL from step 2, with no trailing slash, for example
     `https://clinic-backend-xxxx.onrender.com`.

   This value is baked in **at build time**, so changing it later needs a redeploy.
4. Deploy. You get `https://<project>.vercel.app`. The committed `frontend/vercel.json` rewrites
   every path to `index.html`, so deep links like `/staff/admin` still work after a refresh.
5. In **Settings**, then **Git**, confirm the connected repository is **this** repo. In July 2026
   Vercel turned out to be watching a separate stub repo with the same project name, so new
   commits never deployed.

## Step 5: Point CORS at the real frontend

Back in Render, open `clinic-backend`, then **Environment**, and set:

```
ALLOWED_ORIGINS=https://<project>.vercel.app
```

Use `https://` and no trailing slash. Separate multiple origins with commas. Saving restarts the
service.

## Step 6: Verify end to end

1. `https://clinic-backend-xxxx.onrender.com/health` returns `{"status":"ok","database":"ok"}`.
2. Open the Vercel URL and run a **public checkup**. A risk tier appears, along with the
   department contact details.
3. **Log in** at `/login` with the admin from step 3, then create staff from the admin
   dashboard (it calls `POST /api/admin/staff`).
4. Save a lead with consent, then convert it from the assistant view.

## Troubleshooting (every row happened for real)

| Symptom | Cause | Fix |
|---|---|---|
| `/livez` returns 200, but `/health` returns 503 `database: unreachable` and login returns 503 | The backend is up but can't reach the database, so it's running in degraded mode | Check the database is running and `DATABASE_URL` is right. In Render's **Logs**, the line after `health check: database unreachable` names the cause. |
| `(1045, "Access denied … (using password: YES)")` | Wrong password. Usually **Generate Password** was clicked again, which cancels the copied one. | Reset the password once, then update `DATABASE_URL` on Render (**Save, rebuild and deploy**). |
| It connects from your PC but not from Render | TiDB's IP access list allows only your own address | Add an access rule for `0.0.0.0/0` |
| `No module named 'MySQLdb'` | The URL starts with `mysql+mysqldb://` | Use `mysql+pymysql://` |
| A TLS or file error mentioning `<CA_PATH>` | TiDB's placeholder was left in the URL | Use `ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true` |
| `ValueError: invalid literal for int() with base 10: '<4000>'` | Placeholder angle brackets were left in the URL | Remove every `<` and `>` |
| New commits never reach Render | Auto-deploy had silently stopped (July 2026) | Use **Manual Deploy**, then **Deploy latest commit**. `render.yaml` now declares `autoDeploy: true` explicitly. |
| Vercel shows a 404 or an old frontend | **Root Directory** isn't `frontend`, or the wrong repo is connected | Fix it in Settings, then redeploy with the build cache unchecked |
| The Aiven console says "Free MySQL plans are no longer available" | Aiven ended free MySQL in December 2026 | This is why the database moved to TiDB (see History above) |

## Known production limitations (accepted for the free demo)

- **Cold starts:** about a minute after 15 minutes idle (Render free).
- **Ask DB page:** doctors and admins can see it, but its queries fail because File 2 isn't
  deployed. Deploying it later means a second Render service, a funded `OPENAI_API_KEY`, running
  `backend/db/readonly_setup.sql` and `mcp_query_server/db/scoping_grants.sql` against the
  database, and setting `VITE_MCP_URL` on Vercel. **TiDB caveat:** on Starter every user name
  must begin with the cluster's prefix (for example `<prefix>.clinic_readonly`), so the
  `CREATE USER 'clinic_readonly'@'%'` in `readonly_setup.sql` has to be adapted first. File 2's
  database connection also has no TLS settings yet, and TiDB requires TLS (see
  `FILE2_READINESS.md` §2).
- **In-memory rate limiting** is fine here (a single instance with one worker).
- **Tokens live in `localStorage`** (not httpOnly cookies). That's acceptable for a portfolio
  demo and is noted as a hardening follow-up.
- **No migration tool:** schema changes rely on `create_all` and the guarded `_ensure_column`
  calls in `main.py`, the same as locally.
- **Free tiers change.** Aiven ended free MySQL in late 2026. The app uses generic SQLAlchemy
  types and standard SQL (no stored procedures, triggers or vendor-specific columns), so moving
  to another MySQL-compatible host means a new `DATABASE_URL` and a re-seed. Keep it that way.
