# app/routes/admin_routes.py

import logging
import subprocess
import sys
from pathlib import Path
from fastapi import (
    APIRouter, Request, Depends, Form,
    UploadFile, File, Query, HTTPException
)
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.db import get_db
from app.models import Job
from app.job_factory import create_job
from app.admin_tools import admin_tools

logger = logging.getLogger("airisk")
router = APIRouter(tags=["Admin"])

# ============================================================
# DOCKER CONTAINER MANAGEMENT
# ============================================================

def get_docker_container_status(service_name: str):
    """Check if a Docker service is running."""
    import subprocess as sp
    try:
        result = sp.run(
            ["docker-compose", "-f", "docker-compose-local.yaml", "ps", "-q", service_name],
            capture_output=True, text=True, timeout=10, cwd=Path(__file__).resolve().parents[2]
        )
        if result.returncode == 0 and result.stdout.strip():
            # Check if container is actually running
            container_id = result.stdout.strip()
            status_result = sp.run(
                ["docker", "inspect", "--format", "{{.State.Status}}", container_id],
                capture_output=True, text=True, timeout=5
            )
            if status_result.returncode == 0:
                return status_result.stdout.strip() == "running"
        return False
    except Exception:
        return False


def start_docker_service(service_name: str):
    """Start a specific Docker service."""
    import subprocess as sp
    try:
        project_root = Path(__file__).resolve().parents[2]
        result = sp.run(
            ["docker-compose", "-f", "docker-compose-local.yaml", "up", "-d", service_name],
            capture_output=True, text=True, timeout=60, cwd=project_root
        )
        return result.returncode == 0, result.stdout + result.stderr
    except Exception as e:
        return False, str(e)


def stop_docker_service(service_name: str):
    """Stop a specific Docker service."""
    import subprocess as sp
    try:
        project_root = Path(__file__).resolve().parents[2]
        result = sp.run(
            ["docker-compose", "-f", "docker-compose-local.yaml", "stop", service_name],
            capture_output=True, text=True, timeout=30, cwd=project_root
        )
        return result.returncode == 0, result.stdout + result.stderr
    except Exception as e:
        return False, str(e)


# ============================================================
# WORKER SERVICE (Docker Container)
# ============================================================

@router.post("/admin/worker/start", include_in_schema=False)
async def worker_start(request: Request):
    """Start worker service via Docker."""
    
    # Check if already running
    if get_docker_container_status("worker"):
        return {"status": "already-running", "note": "Worker container is already running"}

    # Start the worker service
    success, output = start_docker_service("worker")
    
    if success:
        logger.info("[admin] Started worker container")
        return {"status": "worker-started", "method": "docker"}
    else:
        logger.error(f"[admin] Failed to start worker: {output}")
        return {"status": "error", "detail": output}


@router.post("/admin/worker/stop", include_in_schema=False)
async def worker_stop(request: Request):
    """Stop worker service via Docker."""
    
    success, output = stop_docker_service("worker")
    
    if success:
        logger.info("[admin] Stopped worker container")
        return {"status": "worker-stopped", "method": "docker"}
    else:
        logger.error(f"[admin] Failed to stop worker: {output}")
        return {"status": "error", "detail": output}


@router.get("/admin/worker/status", include_in_schema=False)
def worker_status():
    """Check worker service status via Docker."""
    running = get_docker_container_status("worker")
    return {"running": running, "method": "docker"}


# ============================================================
# DISCOVERY SERVICE (Docker Container)
# ============================================================

@router.post("/admin/discovery/start", include_in_schema=False)
async def discovery_start(request: Request):
    """Start discovery service via Docker."""
    
    # Check if already running
    if get_docker_container_status("discovery"):
        return {"status": "already-running", "note": "Discovery container is already running"}

    # Start the discovery service
    success, output = start_docker_service("discovery")
    
    if success:
        logger.info("[admin] Started discovery container")
        return {"status": "discovery-started", "method": "docker"}
    else:
        logger.error(f"[admin] Failed to start discovery: {output}")
        return {"status": "error", "detail": output}


