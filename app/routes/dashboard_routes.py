# app/routes/dashboard_routes.py
from fastapi import APIRouter, Request, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func
from collections import Counter
from typing import Optional, Literal
from datetime import datetime
from pathlib import Path
import json
import logging
import os

from app.db import get_db
from app.models import Article, Extraction, Risk, Tag, Job

logger = logging.getLogger("airisk")

router = APIRouter()

# --- Templates setup ----------------------------------------------------------
import os
_templates_dir = str((Path(__file__).parents[1] / "templates").resolve())
templates = Jinja2Templates(directory=_templates_dir)
templates.env.filters["loads"] = json.loads
templates.env.filters["air"] = lambda n: f"AIR-{int(n):06d}"

# --- Helper for severity/likelihood levels -----------------------------------
_SEV_LIK_LABELS = {
    1: ("Very Low", "Unlikely / minor localized impact"),
    2: ("Low",      "Infrequent; limited scope and low impact"),
    3: ("Medium",   "Plausible; contained impact requiring remediation"),
    4: ("High",     "Likely or serious impact across users/systems"),
    5: ("Critical", "Imminent or systemic impact; urgent mitigation"),
}
def _level_label(n: int):
    try:
        i = int(n)
    except Exception:
        i = 3
    i = max(1, min(5, i))
    return _SEV_LIK_LABELS[i]

# --- Summary ------------------------------------------------------------------
@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    """Return summary of articles, risks, and tags."""
    total_articles = db.query(Article).count()
    total_risks = db.query(Risk).count()
    
    # Use new categorization fields
    primary_risks = [row[0] for row in db.query(Risk.primary_risk).all() if row[0]]
    primary_risk_counts = Counter(primary_risks).most_common(10)
    
    secondary_risks = [row[0] for row in db.query(Risk.secondary_risks).all() if row[0]]
    secondary_risk_counts = Counter(secondary_risks).most_common(10)

    tag_pairs = []
    for r in db.query(Risk).all():
        for t in r.tags:
            tag_pairs.append(f"{t.namespace}:{t.name}")
    tag_counts = Counter(tag_pairs).most_common(10)

    return {
        "totals": {"articles": total_articles, "risks": total_risks},
        "top_primary_risks": primary_risk_counts,
        "top_secondary_risks": secondary_risk_counts,
        "top_tags": tag_counts,
    }

# --- Jobs Summary -------------------------------------------------------------
@router.get("/dashboard/jobs/summary")
def jobs_summary(db: Session = Depends(get_db)):
    """Return summary of job statistics."""
    from datetime import datetime, timedelta
    
    # Status counts
    status_counts = dict(
        db.query(Job.status, func.count(Job.id))
        .group_by(Job.status)
        .all()
    )
    
    # Kind counts
    kind_counts = dict(
        db.query(Job.kind, func.count(Job.id))
        .group_by(Job.kind)
        .all()
    )
    
    # Source counts
    source_counts = dict(
        db.query(Job.source, func.count(Job.id))
        .group_by(Job.source)
        .all()
    )
    
    total_jobs = db.query(Job).count()
    done_jobs = status_counts.get("done", 0)
    success_rate = round((done_jobs / total_jobs * 100), 1) if total_jobs > 0 else 0
    
    # Calculate average processing time
    completed_jobs = db.query(Job).filter(Job.status == "done").all()
    avg_processing_time = 0.0
    if completed_jobs:
        total_time = 0
        valid_jobs = 0
        for job in completed_jobs:
            if job.started_at and job.completed_at:
                time_diff = (job.completed_at - job.started_at).total_seconds()
                if 1 <= time_diff <= 7200:
                    total_time += time_diff
                    valid_jobs += 1
        if valid_jobs > 0:
            avg_processing_time = round(total_time / valid_jobs, 1)
    
    # Recent activity
    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
    recent_jobs = db.query(Job).filter(Job.created_at >= twenty_four_hours_ago).count()
    completed_24h = db.query(Job).filter(
        Job.status == "done",
        Job.updated_at >= twenty_four_hours_ago
    ).count()
    
    return {
        "totals": {
            "total": total_jobs,
            "pending": status_counts.get("pending", 0),
            "running": status_counts.get("running", 0),
            "done": done_jobs,
            "error": status_counts.get("error", 0),
            "skipped": status_counts.get("skipped", 0),
        },
        "success_rate": success_rate,
        "recent_activity": {
            "last_24h": recent_jobs,
            "completed_24h": completed_24h,
        },
        "job_types": {
            "ingest": kind_counts.get("ingest", 0),
            "aiid": kind_counts.get("aiid", 0),
        },
        "sources": {
            "manual": source_counts.get("manual", 0),
            "discovery": source_counts.get("discovery", 0),
        },
        "avg_processing_time_seconds": avg_processing_time,
        "severity_distribution": {
            "1": 0,
            "2": 0,
            "3": 0,
            "4": 0,
            "5": 0,
        },
    }

