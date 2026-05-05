# app/workers/job_worker.py

import asyncio
import json
import logging
import time
from datetime import datetime
from dateutil import parser as date_parser
from hashlib import sha256
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.db import SessionLocal
from app.models import Job, AIIDJob, Article, Extraction, Risk, Control, Tag
from app.schemas_helper import map_to_catalogs
from app.workers import state
from app.utils.fetch_utils import fetch_html
from app.utils.extract_utils import extract_with_auto_chunking, get_current_model_name
from app.utils.feedback_utils import needs_human_review
from app.schemas_helper import load_risk_schema
from app.risk_quality import (
    verify_and_trim_evidence,
    strip_boilerplate,
    enhance_risk_fields,
)
from app.quality.hallucination_guard import get_guard
from app.agents import triage_agent, critic_agent, router_agent
from app.validators import aiid_validator
from app.validators.aggregator import validate_all
# Category mapping removed - LLM handles classification directly

logger = logging.getLogger("airisk")

# Load the risk schema once at module level
RISK_SCHEMA = load_risk_schema()


# ------------------------------------------------------------
# HELPER FUNCTIONS
# ------------------------------------------------------------

def _safe_parse_datetime(date_str):
    """Safely parse datetime string in various formats."""
    if not date_str:
        return None
    
    try:
        # Try ISO format first (fastest)
        return datetime.fromisoformat(date_str)
    except (ValueError, AttributeError):
        try:
            # Try parsing other formats (like RFC 2822)
            return date_parser.parse(date_str)
        except Exception:
            # If all fails, return current time
            logger.warning(f"Could not parse datetime: {date_str}, using current time")
            return datetime.utcnow()


# ------------------------------------------------------------
# LOGGING HELPERS
# ------------------------------------------------------------

def log_job(job, msg):
    logger.info(f"[worker] Job {job.id} | {msg}")

def log_step(job, step):
    logger.info(f"[worker] Job {job.id} → {step}")


# ------------------------------------------------------------
# PROCESS URL → DB
# ------------------------------------------------------------

