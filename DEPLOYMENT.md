# Deploying the clinic platform (free tier)

This guide deploys **File 1 only** (the clinic app) for **$0/month**:

| Piece | Where | Why |
|---|---|---|
| Frontend (React/Vite) | **Vercel** (free) | Static build, global CDN, HTTPS |
| Backend (FastAPI) | **Render** (free web service) | Runs `backend/Dockerfile.prod` |
| Database (MySQL 8) | **Aiven** (free MySQL plan) | Managed MySQL with TLS |

File 2 (`mcp_query_server/`) is **not** deployed — it needs a funded
`OPENAI_API_KEY`. Everything except the Ask DB page works without it.

**Free-tier trade-off to know:** Render free services spin down after ~15 min
idle; the first request after that takes ~50 s to wake. Fine for a demo.

---

## Step 0 — Get the repo deploy-ready (one-time)

The two model `.pkl`s are git-ignored, but Render builds from GitHub, so the
backend image needs them **in the repo** (they're small: 266 KB + 2.2 MB):

```bash
git add -f backend/app/ml/heart_disease_multiclass_model.pkl \
           backend/app/ml/heart_disease_public_model.pkl
git add render.yaml frontend/vercel.json DEPLOYMENT.md backend/Dockerfile.prod backend/seed_admin.py
git commit -m "Add free-tier deployment config"
git push origin main
```

(`git add -f` force-adds past the `*.pkl` ignore rule once; after that they're
tracked normally. The raw/derived CSVs stay ignored — they're not needed at runtime.)

## Step 1 — Aiven: create the MySQL database

1. Sign up at https://aiven.io (GitHub login works) → **Create service** →
   **MySQL** → the **Free** plan → pick a region near you.
2. When it's running, open the service's **Overview** page and note:
   - **Host** (like `mysql-xxxxx-yourproject.aivencloud.com`)
   - **Port** (like `12345`)
   - **User** `avnadmin` + its **password**
   - **Database** `defaultdb`
3. Download the **CA certificate** (`ca.pem`) from the same page and save it as
   `backend/certs/aiven-ca.pem`, then commit it — a CA certificate is public
   key material, not a secret:

   ```bash
   git add backend/certs/aiven-ca.pem && git commit -m "Add Aiven CA cert" && git push
   ```

Your production `DATABASE_URL` (used in steps 2 and 3) is:

```
mysql+pymysql://avnadmin:PASSWORD@HOST:PORT/defaultdb?ssl_ca=certs/aiven-ca.pem
```

The `ssl_ca` path is relative to the backend working directory (`/app` in the
container), so it resolves to the committed cert. Aiven **requires** TLS —
without `ssl_ca` the connection is refused.

## Step 2 — Render: deploy the backend

1. Sign up at https://render.com → **New** → **Blueprint** → connect the
   GitHub repo. Render reads [`render.yaml`](render.yaml) and proposes the
   `clinic-backend` service.
2. Fill in the two env vars it asks for:
   - `DATABASE_URL` — the Aiven URL from step 1
   - `ALLOWED_ORIGINS` — put a placeholder for now (e.g. `http://localhost:3000`);
     you'll set the real Vercel URL in step 4.
3. Deploy. First build takes a few minutes (installs scikit-learn etc.).
   On first boot `create_all` creates every table in the empty Aiven DB —
   there is no separate migration step.
4. Verify: `https://clinic-backend-XXXX.onrender.com/health` → `{"status":"ok"...}`
   (200). Note this URL.

## Step 3 — Seed the first admin (run locally, once)

Render's free tier has no shell, so run the seeder from your machine against
the Aiven DB (from `backend/`, PowerShell shown). **Pick a strong password** —
there is no change-password endpoint yet, so the seeded password is permanent:

```powershell
cd backend
$env:DATABASE_URL="mysql+pymysql://avnadmin:PASSWORD@HOST:PORT/defaultdb?ssl_ca=certs/aiven-ca.pem"
$env:SECRET_KEY="anything-local"        # required for import; not used by seeding
$env:ADMIN_EMAIL="admin@clinic.com"     # must be a real TLD
$env:ADMIN_PASSWORD="a-long-strong-password"
python seed_admin.py
```

Do **not** run `seed_data.py` against production unless you want the demo
doctors/patients (all with password `demo12345`) publicly loggable-into.

## Step 4 — Vercel: deploy the frontend

1. Sign up at https://vercel.com → **Add New → Project** → import the repo.
2. Set **Root Directory** to `frontend` (framework auto-detects as Vite).
3. Add one environment variable:
   - `VITE_API_URL` = the Render URL from step 2 (no trailing slash),
     e.g. `https://clinic-backend-xxxx.onrender.com`
   (This is baked in **at build time** — changing it later needs a redeploy.)
4. Deploy → you get `https://<project>.vercel.app`. The committed
   `frontend/vercel.json` rewrites all paths to `index.html` so deep links
   like `/staff/admin` work on refresh.

## Step 5 — Point CORS at the real frontend

Back in Render → `clinic-backend` → **Environment**: set

```
ALLOWED_ORIGINS=https://<project>.vercel.app
```

Save (the service restarts). Multiple origins are comma-separated.

## Step 6 — Verify end-to-end

1. Open the Vercel URL → run a **public checkup** → a risk tier renders and
   the department contact shows.
2. **Login** at `/login` with the admin from step 3 → create staff via the
   admin dashboard (`POST /api/admin/staff` behind the UI).
3. Save a lead with consent → convert it from the assistant view.

## Known production limitations (accepted for the free demo)

- **Cold starts:** ~50 s after 15 min idle (Render free).
- **Ask DB page:** visible to doctor/admin but its queries fail — File 2 isn't
  deployed. Deploying it later = a second Render service + `OPENAI_API_KEY` +
  running `backend/db/readonly_setup.sql` + `mcp_query_server/db/scoping_grants.sql`
  against Aiven, and setting `VITE_MCP_URL` on Vercel.
- **In-memory rate limiting** is fine here (single instance, 1 worker).
- **Tokens live in `localStorage`** (not httpOnly cookies) — acceptable for a
  portfolio demo; noted as a hardening follow-up.
- **No migration tool:** schema changes rely on `create_all` + the guarded
  `_ensure_column` calls in `main.py`, same as local.
