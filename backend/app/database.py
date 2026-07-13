from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.core.config import settings

# Bound how long a connection attempt may take. Without this, an unreachable MySQL host
# (dead, deleted, or firewalled) leaves the driver waiting on the OS TCP timeout — which
# can be minutes — so a request neither succeeds nor fails and the caller just hangs.
# Fail in seconds instead; main.py turns that failure into a 503. SQLite takes no such
# argument, and tests run on SQLite, so this is MySQL-only.
_connect_args = {"connect_timeout": 5} if settings.DATABASE_URL.startswith("mysql") else {}

# pool_pre_ping avoids MySQL "server has gone away" on idle connections
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