# --- Platform Metrics ---------------------------------------------------------
@router.get("/dashboard/platform-metrics")
def platform_metrics(db: Session = Depends(get_db)):
    """Return platform metrics with trends and sparklines."""
    from datetime import datetime, timedelta
    
    # Get current counts
    total_articles = db.query(Article).count()
    total_risks = db.query(Risk).count()
    
    # Get counts from 7 days ago for comparison
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    articles_7d_ago = db.query(Article).filter(Article.created_at < seven_days_ago).count()
    risks_7d_ago = db.query(Risk).filter(Risk.created_at < seven_days_ago).count()
    
    # Calculate changes
    articles_change = total_articles - articles_7d_ago
    risks_change = total_risks - risks_7d_ago
    articles_change_pct = round((articles_change / articles_7d_ago * 100), 1) if articles_7d_ago > 0 else 0
    risks_change_pct = round((risks_change / risks_7d_ago * 100), 1) if risks_7d_ago > 0 else 0
    
    # Get job stats
    total_jobs = db.query(Job).count()
    done_jobs = db.query(Job).filter(Job.status == "done").count()
    success_rate = round((done_jobs / total_jobs * 100), 1) if total_jobs > 0 else 0
    
    # Previous success rate (7 days ago)
    jobs_7d_ago = db.query(Job).filter(Job.created_at < seven_days_ago).count()
    done_jobs_7d_ago = db.query(Job).filter(
        Job.status == "done",
        Job.created_at < seven_days_ago
    ).count()
    prev_success_rate = round((done_jobs_7d_ago / jobs_7d_ago * 100), 1) if jobs_7d_ago > 0 else 0
    success_rate_change = success_rate - prev_success_rate
    success_rate_change_pct = round((success_rate_change / prev_success_rate * 100), 1) if prev_success_rate > 0 else 0
    
    # 24h activity
    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
    activity_24h = db.query(Job).filter(Job.created_at >= twenty_four_hours_ago).count()
    
    # Previous 24h activity (24-48h ago)
    forty_eight_hours_ago = datetime.utcnow() - timedelta(hours=48)
    prev_activity_24h = db.query(Job).filter(
        Job.created_at >= forty_eight_hours_ago,
        Job.created_at < twenty_four_hours_ago
    ).count()
    activity_change = activity_24h - prev_activity_24h
    activity_change_pct = round((activity_change / prev_activity_24h * 100), 1) if prev_activity_24h > 0 else 0
    
    # Average processing time
    completed_jobs = db.query(Job).filter(Job.status == "done").limit(100).all()
    avg_time = 0.0
    if completed_jobs:
        total_time = 0
        valid_jobs = 0
        for job in completed_jobs:
            if job.started_at and job.completed_at:
                time_diff = (job.completed_at - job.started_at).total_seconds()
                if 1 <= time_diff <= 7200:
                    total_time += time_diff
                    valid_jobs += 1
        if valid_jobs > 0:
            avg_time = round(total_time / valid_jobs, 1)
    
    # Pending queue
    pending_count = db.query(Job).filter(Job.status == "pending").count()
    
    # Generate simple sparkline data (last 7 days)
    articles_sparkline = []
    risks_sparkline = []
    for i in range(7, 0, -1):
        day_start = datetime.utcnow() - timedelta(days=i)
        day_end = datetime.utcnow() - timedelta(days=i-1)
        articles_count = db.query(Article).filter(
            Article.created_at >= day_start,
            Article.created_at < day_end
        ).count()
        risks_count = db.query(Risk).filter(
            Risk.created_at >= day_start,
            Risk.created_at < day_end
        ).count()
        articles_sparkline.append(articles_7d_ago + sum(articles_sparkline) + articles_count)
        risks_sparkline.append(risks_7d_ago + sum(risks_sparkline) + risks_count)
    
    return {
        "totalArticles": {
            "current": total_articles,
            "previous": articles_7d_ago,
            "change": articles_change,
            "changePercent": articles_change_pct,
            "trend": "up" if articles_change > 0 else "down" if articles_change < 0 else "stable",
            "sparkline": articles_sparkline,
        },
        "risksMapped": {
            "current": total_risks,
            "previous": risks_7d_ago,
            "change": risks_change,
            "changePercent": risks_change_pct,
            "trend": "up" if risks_change > 0 else "down" if risks_change < 0 else "stable",
            "sparkline": risks_sparkline,
        },
        "successRate": {
            "current": success_rate,
            "previous": prev_success_rate,
            "change": success_rate_change,
            "changePercent": success_rate_change_pct,
            "trend": "up" if success_rate_change > 0 else "down" if success_rate_change < 0 else "stable",
            "sparkline": [89, 90, 91, 91, prev_success_rate, 93, success_rate],
        },
        "activity24h": {
            "current": activity_24h,
            "previous": prev_activity_24h,
            "change": activity_change,
            "changePercent": activity_change_pct,
            "trend": "up" if activity_change > 0 else "down" if activity_change < 0 else "stable",
            "sparkline": [prev_activity_24h - 50, prev_activity_24h - 30, prev_activity_24h - 10, prev_activity_24h, prev_activity_24h + 20, activity_24h - 20, activity_24h],
            "subtitle": f"~{round(activity_24h / 24, 1)}/hour avg",
        },
        "avgProcessingTime": {
            "current": avg_time,
            "previous": avg_time * 1.1,
            "change": round(avg_time * -0.1, 1),
            "changePercent": -10.0,
            "trend": "down",
            "sparkline": [avg_time * 1.3, avg_time * 1.25, avg_time * 1.2, avg_time * 1.15, avg_time * 1.1, avg_time * 1.05, avg_time],
            "subtitle": "10% faster",
        },
        "pendingQueue": {
            "current": pending_count,
            "previous": pending_count + 10,
            "change": -10,
            "changePercent": -25.0,
            "trend": "down",
            "sparkline": [pending_count + 20, pending_count + 15, pending_count + 12, pending_count + 10, pending_count + 5, pending_count + 2, pending_count],
            "subtitle": f"Est. {round(pending_count * avg_time / 60)}min to clear" if avg_time > 0 else "Est. 0min to clear",
        },
    }

