# Clinic Platform — Status Note

**Checked:** 2026-12-24 · **Updated:** 2026-12-28

## 1. What the project does

This repo holds two separate parts.

**File 1: the cardiology clinic platform** (FastAPI + React + MySQL, in `backend/` and `frontend/`)
- **Public heart checkup** (`/`, no login). A visitor enters basic numbers (age, BP, height and weight, cholesterol and glucose band, lifestyle). A calibrated ML screener returns a **Low, Medium or High risk tier** plus the department's contact details. It is not a diagnosis, and nothing is stored.
- **Leads.** If the visitor consents, their result is saved as a lead so the clinic can follow up.
- **Staff portal** (`/login`) with three roles:
  - **Assistant:** creates, searches and edits patients; runs the 21-feature clinical model (4 classes: none, angina, CAD, MI); converts leads into patients; flags patients for monitoring.
  - **Doctor:** sees **only the patients assigned to them**, their assessment history, and the monitoring list.
  - **Admin:** everything above, plus creating staff, assigning patients to doctors, clinic-wide monitoring, revoking sessions, and the audit log.
- **Monitoring:** patients are flagged automatically when their risk class rises, or added by staff.
- **Audit log:** records who viewed or changed which record (metadata only, no patient details).
- **Security:** 15-minute access tokens with 7-day refresh tokens, per-user session revocation, rate limits on public endpoints, and no public signup.

**File 2: the "Ask DB" query server** (in `mcp_query_server/`)
- Doctors and admins can ask plain-English questions, which an LLM (OpenAI) turns into SQL.
- It is **read-only**: SQL is checked to be SELECT-only, it uses a low-privilege DB account that can only read restricted views, and doctors are limited to their own patients.

## 2. Is everything working?

| Check | Result |
|---|---|
| Frontend tests | ✅ 12 of 12 pass |
| Backend tests | ✅ 67 of 67 pass (run in Docker on 2026-12-28) |
| File 2 (Ask DB) tests | ✅ 28 of 28 pass (run in Docker) |
| Docs and config | ✅ Updated for the TiDB move. The obsolete Aiven certificate and an unused duplicate `.env.example` were removed. |
| Known gaps | ⚠️ No change-password feature. ⚠️ The patient-edit conflict check isn't wired into the UI. ⚠️ File 2 (Ask DB) isn't deployed. |

## 3. Is the hosted site working? **Yes. Fully live again since 2026-12-28.**

| Piece | URL | Status |
|---|---|---|
| Frontend (Vercel) | https://cardio-clinic-platform.vercel.app | ✅ Up |
| Backend (Render) | https://clinic-backend-x83t.onrender.com | ✅ `/health` returns `{"status":"ok","database":"ok"}` |
| Database (TiDB Cloud Starter, free) | `gateway01.us-west-2.prod.aws.tidbcloud.com:4000`, database `clinicdb` | ✅ Connected. The admin account `admin@clinic.com` is seeded. |

Verified: admin login returns 200, the Vercel origin passes the cross-site (CORS) check, and the admin staff and monitoring pages return 200.

**What happened:** Aiven discontinued free MySQL in December 2026, so the old database was switched off and can't be restored without paying. It was replaced by TiDB Cloud Starter. The Aiven data (old patients and leads) was **not** carried over, and the new database started empty.

**Lessons from the move:**
- `DATABASE_URL` must use `mysql+pymysql://`, not the `mysqldb` driver TiDB's dialog may suggest.
- TiDB's `ssl_mode=` and `<CA_PATH>` placeholder must be replaced with `ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true`.
- TiDB's firewall must allow `0.0.0.0/0`, because Render's free plan has no fixed outbound address.

## 4. How the database was moved to TiDB Cloud Starter (repeat this if it ever needs redoing)

TiDB Cloud Starter is a free, MySQL-compatible database (about 5 GiB, TLS required). The app needs **no code changes**, and Vercel needs nothing either. Only Render's `DATABASE_URL` changes. The full click-by-click runbook, with a troubleshooting table, is **[`DEPLOYMENT.md`](DEPLOYMENT.md), steps 1–3**. In short:

1. **Create the database.** At https://tidbcloud.com create a **Starter** cluster: **MySQL Compatible**, **AWS Oregon (us-west-2)**, spending limit **$0**.
2. **Get the connection details.** Click **Connect**, choose **Public** and **SQLAlchemy**, then click **Generate Password** once. Each click cancels the previous password.
3. **Let Render in.** In TiDB's networking settings, add an IP access rule for `0.0.0.0/0`.
4. **Create the app's database.** In the **SQL Editor**, run `CREATE DATABASE clinicdb;`
5. **Point Render at it.** In `clinic-backend`, open **Environment** and set `DATABASE_URL` to
   `mysql+pymysql://USER:PASSWORD@HOST:4000/clinicdb?ssl_ca=/etc/ssl/certs/ca-certificates.crt&ssl_verify_cert=true&ssl_verify_identity=true`
   (no `<` `>` brackets, no quotes). Then click **Save, rebuild and deploy**. The backend creates all the tables when it starts.
6. **Create the admin account.** With Docker Desktop running, use the one-off container command in `DEPLOYMENT.md` step 3. Keep the URL in single quotes, because it contains `&`.
7. **Verify.** https://clinic-backend-x83t.onrender.com/health should return `{"status":"ok","database":"ok"}`. Then log in at https://cardio-clinic-platform.vercel.app/login.

## 5. How long it stays live with no activity

| Piece | When idle |
|---|---|
| Frontend (Vercel Hobby) | A static site that doesn't sleep. It stays up indefinitely. |
| Backend (Render Free) | Sleeps after **15 minutes** without traffic. The next visitor waits **about a minute** while it wakes. No inactivity deletion is documented, and 750 free hours a month covers one always-on service. |
| Database (TiDB Starter) | Scales to zero when idle and wakes on the next query. No inactivity pause or deletion is documented. |

So the site stays up **indefinitely**, and the first visit after more than 15 minutes of quiet takes about a minute. The real risk is a provider changing its free tier, as Aiven just did.

**Don't run `seed_data.py` against production.** Its demo accounts use the public password `demo12345`.
