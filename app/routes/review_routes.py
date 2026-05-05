"""
review_routes.py
----------------
Human-in-the-loop review queue API.

Endpoints:
  GET  /api/review/pending            — list risks awaiting human review
  GET  /api/review/pending/count      — how many items are in the queue
  POST /api/review/{risk_id}/verdict  — submit a verdict (approve/reject/correct)
  GET  /api/review/samples            — list FeedbackSamples (curator view)
  POST /api/review/samples/{id}/promote — promote a sample to in_use
  GET  /api/review/prompt-versions    — list prompt version history
  POST /api/review/prompt-versions    — save a new prompt version
"""

import json
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Risk, RiskReview, FeedbackSample, PromptVersion
from app.utils.feedback_utils import anonymize_for_feedback, assign_quality_tier

logger = logging.getLogger("airisk")

router = APIRouter(prefix="/api/review", tags=["review"])


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------

class VerdictPayload(BaseModel):
    verdict: str                               # approved | rejected | corrected
    confidence: Optional[str] = None           # high | medium | low
    reviewer_role: Optional[str] = "qa"        # domain_expert | qa | admin

    # Correction fields — only needed when verdict == "corrected"
    corrected_risk_title:      Optional[str]  = None
    corrected_primary_risk:    Optional[str]  = None
    corrected_secondary_risks: Optional[list] = None
    corrected_domains:         Optional[list] = None
    corrected_description:     Optional[str]  = None
    correction_type:           Optional[str]  = None  # misclassification | hallucination | incomplete | other
    notes:                     Optional[str]  = None


class PromptVersionPayload(BaseModel):
    version_tag: str
    content: str
    rationale: Optional[str] = None
    based_on_sample_ids: Optional[list] = None


class SamplePromotePayload(BaseModel):
    quality_tier: Optional[str] = None  # override auto-assigned tier if provided


# ---------------------------------------------------------------------------
# Review queue
# ---------------------------------------------------------------------------

@router.get("/pending/count")
def pending_count(db: Session = Depends(get_db)):
    """Returns the number of risks currently awaiting human review."""
    count = db.query(Risk).filter(Risk.review_status == "pending_review").count()
    return {"pending_count": count}