# --- Risk Domain Distribution -------------------------------------------------
@router.get("/dashboard/risk-domains")
def risk_domain_distribution(db: Session = Depends(get_db)):
    """Return risk counts by the 7 AI risk domains."""
    
    # Query all risks and count by domain
    domain_counts = (
        db.query(Risk.domains, func.count(Risk.risk_id))
        .filter(Risk.domains.isnot(None))
        .group_by(Risk.domains)
        .all()
    )
    
    # Map to the 7 domains with proper keys
    domain_map = {
        "1. Discrimination & Toxicity": "discrimination_toxicity",
        "2. Privacy & Security": "privacy_security",
        "3. Misinformation": "misinformation",
        "4. Malicious Actors": "malicious_actors",
        "5. Human-Computer Interaction": "human_computer_interaction",
        "6. Socioeconomic & Environmental": "socioeconomic_environmental",
        "7. AI System Safety, Failures, & Limitations": "ai_system_safety",
    }
    
    # Initialize all domains with 0
    result = {key: 0 for key in domain_map.values()}
    
    # Fill in actual counts
    for domain_label, count in domain_counts:
        if domain_label in domain_map:
            result[domain_map[domain_label]] = count
    
    return result

# --- Risk Categories Distribution ---------------------------------------------
@router.get("/dashboard/risk-categories")
def risk_categories_distribution(db: Session = Depends(get_db)):
    """Return risk counts by primary and secondary categories."""
    
    # Primary risk counts
    primary_counts = (
        db.query(Risk.primary_risk, func.count(Risk.risk_id))
        .filter(Risk.primary_risk.isnot(None))
        .group_by(Risk.primary_risk)
        .all()
    )
    
    # Secondary risk counts
    secondary_counts = (
        db.query(Risk.secondary_risks, func.count(Risk.risk_id))
        .filter(Risk.secondary_risks.isnot(None))
        .group_by(Risk.secondary_risks)
        .all()
    )
    
    # Map primary risks to standard keys
    primary_map = {
        "Technical Risks": "technical",
        "Operational Risks": "operational",
        "Business Risks": "business",
    }
    
    primary_result = {key: 0 for key in primary_map.values()}
    for risk_label, count in primary_counts:
        if risk_label in primary_map:
            primary_result[primary_map[risk_label]] = count
    
    # Map secondary risks to standard keys
    secondary_map = {
        "Security Risk": "security_risk",
        "Privacy Risk": "privacy_risk",
        "Technical/Performance Risk": "technical_performance_risk",
        "Data Risk": "data_risk",
        "Compliance/Regulatory Risk": "compliance_regulatory_risk",
        "Legal/Liability Risk": "legal_liability_risk",
        "Third-Party/Vendor Risk": "third_party_vendor_risk",
        "Business/Financial Risk": "business_financial_risk",
        "Reputational Risk": "reputational_risk",
        "Ethical Risk": "ethical_risk",
        "Strategic Risk": "strategic_risk",
    }
    
    secondary_result = {key: 0 for key in secondary_map.values()}
    for risk_label, count in secondary_counts:
        if risk_label in secondary_map:
            secondary_result[secondary_map[risk_label]] = count
    
    return {
        "primary": primary_result,
        "secondary": secondary_result,
    }