def process_url_to_db(db: Session, url: str, job=None) -> dict:
    start_time = time.time()
    if job: log_step(job, "fetching URL")

    html, text = fetch_html(url)
    if not html:
        if job: log_step(job, "skipped: fetch failed or soft-404")
        return {"skipped": True, "reason": "fetch failed or soft-404"}

    title = url

    # Triage: skip non-AI-risk content BEFORE expensive extraction.
    # Feature-flagged via TRIAGE_ENABLED env var.
    if triage_agent.is_enabled():
        decision = triage_agent.triage(title, text, url)
        if decision.verdict == "skip":
            if job: log_step(job, f"triage skipped: {decision.reason} (conf={decision.confidence:.2f})")
            return {
                "skipped": True,
                "reason": f"triage: {decision.reason}",
                "triage_cost_usd": decision.cost_usd,
            }

    if job: log_step(job, "checking dedupe")

    h = sha256(text.encode("utf-8")).hexdigest()
    model_name = get_current_model_name()
    
    existing = db.query(Article).filter_by(sha256=h).first()
    if existing:
        if job: log_step(job, f"dedupe hit → article {existing.id}")
        
        # Check if this model already extracted this article
        existing_risk = (
            db.query(Risk)
            .join(Extraction)
            .filter(Extraction.article_id == existing.id)
            .filter(Risk.model_name == model_name)
            .first()
        )
        
        if existing_risk:
            if job: log_step(job, f"model {model_name} already extracted → risk {existing_risk.risk_id}")
            return {"message": "Article already extracted by this model", "article_id": existing.id, "risk_id": existing_risk.risk_id, "source": "dedupe"}
        
        # Article exists but this model hasn't extracted it yet - continue processing
        if job: log_step(job, f"article exists but {model_name} hasn't extracted yet")
        article = existing
    else:
        if job: log_step(job, "creating Article row")
        article = Article(url=url, title=title, raw_text=text, sha256=h)
        db.add(article)
        db.commit()
        db.refresh(article)

    # Phase 5 router agent: pick a content-class-specific specialist prompt.
    # Returns None → use default active prompt (no override).
    specialist_prompt = None
    if router_agent.is_enabled():
        decision = router_agent.route(title, text, url)
        if decision.specialist != "default":
            specialist_prompt = router_agent.get_specialist_prompt(decision.specialist)
            if job: log_step(job, f"router → {decision.specialist} ({decision.reason}, conf={decision.confidence:.2f})")

    if job: log_step(job, "extract_with_auto_chunking")
    obj, source = extract_with_auto_chunking(
        text, RISK_SCHEMA, title=title, source_url=url,
        system_prompt_override=specialist_prompt,
    )

    # Remove cost metadata if present (not needed)
    obj.pop('_bedrock_cost', None)

    # Phase 3 tool-use: if the model called mark_field_unknown for any
    # field, capture the list so we can route the resulting risk to
    # human review (honest "I don't know" beats hallucinated "unspecified").
    tool_use_unknown_fields = obj.get("_tool_use_unknown_fields", []) or []

    # Reject stub/fallback extractions — skip instead of saving garbage
    if source == "stub":
        if job: log_step(job, "skipped: extraction returned stub fallback")
        return {"skipped": True, "reason": "LLM extraction failed, stub fallback rejected"}

    risk = obj.get("risk", {}) or {}
    # In new schema, we don't use evidence_span anymore
    # Evidence will be determined by verify_and_trim_evidence function

    if job: log_step(job, "verify_and_trim_evidence")
    ev, ev_meta = verify_and_trim_evidence(text, risk)
    obj.setdefault("_meta", {})["evidence"] = ev_meta

    snippet = strip_boilerplate(text[ev["start"]:ev["end"]])

    if job: log_step(job, "enhancing risk fields")
    risk = enhance_risk_fields(snippet, risk)

    # Anti-hallucination guard: detect template/boilerplate fields that
    # repeat verbatim across many extractions (signal of LLM hallucination).
    risk, flagged_fields = get_guard().check_and_clean(risk)
    if flagged_fields and job:
        log_step(job, f"hallucination_guard: blanked duplicated fields {flagged_fields}")

    obj["risk"] = risk
    obj["_hallucination_flags"] = flagged_fields

    # Phase 4 critic agent: gated re-pass when extraction looks weak.
    # Only fires when CRITIC_ENABLED=true AND the extraction has
    # hallucination flags / unknown fields / low score / blank narratives.
    critic_summary = ""
    critique_changed_fields: list[str] = []
    if critic_agent.is_enabled():
        # Pull score/confidence for the trigger heuristic.
        _justification = obj.get("justification") or {}
        _self_assessment = _justification.get("self_assessment") or {}
        _score = _self_assessment.get("total_score")
        _confidence = _self_assessment.get("confidence_level")
        if critic_agent.should_critique(
            risk, _score, _confidence, flagged_fields, tool_use_unknown_fields,
        ):
            critique = critic_agent.critique(obj, text)
            if critique.error is None:
                if critique.drop:
                    if job: log_step(job, f"critic recommended DROP: {critique.summary}")
                    return {
                        "skipped": True,
                        "reason": f"critic_drop: {critique.summary}",
                        "critic_cost_usd": critique.cost_usd,
                    }
                risk, critique_changed_fields = critique.applied_to(risk)
                obj["risk"] = risk
                critic_summary = critique.summary
                if job: log_step(job, f"critic applied {len(critique_changed_fields)} fixes (cost ${critique.cost_usd:.4f}): {critique_changed_fields}")
            elif job:
                log_step(job, f"critic skipped (error: {critique.error})")
    obj["_critic_summary"] = critic_summary
    obj["_critic_fixed_fields"] = critique_changed_fields

    if job: log_step(job, "creating Risk row")
    
    # Extract analysis and justification from LLM output
    analysis = obj.get("analysis", {}) or {}
    justification = obj.get("justification", {}) or {}
    self_assessment = justification.get("self_assessment", {}) or {}
    
    # Get current model name for tracking
    model_name = get_current_model_name()
    
    # Create Risk record
    risk_record = Risk(
        risk_title=risk.get("risk_title"),
        domains=risk.get("domains"),
        description=risk.get("description"),
        attack_vector=risk.get("attack_vector"),
        observable_indicators=risk.get("observable_indicators"),
        data_to_identify_risk=risk.get("data_to_identify_risk"),
        evidence_sources=risk.get("evidence_sources"),
        intent=risk.get("intent"),
        timing=risk.get("timing"),
        risk_type_detected=risk.get("risk_type_detected"),
        primary_risk=risk.get("primary_risk"),
        secondary_risks=risk.get("secondary_risks"),
        sector=risk.get("sector"),
        industry=risk.get("industry"),
        analysis_json=analysis if analysis else None,
        justification=justification if justification else None,
        total_accuracy_score=self_assessment.get("total_score"),
        context_clarity_score=self_assessment.get("context_clarity_score"),
        keyword_score=self_assessment.get("keyword_score"),
        tagging_accuracy_score=self_assessment.get("tagging_accuracy_score"),
        evidence_strength_score=self_assessment.get("evidence_strength_score"),
        model_confidence_level=self_assessment.get("confidence_level"),
        model_name=model_name,
    )
    # Route to human review queue when ANY of:
    #   - hallucination guard flagged duplicated narrative fields
    #   - tool-use loop captured mark_field_unknown calls (honest refusal)
    #   - confidence/score below threshold
    if flagged_fields:
        risk_record.review_status = "pending_review"
        if job: log_step(job, f"routed to human review (hallucination flags: {flagged_fields})")
    elif tool_use_unknown_fields:
        risk_record.review_status = "pending_review"
        if job: log_step(job, f"routed to human review (tool-use unknown fields: {tool_use_unknown_fields})")
    elif needs_human_review(risk_record):
        risk_record.review_status = "pending_review"
        if job: log_step(job, f"routed to human review (score={risk_record.total_accuracy_score}, confidence={risk_record.model_confidence_level})")
    else:
        risk_record.review_status = "auto_approved"

    db.add(risk_record)
    db.commit()
    db.refresh(risk_record)

    if job: log_step(job, "creating Extraction row")

    # Create Extraction record (join table)
    ext = Extraction(
        article_id=article.id,
        risk_id=risk_record.risk_id,
    )
    db.add(ext)
    db.commit()
    db.refresh(ext)

    # Log justification scores if present
    if job and self_assessment:
        total = self_assessment.get("total_score", "N/A")
        confidence = self_assessment.get("confidence_level", "N/A")
        log_step(job, f"justification scores: {total}/100 ({confidence} confidence)")

    if job: log_step(job, "mapping tags")
    # Map tags based on risk content using new schema
    catalog_tags = map_to_catalogs(risk)

    # Phase V — run all 5 enabled validators (AIID, MIT, MITRE ATLAS, NIST,
    # OECD) and aggregate their tag suggestions. Each validator is
    # individually feature-flagged. Disabled validators are silently skipped.
    try:
        validation_results = validate_all(risk)
        catalog_tags.extend(validation_results.get("tags", []))
        # If AIID flagged the risk as potentially novel (no known incident),
        # that's high editorial value — route to human review.
        aiid_block = validation_results.get("aiid", {})
        if isinstance(aiid_block, dict) and aiid_block.get("novelty_flag"):
            if risk_record.review_status != "pending_review":
                risk_record.review_status = "pending_review"
                if job: log_step(job, "AIID: novel risk - routed to human review")
        # If 3+ validators agreed, mark high-confidence (informational tag).
        summary = validation_results.get("_summary", {})
        if summary.get("high_confidence"):
            catalog_tags.append({"namespace": "validation", "name": "high_confidence"})
        if job:
            log_step(job, f"validation: {summary.get('validators_run', 0)} ran, "
                          f"{summary.get('agreement_count', 0)} matched")
    except Exception as e:
        logger.warning("validation aggregator failed: %s", e)

    for tag in catalog_tags:
        t = db.query(Tag).filter_by(name=tag["name"], namespace=tag["namespace"]).first()
        if not t:
            t = Tag(name=tag["name"], namespace=tag["namespace"])
            db.add(t)
            db.commit()
            db.refresh(t)
        risk_record.tags.append(t)
    db.commit()

    if job:
        dur = round(time.time() - start_time, 2)
        log_step(job, f"completed ingestion in {dur}s")

    return {"article_id": article.id, "extraction_id": ext.id, "source": source, "title": article.title}


