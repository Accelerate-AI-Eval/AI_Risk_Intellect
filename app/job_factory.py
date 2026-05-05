# app/job_factory.py

from __future__ import annotations

from typing import Optional, Dict, Any, Iterable
from urllib.parse import urlparse, urlunparse

from sqlalchemy.orm import Session

from app.models import Job

# Status values that mean "this job is already in flight"
ACTIVE_STATUSES: Iterable[str] = ("pending", "running")


def normalize_url(url: str) -> str:
    """
    Normalize a URL so that duplicates can be detected consistently.

    - Strips whitespace
    - Adds https:// if no scheme is present
    - Lowercases the domain
    - Strips URL fragments (the part after '#')
    """
    url = (url or "").strip()

    if not url:
        return url

    # Ensure scheme
    if "://" not in url:
        url = "https://" + url

    parsed = urlparse(url)

    # Lowercase domain
    netloc = parsed.netloc.lower()

    # Strip fragment (#section)
    clean = parsed._replace(netloc=netloc, fragment="")

    return urlunparse(clean)


def _base_job_query(db: Session, *, kind: str) -> "Session":
    """
    Return a base Job query filtered by kind.

    This is kept small and internal so that the logic for creating /
    deduping jobs stays centralized and consistent.
    """
    return db.query(Job).filter(Job.kind == kind)


def _apply_aiid_dedupe_filter(
    query,
    *,
    aiid_context: Optional[Dict[str, Any]],
) -> "Session":
    """
    Apply AIID-specific duplicate filtering to a Job query.

    Assumes that:
      - Job.aiid_context is a JSON column, and
      - we use 'aiid_incident_id' as the dedupe key.
    """
    if not aiid_context:
        return query

    incident_id = aiid_context.get("aiid_incident_id")
    if incident_id is None:
        return query

    # NOTE: This assumes the JSON structure and operator used here exist
    # on Job.aiid_context in your SQLAlchemy model / DB backend.
    return query.filter(
        Job.aiid_context["aiid_incident_id"].as_string() == str(incident_id)
    )


def _apply_url_dedupe_filter(query, *, url: str) -> "Session":
    """
    Apply URL-based duplicate filtering to a Job query.

    URL should already be normalized.
    """
    return query.filter(Job.url == url)


def _find_existing_job(
    db: Session,
    *,
    kind: str,
    url: Optional[str],
    aiid_context: Optional[Dict[str, Any]],
) -> Optional[Job]:
    """
    Look for an existing "active" job (pending or running) matching
    the given parameters.

    - For 'aiid' jobs we dedupe primarily on 'aiid_incident_id'.
    - For all other kinds we dedupe on normalized URL.
    """
    query = _base_job_query(db, kind=kind)

    if kind == "aiid":
        query = _apply_aiid_dedupe_filter(query, aiid_context=aiid_context)
    else:
        if not url:
            # Non-AIID jobs must always have a URL by this point.
            return None
        query = _apply_url_dedupe_filter(query, url=url)

    # Only consider jobs that are still active
    query = query.filter(Job.status.in_(list(ACTIVE_STATUSES)))

    return query.first()


def create_job(
    db: Session,
    *,
    url: str,
    kind: str = "ingest",
    source: str = "",
    batch: Optional[str] = None,
    aiid_context: Optional[Dict[str, Any]] = None,
    allow_duplicates: bool = False,
) -> Job:
    """
    Centralized, safe Job creation.

    Responsibilities:
    - URL normalization
    - Duplicate prevention (unless allow_duplicates=True)
    - AIID job validation
    - Consistent field assignment & persistence

    This function ONLY creates or returns a Job.
    It does NOT update status transitions (e.g., running -> done);
    that logic lives in the worker / processor code.
    """

    # ------------------------------
    # Normalize & validate URL
    # ------------------------------
    url = normalize_url(url)

    # Non-AIID jobs must have a URL
    if not url and kind != "aiid":
        raise ValueError("Cannot create Job: missing URL.")

    # ------------------------------
    # Validate AIID jobs
    # ------------------------------
    if kind == "aiid" and not aiid_context:
        raise ValueError("AIID job requires aiid_context")

    # ------------------------------
    # Check for duplicates
    # ------------------------------
    existing: Optional[Job] = None
    if not allow_duplicates:
        existing = _find_existing_job(
            db,
            kind=kind,
            url=url,
            aiid_context=aiid_context,
        )

    if existing is not None:
        # Return the existing active job instead of creating a new one
        return existing

    # ------------------------------
    # Create new job
    # ------------------------------
    job = Job(
        url=url,
        kind=kind,
        source=source or kind,
        status="pending",
        batch=batch,
        aiid_context=aiid_context,
    )

    db.add(job)
    db.commit()   # Persist new job
    db.refresh(job)  # Ensure we have up-to-date fields (e.g., id)

    return job