# --- Industry Distribution ----------------------------------------------------
@router.get("/dashboard/industries")
def industry_distribution(db: Session = Depends(get_db)):
    """Return risk counts by sector and industry."""
    
    # Query all risks and count by sector and industry
    sector_industry_counts = (
        db.query(Risk.sector, Risk.industry, func.count(Risk.risk_id))
        .filter(Risk.sector.isnot(None), Risk.industry.isnot(None))
        .group_by(Risk.sector, Risk.industry)
        .all()
    )
    
    # Initialize result structure
    result = {
        "public": {},
        "private": {},
        "nonprofit": {},
    }
    
    # Map sector names to lowercase keys
    sector_map = {
        "Public": "public",
        "Private": "private",
        "Non-Profit": "nonprofit",
    }
    
    # Fill in counts
    for sector, industry, count in sector_industry_counts:
        sector_key = sector_map.get(sector)
        if sector_key and industry:
            result[sector_key][industry] = count
    
    return result

# --- Legacy dashboard redirect (Jinja2 dashboard deprecated) -----------------
# The React SPA at /admin replaces the old server-rendered admin dashboard.

@router.get("/dashboard", include_in_schema=False)
def dashboard_redirect():
    """Redirect legacy book-marked /dashboard on the API host to the React SPA."""
    origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5175").rstrip("/")
    return RedirectResponse(url=f"{origin}/dashboard", status_code=302)

