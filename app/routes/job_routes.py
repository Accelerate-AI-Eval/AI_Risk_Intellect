# app/routes/job_routes.py

from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, asc
from typing import Optional, List, Literal
from datetime import datetime

from app.db import get_db
from app.models import Job
from app.job_factory import create_job

router = APIRouter(tags=["Jobs"])


# --- Response Models ---
def job_to_dict(job: Job) -> dict:
    """Convert Job model to dictionary."""
    return {
        "id": job.id,
        "url": job.url,
        "status": job.status,
        "tries": job.tries,
        "last_error": job.last_error,
        "batch": job.batch,
        "kind": job.kind,
        "source": job.source,
        "aiid_context": job.aiid_context,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


# --- 1. GET /api/jobs - List jobs with filtering and pagination ---
@router.get("/jobs")
def list_jobs(
    status: Optional[str] = Query(None, description="Filter by status"),
    kind: Optional[str] = Query(None, description="Filter by kind"),
    source: Optional[str] = Query(None, description="Filter by source"),
    order: Literal["asc", "desc"] = Query("desc", description="Sort order by ID"),
    limit: int = Query(50, ge=1, le=200, description="Number of jobs to return"),
    offset: int = Query(0, ge=0, description="Number of jobs to skip"),
    db: Session = Depends(get_db),
):
    """List jobs with optional filtering and pagination."""
    
    # Build base query
    query = db.query(Job)
    
    # Apply filters
    if status and status != "all":
        query = query.filter(Job.status == status)
    if kind and kind != "all":
        query = query.filter(Job.kind == kind)
    if source and source != "all":
        query = query.filter(Job.source == source)
    
    # Get total count before pagination
    total = query.count()
    
    # Apply ordering
    if order == "asc":
        query = query.order_by(asc(Job.id))
    else:
        query = query.order_by(desc(Job.id))
    
    # Apply pagination
    jobs = query.offset(offset).limit(limit).all()
    
    return {
        "jobs": [job_to_dict(job) for job in jobs],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < total,
    }


# --- 2. GET /api/jobs/stats - Get job statistics ---
@router.get("/jobs/stats")
def get_job_stats(db: Session = Depends(get_db)):
    """Get job statistics grouped by status, kind, and source."""
    
    # Status counts
    status_counts = (
        db.query(Job.status, func.count(Job.id))
        .group_by(Job.status)
        .all()
    )
    
    # Kind counts
    kind_counts = (
        db.query(Job.kind, func.count(Job.id))
        .group_by(Job.kind)
        .all()
    )
    
    # Source counts
    source_counts = (
        db.query(Job.source, func.count(Job.id))
        .group_by(Job.source)
        .all()
    )
    
    # Total count
    total_jobs = db.query(Job).count()
    
    # Calculate average processing time for completed jobs
    # Use started_at and completed_at for accurate timing, fallback to created_at/updated_at
    completed_jobs = (
        db.query(Job)
        .filter(Job.status == "done")
        .all()
    )
    
    avg_processing_time = 0.0
    if completed_jobs:
        total_processing_time = 0
        valid_jobs = 0
        
        for job in completed_jobs:
            processing_time = None
            
            # Prefer started_at -> completed_at for accurate timing
            if job.started_at and job.completed_at:
                processing_time = (job.completed_at - job.started_at).total_seconds()
            # Fallback to created_at -> updated_at for older jobs
            elif job.created_at and job.updated_at:
                processing_time = (job.updated_at - job.created_at).total_seconds()
            
            # Only include reasonable processing times (between 1 second and 2 hours)
            if processing_time and 1 <= processing_time <= 7200:
                total_processing_time += processing_time
                valid_jobs += 1
        
        if valid_jobs > 0:
            avg_processing_time = total_processing_time / valid_jobs
    
    # Recent activity (last 24 hours)
    from datetime import datetime, timedelta
    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
    
    recent_jobs = (
        db.query(Job)
        .filter(Job.created_at >= twenty_four_hours_ago)
        .count()
    )
    
    recent_completed = (
        db.query(Job)
        .filter(Job.status == "done")
        .filter(Job.updated_at >= twenty_four_hours_ago)
        .count()
    )
    
    return {
        "total": total_jobs,
        "by_status": {status: count for status, count in status_counts},
        "by_kind": {kind: count for kind, count in kind_counts},
        "by_source": {source: count for source, count in source_counts},
        "avg_processing_time_seconds": round(avg_processing_time, 1),
        "recent_activity": {
            "last_24h": recent_jobs,
            "completed_24h": recent_completed,
        },
        "processing_stats": {
            "completed_jobs_analyzed": len([j for j in completed_jobs if 
                (j.started_at and j.completed_at and 1 <= (j.completed_at - j.started_at).total_seconds() <= 7200) or
                (j.created_at and j.updated_at and 1 <= (j.updated_at - j.created_at).total_seconds() <= 7200)
            ]),
            "total_completed_jobs": len(completed_jobs),
            "jobs_with_accurate_timing": len([j for j in completed_jobs if j.started_at and j.completed_at]),
        }
    }


# --- 3. GET /api/jobs/{job_id} - Get specific job details ---
@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)):
    """Get a specific job by ID."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return job_to_dict(job)


# --- 4. POST /api/jobs - Create/enqueue a new job ---
@router.post("/jobs")
def create_new_job(
    job_data: dict = Body(..., example={
        "url": "https://example.com/article",
        "kind": "ingest",
        "source": "manual",
        "aiid_context": None
    }),
    db: Session = Depends(get_db),
):
    """Create and enqueue a new job."""
    url = job_data.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    
    kind = job_data.get("kind", "ingest")
    source = job_data.get("source", "manual")
    aiid_context = job_data.get("aiid_context")
    
    # Check for existing pending/running job with same URL
    existing = (
        db.query(Job)
        .filter(Job.url == url)
        .filter(Job.status.in_(["pending", "running"]))
        .first()
    )
    
    if existing:
        return {
            "job": job_to_dict(existing),
            "note": "Job already exists with pending/running status"
        }
    
    # Create new job
    job = create_job(db, url=url, kind=kind, source=source, aiid_context=aiid_context)
    
    return {
        "job": job_to_dict(job),
        "note": "Job created successfully"
    }


# --- 5. DELETE /api/jobs/{job_id} - Delete a job ---
@router.delete("/jobs/{job_id}")
def delete_job(job_id: int, db: Session = Depends(get_db)):
    """Delete a specific job."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    # Don't allow deletion of running jobs
    if job.status == "running":
        raise HTTPException(status_code=400, detail="Cannot delete running job")
    
    db.delete(job)
    db.commit()
    
    return {"message": "Job deleted successfully"}


