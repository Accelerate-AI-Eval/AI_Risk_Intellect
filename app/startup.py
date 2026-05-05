# app/startup.py
import asyncio
import logging
import sys
import os
from sqlalchemy import inspect, text
from app.db import Base, engine
import warnings

logger = logging.getLogger("airisk")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./airisk.db")

def _suppress_benign_proactor_errors():
    """Temporary stub to suppress Windows Proactor warnings if they appear."""
    try:
        # On Windows, asyncio's Proactor loop can emit harmless 'connection lost' warnings.
        warnings.filterwarnings("ignore", message=".*Proactor.*")
    except Exception:
        pass
        
# --- Windows event loop policy fix (must run before loop starts) ---
if sys.platform.startswith("win"):
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass


# --- Ensure tables and columns exist -----------------------------------------
def ensure_extraction_columns() -> None:
    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("extractions")}
    with engine.begin() as conn:
        if "evidence_verified" not in cols:
            # PostgreSQL: BOOLEAN, SQLite: INTEGER (both work with SQLAlchemy)
            conn.execute(text("ALTER TABLE extractions ADD COLUMN evidence_verified BOOLEAN"))
        if "evidence_repair" not in cols:
            conn.execute(text("ALTER TABLE extractions ADD COLUMN evidence_repair VARCHAR(64)"))


def ensure_job_columns() -> None:
    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("jobs")}
    with engine.begin() as conn:
        if "batch" not in cols:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN batch VARCHAR"))
        if "kind" not in cols:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN kind VARCHAR"))
        if "source" not in cols:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN source VARCHAR"))
        if "aiid_context" not in cols:
            # PostgreSQL has native JSON support, SQLite uses TEXT
            if DATABASE_URL.startswith("postgresql"):
                conn.execute(text("ALTER TABLE jobs ADD COLUMN aiid_context JSONB"))
            else:
                conn.execute(text("ALTER TABLE jobs ADD COLUMN aiid_context JSON"))


def ensure_review_columns() -> None:
    """Add HITL review_status column to risks if it doesn't exist yet."""
    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("risks")}
    with engine.begin() as conn:
        if "review_status" not in cols:
            conn.execute(text(
                "ALTER TABLE risks ADD COLUMN review_status VARCHAR DEFAULT 'auto_approved'"
            ))


def run_startup_migrations() -> None:
    """Ensures DB tables and migrations run before app startup.

    All three ECS services (web, worker, discovery) call this on boot. Postgres
    DDL on the same table from concurrent sessions can deadlock or race, so we
    serialize the create_all + ALTER TABLE block behind a Postgres advisory
    lock. SQLite (local dev) silently no-ops the lock calls.
    """
    # 727274 == ord('A')*ord('R')*1000 + bespoke constant; just needs to be a
    # stable int unique to this app.
    ADVISORY_LOCK_KEY = 727274
    is_postgres = DATABASE_URL.startswith("postgresql")

    with engine.begin() as conn:
        if is_postgres:
            conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": ADVISORY_LOCK_KEY})
        try:
            logger.info("Creating database tables with new schema...")
            Base.metadata.create_all(bind=engine)
            # Log the table list so ops can confirm new tables landed.
            tables = sorted(Base.metadata.tables.keys())
            logger.info("Database tables ensured (%d): %s", len(tables), ", ".join(tables))

            # Add columns to existing tables when upgrading from older versions
            for label, fn in [
                ("extraction columns", ensure_extraction_columns),
                ("job columns",        ensure_job_columns),
                ("review columns",     ensure_review_columns),
            ]:
                try:
                    fn()
                except Exception as e:
                    logger.warning("%s migration skipped: %s", label, e)
        finally:
            if is_postgres:
                conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": ADVISORY_LOCK_KEY})


def suppress_benign_proactor_errors(loop, context):
    """Suppress Windows-specific disconnect warnings."""
    exc = context.get("exception")
    msg = (context.get("message") or "").lower()
    if isinstance(exc, ConnectionResetError) or "forcibly closed by the remote host" in msg:
        logger.debug("Suppressed benign Proactor disconnect: %s", exc or msg)
        return
    loop.default_exception_handler(context)