# ============================================================
# PROCESS AIID JOB
# ============================================================

def process_aiid_job(db: Session, job):
    """
    Process AIID job using LLM extraction (same as normal jobs):
      - uses job.aiid_context to get the report text
      - sends text to LLM for full extraction
      - creates Article + Extraction with LLM results
    """

    ctx = job.aiid_context or {}
    if not isinstance(ctx, dict):
        raise Exception("aiid_context missing or corrupt")

    # --------------------------------------------------------
    # Extract base fields from context
    # --------------------------------------------------------
    url = ctx.get("Article_URL") or ""
    title = ctx.get("Article_Title") or url
    incident_desc = ctx.get("aiid_incident_description") or ctx.get("Description") or ""
    report_text = ctx.get("aiid_report_text") or ""
    snippet = ctx.get("Evidence_Snippet") or ""

    # Use the full report text for LLM extraction
    raw_text = report_text or snippet or incident_desc or ""
    
    if not raw_text:
        raise Exception("No text content available for AIID job")

    # --------------------------------------------------------
    # Create Article
    # --------------------------------------------------------
    h = sha256(raw_text.encode("utf-8")).hexdigest()
    
    # Check for duplicates - but still process if this model hasn't extracted yet
    existing = db.query(Article).filter_by(sha256=h).first()
    model_name = get_current_model_name()
    
    if existing:
        logger.info(f"[worker] AIID job {job.id} → dedupe hit → article {existing.id}")
        
        # Check if this model already extracted this article
        existing_risk = (
            db.query(Risk)
            .join(Extraction)
            .filter(Extraction.article_id == existing.id)
            .filter(Risk.model_name == model_name)
            .first()
        )
        
        if existing_risk:
            logger.info(f"[worker] AIID job {job.id} → model {model_name} already extracted → risk {existing_risk.risk_id}")
            return {"message": "Article already extracted by this model", "article_id": existing.id, "risk_id": existing_risk.risk_id, "source": "dedupe"}
        
        # Article exists but this model hasn't extracted it yet - continue processing
        logger.info(f"[worker] AIID job {job.id} → article exists but {model_name} hasn't extracted yet")
        article = existing
    else:
        article = Article(
            url=url,
            title=title,
            raw_text=raw_text,
            sha256=h,
        )
        db.add(article)
        db.commit()
        db.refresh(article)

    # --------------------------------------------------------
    # Extract with LLM (same as normal jobs)
    # --------------------------------------------------------
    logger.info(f"[worker] AIID job {job.id} → extract_with_auto_chunking")
    obj, source = extract_with_auto_chunking(raw_text, RISK_SCHEMA, title=title, source_url=url)

    if source == "stub":
        raise Exception("LLM extraction failed, stub fallback rejected")

    risk = obj.get("risk", {}) or {}

    # Verify and trim evidence
    logger.info(f"[worker] AIID job {job.id} → verify_and_trim_evidence")
    ev, ev_meta = verify_and_trim_evidence(raw_text, risk)
    obj.setdefault("_meta", {})["evidence"] = ev_meta

    snippet_text = strip_boilerplate(raw_text[ev["start"]:ev["end"]])

    # Enhance risk fields
    logger.info(f"[worker] AIID job {job.id} → enhancing risk fields")
    risk = enhance_risk_fields(snippet_text, risk)
    obj["risk"] = risk

    # --------------------------------------------------------
    # Create Risk with LLM results
    # --------------------------------------------------------
    logger.info(f"[worker] AIID job {job.id} → creating Risk row")
    
    # Extract analysis and justification from LLM output
    analysis = obj.get("analysis", {}) or {}
    justification = obj.get("justification", {}) or {}
    self_assessment = justification.get("self_assessment", {}) or {}
    
    # Get current model name for tracking
    model_name = get_current_model_name()
    
    risk_record = Risk(
        risk_title=risk.get("risk_title"),
        domains=risk.get("domains"),
        description=risk.get("description"),
        attack_vector=risk.get("attack_vector"),
        observable_indicators=risk.get("observable_indicators"),
        data_to_identify_risk=risk.get("data_to_identify_risk"),
        evidence_sources=risk.get("evidence_sources"),
        intent=risk.get("intent"),
        timing=risk.get("timing"),
        risk_type_detected=risk.get("risk_type_detected"),
        primary_risk=risk.get("primary_risk"),
        secondary_risks=risk.get("secondary_risks"),
        sector=risk.get("sector"),
        industry=risk.get("industry"),
        analysis_json=analysis if analysis else None,
        justification=justification if justification else None,
        total_accuracy_score=self_assessment.get("total_score"),
        context_clarity_score=self_assessment.get("context_clarity_score"),
        keyword_score=self_assessment.get("keyword_score"),
        tagging_accuracy_score=self_assessment.get("tagging_accuracy_score"),
        evidence_strength_score=self_assessment.get("evidence_strength_score"),
        model_confidence_level=self_assessment.get("confidence_level"),
        model_name=model_name,
    )

    # Route to human review queue if confidence is below threshold
    if needs_human_review(risk_record):
        risk_record.review_status = "pending_review"
        logger.info(f"[worker] AIID job {job.id} → routed to human review (score={risk_record.total_accuracy_score}, confidence={risk_record.model_confidence_level})")
    else:
        risk_record.review_status = "auto_approved"

    db.add(risk_record)
    db.commit()
    db.refresh(risk_record)

    logger.info(f"[worker] AIID job {job.id} → creating Extraction row")
    
    # Create Extraction record (join table)
    extraction = Extraction(
        article_id=article.id,
        risk_id=risk_record.risk_id,
    )
    db.add(extraction)
    db.commit()
    db.refresh(extraction)
    
    # Log justification scores if present
    if self_assessment:
        total = self_assessment.get("total_score", "N/A")
        confidence = self_assessment.get("confidence_level", "N/A")
        logger.info(f"[worker] AIID job {job.id} → justification scores: {total}/100 ({confidence} confidence)")

    # --------------------------------------------------------
    # Map tags from LLM results
    # --------------------------------------------------------
    logger.info(f"[worker] AIID job {job.id} → mapping tags")
    for tag in map_to_catalogs(risk):
        t = db.query(Tag).filter_by(name=tag["name"], namespace=tag["namespace"]).first()
        if not t:
            t = Tag(name=tag["name"], namespace=tag["namespace"])
            db.add(t)
            db.commit()
            db.refresh(t)
        risk_record.tags.append(t)
    
    # Add AIID source tags
    aiid_source_tag = db.query(Tag).filter_by(namespace="source", name="aiid").first()
    if not aiid_source_tag:
        aiid_source_tag = Tag(namespace="source", name="aiid")
        db.add(aiid_source_tag)
        db.commit()
        db.refresh(aiid_source_tag)
    risk_record.tags.append(aiid_source_tag)
    
    # Add incident ID tag
    if ctx.get("aiid_incident_id"):
        incident_tag = db.query(Tag).filter_by(
            namespace="aiid_incident", 
            name=str(ctx.get("aiid_incident_id"))
        ).first()
        if not incident_tag:
            incident_tag = Tag(namespace="aiid_incident", name=str(ctx.get("aiid_incident_id")))
            db.add(incident_tag)
            db.commit()
            db.refresh(incident_tag)
        risk_record.tags.append(incident_tag)
    
    db.commit()

    logger.info(f"[worker] AIID job {job.id} → completed extraction")
    return {
        "article_id": article.id,
        "extraction_id": extraction.id,
        "source": "aiid"
    }