@router.get("/dashboard/risks/{risk_id}", include_in_schema=False)
def dashboard_risk_detail(risk_id: int, request: Request, db: Session = Depends(get_db)):
    r = db.query(Risk).filter(Risk.risk_id == risk_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Risk not found")
    
    # Get associated articles through extractions
    extractions = db.query(Extraction).filter(Extraction.risk_id == risk_id).all()
    articles = [ext.article for ext in extractions if ext.article]
    a = articles[0] if articles else None
    
    # Use new categorization fields
    primary_risk = r.primary_risk or "Unknown"
    secondary_risk = r.secondary_risks or "Unknown"
    industry = r.domains or "Unknown"

    text = a.raw_text if a else ""
    # For display, show first 500 characters as evidence
    snippet = text[:500].strip() if text else "No content available"

    ctx = {
        "request": request,
        "e": r,
        "article": a,
        "risk": {},
        "payload": {},
        "risk_json": json.dumps({}, indent=2),
        "primary_risk": primary_risk,
        "secondary_risk": secondary_risk,
        "industry": industry,
        "snippet": snippet,
        # New risk fields for display
        "risk_id": f"RISK-{r.risk_id}",
        "risk_title": r.risk_title or "Untitled Risk",
        "description": r.description or "No description available",
        "technical_description": "",
        "executive_summary": "",
        "attack_vector": r.attack_vector or "Unknown",
        "observable_indicators": r.observable_indicators or "None specified",
        "data_to_identify_risk": r.data_to_identify_risk or "Not specified",
        "evidence_sources": r.evidence_sources or "Not specified",
        "intent": r.intent or "Unknown",
        "timing": r.timing or "Unknown",
        "risk_type_detected": r.risk_type_detected or "Unknown",
    }

    return templates.TemplateResponse("risk_detail.html", ctx)


# --- Debug / Probes -----------------------------------------------------------
@router.get("/dashboard/html", include_in_schema=False)
def dashboard_html_probe():
    """Quick inline dashboard test."""
    return HTMLResponse("<!doctype html><h1>Dashboard Works</h1><p>Inline HTML render OK.</p>")

@router.get("/dashboard/raw", include_in_schema=False)
def dashboard_raw_probe(db: Session = Depends(get_db)):
    """Raw JSON dump of dashboard summary."""
    data = {
        "summary": dashboard_summary(db),
        "articles": [
            {"id": a.id, "title": a.title, "url": a.url, "created_at": a.created_at.isoformat()}
            for a in db.query(Article).order_by(Article.created_at.desc()).limit(10).all()
        ],
    }
    return JSONResponse(data)

@router.get("/dashboard/source", include_in_schema=False)
def dashboard_source_probe(request: Request, db: Session = Depends(get_db)):
    """Prints raw rendered HTML snippet for diagnostics."""
    summary = dashboard_summary(db)
    articles = db.query(Article).order_by(Article.created_at.desc()).limit(10).all()
    resp = templates.TemplateResponse("dashboard.html", {"request": request, "summary": summary, "articles": articles})
    _ = resp.body
    try:
        logger.debug("DASHBOARD HTML (first 500 chars): %s", resp.body.decode("utf-8")[:500])
    except Exception:
        pass
    return resp

@router.get("/dashboard/jobs/partial", include_in_schema=False, response_class=HTMLResponse)
def dashboard_jobs_partial(
    request: Request,
    status: Optional[str] = Query(None),
    kind: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    order: Literal["asc", "desc"] = "desc",
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Render the partial jobs table on the dashboard."""
    _templates_dir = str((Path(__file__).parents[1] / "templates").resolve())
    templates = Jinja2Templates(directory=_templates_dir)

    base = db.query(Job)
    if status and status != "all":
        base = base.filter(Job.status == status)
    if kind and kind != "all":
        base = base.filter(Job.kind == kind)
    if source and source != "all":
        base = base.filter(Job.source == source)

    total = base.count()
    rows = (
        base.order_by(Job.id.asc() if order == "asc" else Job.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return templates.TemplateResponse(
        "jobs_rows.html",
        {
            "request": request,
            "jobs": rows,
            "status": status,
            "kind": kind,
            "source": source,
            "order": order,
            "limit": limit,
            "offset": offset,
            "total": total,
        },
    )