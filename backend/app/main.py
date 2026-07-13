import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError

from app.database import engine, Base
from app.core.config import settings
from app.routes import auth, public, patients, doctor, admin, leads
from app.models import db_models  # ensure models are imported before create_all

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)
logger = logging.getLogger("clinic")

# The database may still be booting (docker compose, a platform restart). Retry a few
# times before giving up — but give up we must, rather than block forever. See lifespan().
DB_INIT_ATTEMPTS = 5
DB_INIT_BACKOFF_SECONDS = 3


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


def _init_schema():
    """create_all + the lightweight migrations for columns added after their table
    first existed. Raises if the database is unreachable — the caller decides what
    that means."""
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "mysql":
        with engine.begin() as conn:
            _ensure_column(conn, "assessments", "estimated_fields", "estimated_fields JSON")
            _ensure_column(conn, "leads", "converted_patient_id", "converted_patient_id CHAR(36)")
            _ensure_column(conn, "patients", "is_monitored", "is_monitored TINYINT(1) NOT NULL DEFAULT 0")
            _ensure_column(conn, "patients", "monitored_reason", "monitored_reason TEXT")
            _ensure_column(conn, "patients", "monitored_at", "monitored_at DATETIME")
            _ensure_column(conn, "users", "token_version", "token_version INTEGER NOT NULL DEFAULT 0")
            _ensure_column(conn, "patients", "version", "version INTEGER NOT NULL DEFAULT 0")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Set up the schema at startup — deliberately NOT at import time.

    If schema setup runs at import and the database is unreachable, the process dies
    before it can serve anything. The hosting platform's edge then accepts connections
    and holds them open with no upstream to answer, so a database outage presents to
    users as an app that hangs forever rather than one that says it is down — the
    hardest possible failure to diagnose. Instead: retry briefly (the DB may just be
    starting), then boot anyway and serve DEGRADED, where /health returns 503 and
    DB-backed routes fail fast with 503 (see database_unavailable_handler)."""
    for attempt in range(1, DB_INIT_ATTEMPTS + 1):
        try:
            _init_schema()
            logger.info("startup: database schema ready")
            break
        except Exception:
            if attempt == DB_INIT_ATTEMPTS:
                logger.exception(
                    "startup: database unreachable after %d attempts — serving in DEGRADED mode "
                    "(check DATABASE_URL; /health will report 503)",
                    DB_INIT_ATTEMPTS,
                )
            else:
                logger.warning(
                    "startup: database not ready (attempt %d/%d), retrying in %ds",
                    attempt, DB_INIT_ATTEMPTS, DB_INIT_BACKOFF_SECONDS,
                )
                await asyncio.sleep(DB_INIT_BACKOFF_SECONDS)
    yield


app = FastAPI(title="Cardiology Clinic Platform", version="1.0.0", lifespan=lifespan)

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


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
async def database_unavailable_handler(request: Request, exc: Exception):
    """The database is unreachable (down, deleted, or wrong DATABASE_URL). Say so with a
    503 rather than a generic 500: this is infrastructure being absent, not a bug in the
    request, and the client needs to know it's worth retrying. Only connectivity errors
    land here — ProgrammingError/IntegrityError are real faults and still fall through to
    the 500 handler below."""
    logger.error(
        "database unavailable on %s %s: %s", request.method, request.url.path, type(exc).__name__
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "The service is temporarily unable to reach its database. Please try again shortly."},
    )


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


@app.get("/livez")
def livez():
    """LIVENESS — is this process up? Never touches the database, so it is always 200
    while we can answer at all.

    This is what the hosting platform's health check must point at. Gating liveness on the
    database would mean a database outage takes the entire app OFF the network — the
    platform sees an unhealthy instance and stops routing to it, so nothing answers at all,
    not even the routes that need no database (the public screener). The outage would then
    present as an infinite hang rather than a clear error, which is the exact failure this
    endpoint exists to prevent. Readiness — 'can I reach the DB?' — is /health below."""
    return {"status": "alive"}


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