# ------------------------------------------------------------
# MAIN WORKER LOOP
# ------------------------------------------------------------

async def job_worker():
    logger.info("[worker] STARTED")
    POLL_SECONDS = 3

    while True:
        if not state.worker_enabled:
            await asyncio.sleep(0.25)
            continue

        db = SessionLocal()
        try:
            # Check for regular jobs first
            job = (
                db.query(Job)
                .filter(Job.status == "pending")
                .order_by(Job.id.asc())
                .first()
            )
            
            # If no regular jobs, check for AIID jobs
            aiid_job = None
            if not job:
                aiid_job = (
                    db.query(AIIDJob)
                    .filter(AIIDJob.status == "pending")
                    .order_by(AIIDJob.id.asc())
                    .first()
                )

            if not job and not aiid_job:
                await asyncio.sleep(POLL_SECONDS)
                continue

            # Process whichever job we found
            current_job = job or aiid_job
            is_aiid_table = aiid_job is not None

            log_job(current_job, f"picked up ({current_job.kind}, {current_job.url}) [table: {'aiid_jobs' if is_aiid_table else 'jobs'}]")

            current_job.status = "running"
            current_job.tries = (current_job.tries or 0) + 1
            current_job.started_at = datetime.utcnow()
            current_job.updated_at = datetime.utcnow()
            db.commit()

            try:
                start = time.time()

                if current_job.kind == "aiid":
                    log_step(current_job, "processing AIID job")
                    current_job.model_name = get_current_model_name()
                    process_aiid_job(db, current_job)
                    current_job.status = "done"
                    current_job.last_error = ""
                else:
                    log_step(current_job, "processing ingest job")
                    result = await asyncio.to_thread(process_url_to_db, db, current_job.url, current_job)

                    if result.get("skipped"):
                        current_job.status = "skipped"
                        current_job.last_error = result.get("reason", "")
                        log_step(current_job, f"SKIPPED ({result.get('reason')})")
                    else:
                        current_job.status = "done"
                        current_job.last_error = ""
                        log_step(current_job, "DONE")

                # Set completion time for successful jobs
                if current_job.status in ["done", "skipped"]:
                    current_job.completed_at = datetime.utcnow()
                
                current_job.updated_at = datetime.utcnow()
                db.commit()

                elapsed = round(time.time() - start, 2)
                log_job(current_job, f"finished in {elapsed}s → status={current_job.status}")

            except Exception as e:
                current_job.status = "error"
                current_job.last_error = str(e)
                current_job.completed_at = datetime.utcnow()
                current_job.updated_at = datetime.utcnow()
                db.commit()
                log_job(current_job, f"ERROR: {e}")

        except Exception as loop_err:
            logger.exception("[worker] LOOP ERROR: %s", loop_err)
        finally:
            db.close()

        await asyncio.sleep(0.05)
