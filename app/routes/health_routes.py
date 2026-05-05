# app/routes/health_routes.py
"""
Health check endpoints for AWS Fargate/ECS
"""

import time
import logging
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import get_db

router = APIRouter()
logger = logging.getLogger("airisk")

@router.get("/health")
def basic_health():
    """
    Basic health check for load balancer.
    Returns 200 OK if service is running.
    """
    return {
        "status": "healthy",
        "timestamp": int(time.time()),
        "service": "ai-risk-crawler"
    }

@router.get("/health/ready")
def readiness_check(db: Session = Depends(get_db)):
    """
    Readiness check - verifies database connectivity.
    Used by ECS/Fargate to determine if container is ready to receive traffic.
    """
    try:
        # Test database connection
        db.execute(text("SELECT 1"))
        
        return {
            "status": "ready",
            "timestamp": int(time.time()),
            "checks": {
                "database": "healthy"
            }
        }
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "timestamp": int(time.time()),
                "checks": {
                    "database": "unhealthy",
                    "error": str(e)
                }
            }
        )

@router.get("/health/live")
def liveness_check():
    """
    Liveness check - verifies the application is still running.
    Used by ECS/Fargate to determine if container should be restarted.
    """
    try:
        # Basic application health checks
        import psutil
        import os
        
        # Check memory usage (restart if > 90%)
        memory_percent = psutil.virtual_memory().percent
        if memory_percent > 90:
            raise Exception(f"High memory usage: {memory_percent}%")
        
        # Check if main process is responsive
        pid = os.getpid()
        process = psutil.Process(pid)
        
        return {
            "status": "alive",
            "timestamp": int(time.time()),
            "metrics": {
                "memory_percent": memory_percent,
                "cpu_percent": process.cpu_percent(),
                "pid": pid,
                "uptime_seconds": int(time.time() - process.create_time())
            }
        }
    except ImportError:
        # psutil not available, basic check
        return {
            "status": "alive",
            "timestamp": int(time.time()),
            "metrics": {
                "pid": os.getpid()
            }
        }
    except Exception as e:
        logger.error(f"Liveness check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "timestamp": int(time.time()),
                "error": str(e)
            }
        )

@router.get("/health/schema")
def schema_check(db: Session = Depends(get_db)):
    """Verify that the agentic-pipeline tables created via create_all are present.

    Used by the CI/CD post-deploy step to catch silent migration failures. The
    three tables are created at startup via SQLAlchemy Base.metadata.create_all
    (see app/startup.py); if any service boots before the advisory lock is
    released or create_all raises, this endpoint returns 503 so the deploy
    job fails fast rather than serving traffic against a half-migrated DB.
    """
    expected = ["feedback_samples", "prompt_versions", "risk_reviews"]
    try:
        rows = db.execute(text(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename = ANY(:t)"
        ), {"t": expected}).fetchall()
        present = sorted(r[0] for r in rows)
        missing = sorted(set(expected) - set(present))
        if missing:
            raise HTTPException(
                status_code=503,
                detail={
                    "status": "schema_mismatch",
                    "expected": expected,
                    "present": present,
                    "missing": missing,
                },
            )
        return {"status": "ok", "tables": present}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Schema check failed: {e}")
        raise HTTPException(status_code=503, detail={"status": "error", "error": str(e)})


@router.get("/health/detailed")
def detailed_health(db: Session = Depends(get_db)):
    """
    Detailed health check with comprehensive system status.
    For monitoring and debugging purposes.
    """
    try:
        # Database check
        db_start = time.time()
        result = db.execute(text("SELECT COUNT(*) FROM jobs")).scalar()
        db_time = time.time() - db_start
        
        # LLM check (optional)
        llm_status = "unknown"
        try:
            from app.llm.local_llm import _model, _tokenizer
            if _model is not None and _tokenizer is not None:
                llm_status = "loaded"
            else:
                llm_status = "not_loaded"
        except Exception:
            llm_status = "error"
        
        # Worker status
        from app.workers import state
        
        return {
            "status": "healthy",
            "timestamp": int(time.time()),
            "version": "1.0.0",
            "environment": "production",
            "checks": {
                "database": {
                    "status": "healthy",
                    "response_time_ms": int(db_time * 1000),
                    "job_count": result
                },
                "llm": {
                    "status": llm_status
                },
                "workers": {
                    "worker_enabled": state.worker_enabled,
                    "discovery_enabled": state.discovery_enabled
                }
            }
        }
    except Exception as e:
        logger.error(f"Detailed health check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "timestamp": int(time.time()),
                "error": str(e)
            }
        )