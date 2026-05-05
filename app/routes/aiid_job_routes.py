from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, asc
from typing import Optional, List, Literal
from datetime import datetime

from app.db import get_db
from app.models import AIIDJob

router = APIRouter(tags=["AIID Jobs"])


def aiid_job_to_dict(job: AIIDJob) -> dict:
    """Convert AIIDJob model to dictionary."""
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


@router.get("/aiid-jobs")
def list_aiid_jobs(
    status: Optional[str] = Query(None, description="Filter by status"),
    source: Optional[str] = Query(None, description="Filter by source"),
    order: Literal["asc", "desc"] = Query("desc", description="Sort order by ID"),
    limit: int = Query(50, ge=1, le=200, description="Number of jobs to return"),
    offset: int = Query(0, ge=0, description="Number of jobs to skip"),
    db: Session = Depends(get_db),
):
    """List AIID jobs with optional filtering and pagination."""
    
    query = db.query(AIIDJob)
    
    if status and status != "all":
        query = query.filter(AIIDJob.status == status)
    if source and source != "all":
        query = query.filter(AIIDJob.source == source)
    
    total = query.count()
    
    if order == "asc":
        query = query.order_by(asc(AIIDJob.id))
    else:
        query = query.order_by(desc(AIIDJob.id))
    
    jobs = query.offset(offset).limit(limit).all()
    
    return {
        "jobs": [aiid_job_to_dict(job) for job in jobs],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < total,
    }


@router.get("/aiid-jobs/stats")
def get_aiid_job_stats(db: Session = Depends(get_db)):
    """Get AIID job statistics."""
    
    status_counts = (
        db.query(AIIDJob.status, func.count(AIIDJob.id))
        .group_by(AIIDJob.status)
        .all()
    )
    
    source_counts = (
        db.query(AIIDJob.source, func.count(AIIDJob.id))
        .group_by(AIIDJob.source)
        .all()
    )
    
    total_jobs = db.query(AIIDJob).count()
    
    completed_jobs = (
        db.query(AIIDJob)
        .filter(AIIDJob.status == "done")
        .all()
    )
    
    avg_processing_time = 0.0
    if completed_jobs:
        total_processing_time = 0
        valid_jobs = 0
        
        for job in completed_jobs:
            processing_time = None
            
            if job.started_at and job.completed_at:
                processing_time = (job.completed_at - job.started_at).total_seconds()
            elif job.created_at and job.updated_at:
                processing_time = (job.updated_at - job.created_at).total_seconds()
            
            if processing_time and 1 <= processing_time <= 7200:
                total_processing_time += processing_time
                valid_jobs += 1
        
        if valid_jobs > 0:
            avg_processing_time = total_processing_time / valid_jobs
    
    from datetime import timedelta
    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
    
    recent_jobs = (
        db.query(AIIDJob)
        .filter(AIIDJob.created_at >= twenty_four_hours_ago)
        .count()
    )
    
    recent_completed = (
        db.query(AIIDJob)
        .filter(AIIDJob.status == "done")
        .filter(AIIDJob.updated_at >= twenty_four_hours_ago)
        .count()
    )
    
    return {
        "total": total_jobs,
        "by_status": {status: count for status, count in status_counts},
        "by_source": {source: count for source, count in source_counts},
        "avg_processing_time_seconds": round(avg_processing_time, 1),
        "recent_activity": {
            "last_24h": recent_jobs,
            "completed_24h": recent_completed,
        },
    }


@router.get("/aiid-jobs/{job_id}")
def get_aiid_job(job_id: int, db: Session = Depends(get_db)):
    """Get a specific AIID job by ID."""
    job = db.query(AIIDJob).filter(AIIDJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="AIID job not found")
    
    return aiid_job_to_dict(job)


@router.post("/aiid-jobs")
def create_aiid_job(
    job_data: dict = Body(..., example={
        "url": "https://incidentdatabase.ai/cite/123",
        "source": "manual",
        "aiid_context": {"incident_id": 123}
    }),
    db: Session = Depends(get_db),
):
    """Create and enqueue a new AIID job."""
    url = job_data.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    
    source = job_data.get("source", "manual")
    aiid_context = job_data.get("aiid_context")
    
    existing = (
        db.query(AIIDJob)
        .filter(AIIDJob.url == url)
        .filter(AIIDJob.status.in_(["pending", "running"]))
        .first()
    )
    
    if existing:
        return {
            "job": aiid_job_to_dict(existing),
            "note": "AIID job already exists with pending/running status"
        }
    
    job = AIIDJob(
        url=url,
        kind="aiid",
        source=source,
        aiid_context=aiid_context,
        status="pending"
    )
    
    db.add(job)
    db.commit()
    db.refresh(job)
    
    return {
        "job": aiid_job_to_dict(job),
        "note": "AIID job created successfully"
    }


@router.delete("/aiid-jobs/{job_id}")
def delete_aiid_job(job_id: int, db: Session = Depends(get_db)):
    """Delete a specific AIID job."""
    job = db.query(AIIDJob).filter(AIIDJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="AIID job not found")
    
    if job.status == "running":
        raise HTTPException(status_code=400, detail="Cannot delete running job")
    
    db.delete(job)
    db.commit()
    
    return {"message": "AIID job deleted successfully"}


@router.patch("/aiid-jobs/{job_id}/status")
def update_aiid_job_status(
    job_id: int,
    status_data: dict = Body(..., example={"status": "done"}),
    db: Session = Depends(get_db),
):
    """Update an AIID job's status."""
    job = db.query(AIIDJob).filter(AIIDJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="AIID job not found")
    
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
    
    return aiid_job_to_dict(job)


@router.post("/aiid-jobs/{job_id}/retry")
def retry_aiid_job(job_id: int, db: Session = Depends(get_db)):
    """Retry a failed or skipped AIID job."""
    job = db.query(AIIDJob).filter(AIIDJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="AIID job not found")
    
    if job.status not in ["error", "skipped"]:
        raise HTTPException(
            status_code=400, 
            detail="Can only retry jobs with 'error' or 'skipped' status"
        )
    
    job.status = "pending"
    job.last_error = ""
    job.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(job)
    
    return {
        "job": aiid_job_to_dict(job),
        "message": "AIID job queued for retry"
    }


@router.post("/aiid-jobs/bulk-delete")
def bulk_delete_aiid_jobs(
    job_ids: List[int] = Body(..., example={"job_ids": [1, 2, 3]}),
    db: Session = Depends(get_db),
):
    """Delete multiple AIID jobs by their IDs."""
    if isinstance(job_ids, dict):
        job_ids = job_ids.get("job_ids", [])
    
    if not job_ids:
        raise HTTPException(status_code=400, detail="No job IDs provided")
    
    jobs = db.query(AIIDJob).filter(AIIDJob.id.in_(job_ids)).all()
    
    if not jobs:
        raise HTTPException(status_code=404, detail="No AIID jobs found with provided IDs")
    
    running_jobs = [job for job in jobs if job.status == "running"]
    if running_jobs:
        running_ids = [job.id for job in running_jobs]
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot delete running jobs: {running_ids}"
        )
    
    deleted_count = 0
    for job in jobs:
        db.delete(job)
        deleted_count += 1
    
    db.commit()
    
    return {
        "message": f"Successfully deleted {deleted_count} AIID jobs",
        "deleted_count": deleted_count,
        "requested_count": len(job_ids),
    }