# --- 6. PATCH /api/jobs/{job_id}/status - Update job status ---
@router.patch("/jobs/{job_id}/status")
def update_job_status(
    job_id: int,
    status_data: dict = Body(..., example={"status": "done"}),
    db: Session = Depends(get_db),
):
    """Update a job's status."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    new_status = status_data.get("status")
    valid_statuses = ["pending", "running", "done", "error", "skipped"]
    
    if new_status not in valid_statuses:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        )
    
    job.status = new_status
    job.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(job)
    
    return job_to_dict(job)


# --- 7. POST /api/jobs/{job_id}/retry - Retry a failed job ---
@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: int, db: Session = Depends(get_db)):
    """Retry a failed or skipped job."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status not in ["error", "skipped"]:
        raise HTTPException(
            status_code=400, 
            detail="Can only retry jobs with 'error' or 'skipped' status"
        )
    
    # Reset job for retry
    job.status = "pending"
    job.last_error = ""
    job.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(job)
    
    return {
        "job": job_to_dict(job),
        "message": "Job queued for retry"
    }


# --- 8. POST /api/jobs/bulk-delete - Delete multiple jobs ---
@router.post("/jobs/bulk-delete")
def bulk_delete_jobs(
    job_ids: List[int] = Body(..., example={"job_ids": [1, 2, 3]}),
    db: Session = Depends(get_db),
):
    """Delete multiple jobs by their IDs."""
    if isinstance(job_ids, dict):
        job_ids = job_ids.get("job_ids", [])
    
    if not job_ids:
        raise HTTPException(status_code=400, detail="No job IDs provided")
    
    # Get jobs to delete
    jobs = db.query(Job).filter(Job.id.in_(job_ids)).all()
    
    if not jobs:
        raise HTTPException(status_code=404, detail="No jobs found with provided IDs")
    
    # Check for running jobs
    running_jobs = [job for job in jobs if job.status == "running"]
    if running_jobs:
        running_ids = [job.id for job in running_jobs]
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot delete running jobs: {running_ids}"
        )
    
    # Delete jobs
    deleted_count = 0
    for job in jobs:
        db.delete(job)
        deleted_count += 1
    
    db.commit()
    
    return {
        "message": f"Successfully deleted {deleted_count} jobs",
        "deleted_count": deleted_count,
        "requested_count": len(job_ids),
    }