@router.post("/admin/discovery/stop", include_in_schema=False)
async def discovery_stop(request: Request):
    """Stop discovery service via Docker."""
    
    success, output = stop_docker_service("discovery")
    
    if success:
        logger.info("[admin] Stopped discovery container")
        return {"status": "discovery-stopped", "method": "docker"}
    else:
        logger.error(f"[admin] Failed to stop discovery: {output}")
        return {"status": "error", "detail": output}


@router.get("/admin/discovery/status", include_in_schema=False)
def discovery_status():
    """Check discovery service status via Docker."""
    running = get_docker_container_status("discovery")
    return {"running": running, "method": "docker"}


# ============================================================
# DB / IMPORT / EXPORT / MISC
# ============================================================

@router.post("/db/reset")
def reset_db(request: Request, confirm: str = Form(default="")):
    return admin_tools.admin_db_reset(request, confirm)

@router.get("/export/risks.xlsx")
def export_risks(db: Session = Depends(get_db)):
    return admin_tools.export_risks_xlsx(db)

@router.post("/import/aiid")
async def import_aiid(
    request: Request,
    incidents_file: UploadFile = File(...),
    reports_file: UploadFile = File(...),
    dry_run: bool = Form(False),
    use_llm: bool = Form(False),
):
    return await admin_tools.admin_import_aiid(
        request, incidents_file, reports_file, dry_run, use_llm
    )

@router.post("/switch_llm")
def switch_llm(request: Request, mode: str = Form(...)):
    return admin_tools.switch_llm(request, mode)

@router.get("/llm_status")
def llm_status():
    return admin_tools.llm_status()


@router.post("/admin/reset-stuck-jobs")
def reset_stuck_jobs(
    older_than_minutes: int = 30,
    db: Session = Depends(get_db),
):
    """
    Reset jobs that have been stuck in 'running' state for longer than
    older_than_minutes (default 30). Moves them back to 'pending' so the
    worker can retry them. Safe to call at any time.
    """
    from datetime import datetime, timedelta
    from app.models import Job, AIIDJob

    cutoff = datetime.utcnow() - timedelta(minutes=older_than_minutes)

    stuck_jobs = (
        db.query(Job)
        .filter(Job.status == "running")
        .filter(Job.updated_at < cutoff)
        .all()
    )
    stuck_aiid = (
        db.query(AIIDJob)
        .filter(AIIDJob.status == "running")
        .filter(AIIDJob.updated_at < cutoff)
        .all()
    )

    reset_ids = []
    for job in stuck_jobs + stuck_aiid:
        job.status = "pending"
        job.last_error = f"reset from stuck 'running' state at {datetime.utcnow().isoformat()}"
        job.updated_at = datetime.utcnow()
        reset_ids.append(job.id)

    db.commit()
    return {
        "reset": len(reset_ids),
        "job_ids": reset_ids,
        "older_than_minutes": older_than_minutes,
    }


@router.post("/admin/cleanup", include_in_schema=False)
def cleanup_processes():
    """Clean up Docker containers (no more PID management)."""
    try:
        # Stop all containers and restart them cleanly
        import subprocess as sp
        project_root = Path(__file__).resolve().parents[2]
        
        # Stop all services
        result = sp.run(
            ["docker-compose", "-f", "docker-compose-local.yaml", "down"],
            capture_output=True, text=True, timeout=30, cwd=project_root
        )
        
        if result.returncode == 0:
            return {"status": "cleaned", "method": "docker", "note": "All containers stopped cleanly"}
        else:
            return {"status": "error", "detail": result.stderr}
            
    except Exception as e:
        return {"status": "error", "detail": str(e)}


# ============================================================
# JOBS
# ============================================================

@router.post("/jobs/enqueue", include_in_schema=False)
def enqueue_job(url: str = Form(...), db: Session = Depends(get_db)):
    u = url.strip()
    existing = (
        db.query(Job)
        .filter(Job.url == u)
        .filter(Job.status.in_(["pending", "running"]))
        .first()
    )

    if existing:
        return {"job_id": existing.id, "status": existing.status, "note": "already queued"}

    job = create_job(db, url=u, kind="ingest", source="manual", aiid_context=None)
    return {"job_id": job.id, "status": job.status, "note": "enqueued"}
