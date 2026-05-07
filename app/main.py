# app/main.py
"""
AI Risk Scraper — Refactored FastAPI entrypoint
-----------------------------------------------
This version initializes the FastAPI app, database, and routers.
All business logic, routes, and utilities are now modularized for clarity.
"""

import asyncio
import logging
import sys
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

# --- Import startup + migrations ---------------------------------------------
from app.startup import run_startup_migrations, Base, engine
from app.db import get_db
from app.routes import ingest_routes, dashboard_routes, admin_routes, job_routes, analytics_routes, aiid_job_routes, auth_routes
from app.routes.review_routes import router as review_routes
from app.exports.export_routes import router as export_routes
from app.admin_tools import admin_tools
from app.workers import state

# --- Windows event loop fix ---------------------------------------------------
if sys.platform.startswith("win"):
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass

# --- FastAPI app initialization ----------------------------------------------
app = FastAPI(title="AI Risk Scraper (Refactored)")

# --- CORS middleware for React client ----------------------------------------
_cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _cors_origins],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# --- Run migrations on startup -----------------------------------------------
# Register all ORM models on Base.metadata before create_all.
# Use `from app import models`, not `import app.models` — the latter rebinds
# the name `app` to the package and shadows the FastAPI instance above.
from app import models as _orm_models  # noqa: F401

run_startup_migrations()

# --- App startup state --------------------------------------------------------
@app.on_event("startup")
async def init_states():
    """Initialize runtime flags and event handlers."""
    state.worker_enabled = False
    state.worker_task = None
    state.discovery_enabled = False
    state.discovery_task = None
    state.discovery_stop = None

    # Clean up any orphaned worker processes from previous runs
    # No more PID cleanup needed - Docker handles process lifecycle
    logging.getLogger("airisk").info("Using Docker for process management - no PID cleanup needed")

    # Windows cleanup handler
    if sys.platform.startswith("win"):
        loop = asyncio.get_running_loop()
        from app.startup import suppress_benign_proactor_errors
        loop.set_exception_handler(suppress_benign_proactor_errors)

    logging.getLogger("airisk").info("Startup complete: worker=OFF discovery=OFF")


# --- Static file + template serving ------------------------------------------
_templates_dir = str((Path(__file__).parent / "templates").resolve())
_static_dir = str((Path(__file__).parent / "static").resolve())
app.mount("/static", StaticFiles(directory=_static_dir), name="static")


# --- Logging configuration ----------------------------------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("airisk")
logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
logger.propagate = False

@app.middleware("http")
async def _log_requests(request, call_next):
    """Simple request logger middleware."""
    start = asyncio.get_event_loop().time()
    response = await call_next(request)
    dur_ms = int((asyncio.get_event_loop().time() - start) * 1000)
    logger.info('http %s %s %dms', request.method, request.url.path, dur_ms)
    return response


# --- Include routers ----------------------------------------------------------
app.include_router(ingest_routes.router)
app.include_router(dashboard_routes.router)
app.include_router(admin_routes.router)
app.include_router(job_routes.router, prefix="/api")
app.include_router(aiid_job_routes.router, prefix="/api")
app.include_router(analytics_routes.router, prefix="/api/analytics")
app.include_router(auth_routes.router)
app.include_router(export_routes)
app.include_router(review_routes)

# Import and include health routes
from app.routes.health_routes import router as health_router
app.include_router(health_router)

# --- Root & health endpoints --------------------------------------------------
from fastapi.responses import RedirectResponse

@app.get("/")
def root():
    return RedirectResponse(url="/docs")