@router.get("/pending")
def list_pending_reviews(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """
    List risks awaiting human review, ordered by lowest LLM confidence first
    so the most uncertain extractions are seen first.
    """
    risks = (
        db.query(Risk)
        .filter(Risk.review_status == "pending_review")
        .order_by(Risk.total_accuracy_score.asc().nullsfirst())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return [
        {
            "risk_id":             r.risk_id,
            "risk_title":          r.risk_title,
            "primary_risk":        r.primary_risk,
            "domains":             r.domains,
            "description":         r.description,
            "total_accuracy_score": r.total_accuracy_score,
            "model_confidence_level": r.model_confidence_level,
            "model_name":          r.model_name,
            "analysis_json":       r.analysis_json,
            "justification":       r.justification,
            "created_at":          r.created_at.isoformat() if r.created_at else None,
        }
        for r in risks
    ]


# ---------------------------------------------------------------------------
# Submit verdict
# ---------------------------------------------------------------------------

@router.post("/{risk_id}/verdict")
def submit_verdict(
    risk_id: int,
    payload: VerdictPayload,
    db: Session = Depends(get_db),
):
    """
    Submit a human verdict for a Risk.

    Steps:
      1. Validate inputs.
      2. Persist the RiskReview (linked to risk, for auditing).
      3. Update risk.review_status.
      4. Apply field corrections to the Risk record if verdict == "corrected".
      5. Create an anonymized FeedbackSample (NO back-link to source).
    """
    valid_verdicts = {"approved", "rejected", "corrected"}
    if payload.verdict not in valid_verdicts:
        raise HTTPException(status_code=400, detail=f"verdict must be one of {valid_verdicts}")

    risk = db.query(Risk).filter(Risk.risk_id == risk_id).first()
    if not risk:
        raise HTTPException(status_code=404, detail="Risk not found")

    if risk.review_status not in ("pending_review", "auto_approved"):
        raise HTTPException(
            status_code=409,
            detail=f"Risk already has verdict: {risk.review_status}",
        )

    # 1. Persist the RiskReview
    review = RiskReview(
        risk_id=risk_id,
        verdict=payload.verdict,
        confidence=payload.confidence,
        reviewer_role=payload.reviewer_role,
        corrected_risk_title=payload.corrected_risk_title,
        corrected_primary_risk=payload.corrected_primary_risk,
        corrected_secondary_risks=payload.corrected_secondary_risks,
        corrected_domains=payload.corrected_domains,
        corrected_description=payload.corrected_description,
        correction_type=payload.correction_type,
        correction_notes=payload.notes,
        model_name=risk.model_name,
        model_score=risk.total_accuracy_score,
    )
    db.add(review)

    # 2. Update risk status
    risk.review_status = payload.verdict  # approved | rejected | corrected

    # 3. Flush early so review.id is assigned — risk fields are still original LLM values here
    db.flush()

    # 4. Create anonymized FeedbackSample BEFORE applying corrections to risk.
    #    anonymize_for_feedback reads the original LLM values from risk and merges
    #    reviewer corrections from review — so order here is critical.
    if payload.verdict in ("approved", "corrected"):
        raw = anonymize_for_feedback(risk, review)
        sample = FeedbackSample(**raw, sample_status="raw")
        sample.quality_tier = assign_quality_tier(sample)
        db.add(sample)
        logger.info(
            "[review] risk %d → verdict=%s, sample tier=%s",
            risk_id, payload.verdict, sample.quality_tier,
        )

    # 5. Apply corrections to the live Risk record (after sample is captured)
    if payload.verdict == "corrected":
        if payload.corrected_risk_title:
            risk.risk_title = payload.corrected_risk_title
        if payload.corrected_primary_risk:
            risk.primary_risk = payload.corrected_primary_risk
        if payload.corrected_secondary_risks is not None:
            # secondary_risks is a Text column — serialize list to JSON string
            risk.secondary_risks = json.dumps(payload.corrected_secondary_risks)
        if payload.corrected_domains is not None:
            # domains is a String column — join list to comma-separated string
            risk.domains = ", ".join(payload.corrected_domains) if isinstance(payload.corrected_domains, list) else payload.corrected_domains
        if payload.corrected_description:
            risk.description = payload.corrected_description

    db.commit()

    return {
        "status": "ok",
        "risk_id": risk_id,
        "verdict": payload.verdict,
    }


# ---------------------------------------------------------------------------
# Feedback samples (curator view)
# ---------------------------------------------------------------------------

@router.get("/samples")
def list_samples(
    status: Optional[str] = None,
    tier: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """
    List FeedbackSamples. Curators use this to promote raw samples to in_use
    or retire low-quality ones.
    """
    q = db.query(FeedbackSample)
    if status:
        q = q.filter(FeedbackSample.sample_status == status)
    if tier:
        q = q.filter(FeedbackSample.quality_tier == tier)

    samples = q.order_by(FeedbackSample.created_at.desc()).offset(offset).limit(limit).all()

    return [
        {
            "id":                   s.id,
            "source_domain":        s.source_domain,
            "llm_model_name":       s.llm_model_name,
            "llm_score":            s.llm_score,
            "verdict":              s.verdict,
            "correction_type":      s.correction_type,
            "quality_tier":         s.quality_tier,
            "sample_status":        s.sample_status,
            "created_at":           s.created_at.isoformat() if s.created_at else None,
        }
        for s in samples
    ]


@router.post("/samples/{sample_id}/promote")
def promote_sample(
    sample_id: int,
    payload: SamplePromotePayload,
    db: Session = Depends(get_db),
):
    """
    Promote a FeedbackSample from 'raw' to 'in_use', making it eligible
    for injection into future LLM prompts as a few-shot example.
    Optionally override the auto-assigned quality tier.
    """
    sample = db.query(FeedbackSample).filter(FeedbackSample.id == sample_id).first()
    if not sample:
        raise HTTPException(status_code=404, detail="Sample not found")

    if payload.quality_tier:
        sample.quality_tier = payload.quality_tier

    sample.sample_status = "in_use"
    db.commit()

    return {"status": "ok", "sample_id": sample_id, "quality_tier": sample.quality_tier}


@router.post("/samples/{sample_id}/retire")
def retire_sample(sample_id: int, db: Session = Depends(get_db)):
    """Mark a sample as retired — it will be excluded from the prompt pool but kept for audit."""
    sample = db.query(FeedbackSample).filter(FeedbackSample.id == sample_id).first()
    if not sample:
        raise HTTPException(status_code=404, detail="Sample not found")

    sample.sample_status = "retired"
    db.commit()
    return {"status": "ok", "sample_id": sample_id}


# ---------------------------------------------------------------------------
# Prompt version management
# ---------------------------------------------------------------------------

@router.get("/prompt-versions")
def list_prompt_versions(db: Session = Depends(get_db)):
    """List all prompt versions with active flag."""
    versions = db.query(PromptVersion).order_by(PromptVersion.created_at.desc()).all()
    return [
        {
            "id":          v.id,
            "version_tag": v.version_tag,
            "rationale":   v.rationale,
            "is_active":   v.is_active,
            "created_at":  v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ]


@router.post("/prompt-versions")
def create_prompt_version(
    payload: PromptVersionPayload,
    db: Session = Depends(get_db),
):
    """
    Save a new prompt version and activate it.
    Automatically deactivates the previously active version.
    """
    existing = db.query(PromptVersion).filter(PromptVersion.version_tag == payload.version_tag).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Version tag '{payload.version_tag}' already exists")

    # Deactivate current active version
    db.query(PromptVersion).filter(PromptVersion.is_active == True).update({"is_active": False})

    version = PromptVersion(
        version_tag=payload.version_tag,
        content=payload.content,
        rationale=payload.rationale,
        based_on_sample_ids=payload.based_on_sample_ids,
        is_active=True,
    )
    db.add(version)
    db.commit()

    # Invalidate the prompt loader's TTL cache so the worker picks up the
    # new active prompt on its next extraction (instead of waiting up to
    # PROMPT_CACHE_TTL_SEC). Best-effort — we don't fail the API call if
    # the loader isn't importable.
    try:
        from app.utils.prompt_loader import invalidate_cache
        invalidate_cache()
    except Exception as _e:
        logger.warning("[review] failed to invalidate prompt cache: %s", _e)

    return {"status": "ok", "id": version.id, "version_tag": version.version_tag}


@router.post("/prompt-versions/{version_id}/activate")
def activate_prompt_version(version_id: int, db: Session = Depends(get_db)):
    """
    Roll back to (or forward to) a specific prompt version.
    Deactivates all others.
    """
    version = db.query(PromptVersion).filter(PromptVersion.id == version_id).first()
    if not version:
        raise HTTPException(status_code=404, detail="Prompt version not found")

    db.query(PromptVersion).filter(PromptVersion.is_active == True).update({"is_active": False})
    version.is_active = True
    db.commit()

    return {"status": "ok", "active_version": version.version_tag}
