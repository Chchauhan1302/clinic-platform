import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.database import engine, Base
from app.core.config import settings
from app.routes import auth, public, patients, doctor, admin, leads
from app.models import db_models  # ensure models are imported before create_all

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)
logger = logging.getLogger("clinic")

Base.metadata.create_all(bind=engine)


def _ensure_column(conn, table: str, column: str, ddl: str):
    """Add a column if it's missing. MySQL has no `ADD COLUMN IF NOT EXISTS`, so
    check information_schema first. SQLite test DBs already get new columns from
    the model via create_all, so this runs for MySQL only."""
    exists = conn.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": column},
    ).scalar()
    if not exists:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))
        logger.info("migration: added %s.%s", table, column)


# Lightweight startup migrations for columns added after the tables first existed.
if engine.dialect.name == "mysql":
    with engine.begin() as conn:
        _ensure_column(conn, "assessments", "estimated_fields", "estimated_fields JSON")
        _ensure_column(conn, "leads", "converted_patient_id", "converted_patient_id CHAR(36)")
        _ensure_column(conn, "patients", "is_monitored", "is_monitored TINYINT(1) NOT NULL DEFAULT 0")
        _ensure_column(conn, "patients", "monitored_reason", "monitored_reason TEXT")
        _ensure_column(conn, "patients", "monitored_at", "monitored_at DATETIME")
        _ensure_column(conn, "users", "token_version", "token_version INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "patients", "version", "version INTEGER NOT NULL DEFAULT 0")

app = FastAPI(title="Cardiology Clinic Platform", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info("%s %s -> %s (%.0fms)", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Last-resort handler: log the traceback, return a clean 500 (no internals leaked)."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(auth.router)
app.include_router(public.router)
app.include_router(patients.router)
app.include_router(doctor.router)
app.include_router(admin.router)
app.include_router(leads.router)


@app.get("/health")
def health():
    """Liveness + DB connectivity. Returns 503 if the database is unreachable so
    orchestrators (and File 2's own readiness checks) can detect a degraded backend."""
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("health check: database unreachable")
        db_ok = False
    status = {"status": "ok" if db_ok else "degraded", "database": "ok" if db_ok else "unreachable"}
    return JSONResponse(status_code=200 if db_ok else 503, content=status)
