# app/routes/analytics_routes.py

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, asc
from collections import Counter
from typing import Optional, List, Literal
import json

from app.db import get_db
from app.models import Article, Extraction, Risk, Tag

router = APIRouter(tags=["Analytics"])

# --- Helper for severity/likelihood levels ---
_SEV_LIK_LABELS = {
    1: ("Very Low", "Unlikely / minor localized impact"),
    2: ("Low", "Infrequent; limited scope and low impact"),
    3: ("Medium", "Plausible; contained impact requiring remediation"),
    4: ("High", "Likely or serious impact across users/systems"),
    5: ("Critical", "Imminent or systemic impact; urgent mitigation"),
}

def _level_label(n: int):
    try:
        i = int(n)
    except Exception:
        i = 3
    i = max(1, min(5, i))
    return _SEV_LIK_LABELS[i]

def article_to_dict(article: Article) -> dict:
    """Convert Article model to dictionary."""
    return {
        "id": article.id,
        "title": article.title,
        "url": article.url,
        "raw_text": article.raw_text[:500] + "..." if article.raw_text and len(article.raw_text) > 500 else article.raw_text,
        "sha256": article.sha256,
        "created_at": article.created_at.isoformat() if article.created_at else None,
        "extraction_count": len(article.extractions) if hasattr(article, 'extractions') and article.extractions else 0,
    }

def risk_to_dict(risk: Risk, include_analysis: bool = False) -> dict:
    """Convert Risk model to dictionary."""
    result = {
        "risk_id": risk.risk_id,
        "risk_title": risk.risk_title,
        "domains": risk.domains,
        "description": risk.description,
        "attack_vector": risk.attack_vector,
        "observable_indicators": risk.observable_indicators,
        "data_to_identify_risk": risk.data_to_identify_risk,
        "evidence_sources": risk.evidence_sources,
        "intent": risk.intent,
        "timing": risk.timing,
        "risk_type_detected": risk.risk_type_detected,
        "primary_risk": risk.primary_risk,
        "secondary_risks": risk.secondary_risks,
        "sector": risk.sector,
        "industry": risk.industry,
        
        # Analysis scores
        "total_accuracy_score": risk.total_accuracy_score,
        "context_clarity_score": risk.context_clarity_score,
        "keyword_score": risk.keyword_score,
        "tagging_accuracy_score": risk.tagging_accuracy_score,
        "evidence_strength_score": risk.evidence_strength_score,
        "model_confidence_level": risk.model_confidence_level,
        "model_name": risk.model_name,
        
        "created_at": risk.created_at.isoformat() if risk.created_at else None,
    }
    
    # Include analysis and justification if requested
    if include_analysis:
        if risk.analysis_json:
            result["analysis"] = risk.analysis_json
        if risk.justification:
            result["justification"] = risk.justification
    
    return result


def extraction_to_dict(extraction: Extraction, include_payload: bool = False, include_analysis: bool = False) -> dict:
    """Convert Extraction model to dictionary (now just a join table)."""
    result = {
        "id": extraction.id,
        "article_id": extraction.article_id,
        "risk_id": extraction.risk_id,
        "created_at": extraction.created_at.isoformat() if extraction.created_at else None,
    }
    
    # Include risk data if available
    if extraction.risk:
        result["risk"] = risk_to_dict(extraction.risk, include_analysis=include_analysis)
    
    return result


# --- 1. GET /api/analytics/summary - Dashboard Summary ---
@router.get("/summary")
def get_analytics_summary(db: Session = Depends(get_db)):
    """Get comprehensive dashboard summary with totals and top categories."""
    
    # Basic totals
    total_articles = db.query(Article).count()
    total_risks = db.query(Risk).count()
    
    # Top risk types
    risk_types = [row[0] for row in db.query(Risk.risk_type_detected).all() if row[0]]
    risk_type_counts = Counter(risk_types).most_common(10)
    
    # Top tags
    tag_pairs = []
    for r in db.query(Risk).all():
        for t in r.tags:
            tag_pairs.append(f"{t.namespace}:{t.name}")
    tag_counts = Counter(tag_pairs).most_common(10)
    
    # Recent activity (last 7 days)
    from datetime import datetime, timedelta
    week_ago = datetime.utcnow() - timedelta(days=7)
    recent_articles = db.query(Article).filter(Article.created_at >= week_ago).count()
    recent_risks = db.query(Risk).filter(Risk.created_at >= week_ago).count()
    
    return {
        "totals": {
            "articles": total_articles,
            "risks": total_risks,
            "recent_articles": recent_articles,
            "recent_risks": recent_risks,
        },
        "top_risk_types": [{"risk_type": risk_type, "count": count} for risk_type, count in risk_type_counts],
        "top_tags": [{"tag": tag, "count": count} for tag, count in tag_counts],
    }


# --- 2. GET /api/analytics/articles - List Articles ---
@router.get("/articles")
def list_articles(
    limit: int = Query(25, ge=1, le=100, description="Number of articles to return"),
    offset: int = Query(0, ge=0, description="Number of articles to skip"),
    order: Literal["asc", "desc"] = Query("desc", description="Sort order by creation date"),
    source: Optional[str] = Query(None, description="Filter by source"),
    db: Session = Depends(get_db),
):
    """List articles with pagination and filtering."""
    
    query = db.query(Article)
    
    # Apply filters
    if source:
        query = query.filter(Article.source == source)
    
    # Get total count
    total = query.count()
    
    # Apply ordering
    if order == "asc":
        query = query.order_by(asc(Article.created_at))
    else:
        query = query.order_by(desc(Article.created_at))
    
    # Apply pagination
    articles = query.offset(offset).limit(limit).all()
    
    return {
        "articles": [article_to_dict(article) for article in articles],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < total,
    }


# --- 3. GET /api/analytics/articles/{article_id} - Get Article Details ---
@router.get("/articles/{article_id}")
def get_article_details(article_id: int, db: Session = Depends(get_db)):
    """Get detailed article information including associated risks."""
    
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    
    # Get associated extractions
    extractions = db.query(Extraction).filter(Extraction.article_id == article_id).all()
    
    result = article_to_dict(article)
    result["raw_text"] = article.raw_text  # Include full text for detail view
    result["extractions"] = [extraction_to_dict(extraction) for extraction in extractions]
    
    return result


# --- 4. GET /api/analytics/risks - List All Risks ---
@router.get("/risks")
def list_risks(
    limit: int = Query(50, ge=1, le=200, description="Number of risks to return"),
    offset: int = Query(0, ge=0, description="Number of risks to skip"),
    order: Literal["asc", "desc"] = Query("desc", description="Sort order by creation date"),
    risk_type: Optional[str] = Query(None, description="Filter by risk type detected"),
    primary_risk: Optional[str] = Query(None, description="Filter by primary risk"),
    tag: Optional[str] = Query(None, description="Filter by tag (format: namespace:name)"),
    db: Session = Depends(get_db),
):
    """List risks with comprehensive filtering and pagination."""
    
    query = db.query(Risk)
    
    # Apply filters
    if risk_type:
        query = query.filter(Risk.risk_type_detected == risk_type)
    if primary_risk:
        query = query.filter(Risk.primary_risk == primary_risk)
    if tag:
        try:
            ns, name = tag.split(":", 1)
            query = query.join(Risk.tags).filter(Tag.namespace == ns, Tag.name == name)
        except ValueError:
            raise HTTPException(status_code=400, detail="Tag format should be 'namespace:name'")
    
    # Get total count
    total = query.count()
    
    # Apply ordering
    if order == "asc":
        query = query.order_by(asc(Risk.created_at))
    else:
        query = query.order_by(desc(Risk.created_at))
    
    # Apply pagination
    risks = query.offset(offset).limit(limit).all()
    
    return {
        "risks": [risk_to_dict(risk) for risk in risks],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < total,
    }


# --- 5. GET /api/analytics/risks/recent - Recent Risks ---
@router.get("/risks/recent")
def get_recent_risks(
    days: int = Query(7, ge=1, le=30, description="Number of days to look back"),
    limit: int = Query(20, ge=1, le=100, description="Number of risks to return"),
    db: Session = Depends(get_db),
):
    """Get recently created risks."""
    
    from datetime import datetime, timedelta
    cutoff_date = datetime.utcnow() - timedelta(days=days)
    
    risks = (
        db.query(Risk)
        .filter(Risk.created_at >= cutoff_date)
        .order_by(desc(Risk.created_at))
        .limit(limit)
        .all()
    )
    
    return {
        "risks": [risk_to_dict(risk) for risk in risks],
        "days": days,
        "count": len(risks),
    }


# --- 6. GET /api/analytics/risks/{risk_id} - Get Risk Details ---
@router.get("/risks/{risk_id}")
def get_risk_details(risk_id: int, db: Session = Depends(get_db)):
    """Get detailed risk information including full payload, analysis, and article context."""
    
    risk = db.query(Risk).filter(Risk.risk_id == risk_id).first()
    if not risk:
        raise HTTPException(status_code=404, detail="Risk not found")
    
    # Get associated extractions and articles
    extractions = db.query(Extraction).filter(Extraction.risk_id == risk_id).all()
    articles = [ext.article for ext in extractions if ext.article]
    
    # Get evidence snippet from first article
    snippet = ""
    if articles:
        text = articles[0].raw_text or ""
        snippet = text[:500].strip() if text else ""
    
    result = risk_to_dict(risk, include_analysis=True)
    result.update({
        "articles": [article_to_dict(article) for article in articles],
        "evidence": {
            "snippet": snippet,
        },
    })
    
    return result


# --- 7. GET /api/analytics/categories - Top Risk Categories ---
@router.get("/categories")
def get_top_categories(
    limit: int = Query(10, ge=1, le=50, description="Number of categories to return"),
    db: Session = Depends(get_db),
):
    """Get top risk categories by count."""
    
    # Risk types
    risk_type_counts = (
        db.query(Risk.risk_type_detected, func.count(Risk.risk_id))
        .filter(Risk.risk_type_detected.isnot(None))
        .group_by(Risk.risk_type_detected)
        .order_by(desc(func.count(Risk.risk_id)))
        .limit(limit)
        .all()
    )
    
    # Primary risks
    primary_risk_counts = (
        db.query(Risk.primary_risk, func.count(Risk.risk_id))
        .filter(Risk.primary_risk.isnot(None))
        .group_by(Risk.primary_risk)
        .order_by(desc(func.count(Risk.risk_id)))
        .limit(limit)
        .all()
    )
    
    # Tag categories
    tag_query = (
        db.query(Tag.namespace, Tag.name, func.count(Tag.id))
        .join(Tag.risks)
        .group_by(Tag.namespace, Tag.name)
        .order_by(desc(func.count(Tag.id)))
        .limit(limit)
        .all()
    )
    
    return {
        "risk_types": [
            {"risk_type": risk_type, "count": count}
            for risk_type, count in risk_type_counts
        ],
        "primary_risks": [
            {"primary_risk": primary_risk, "count": count}
            for primary_risk, count in primary_risk_counts
        ],
        "tags": [
            {"namespace": namespace, "name": name, "tag": f"{namespace}:{name}", "count": count}
            for namespace, name, count in tag_query
        ],
    }


# --- 8. GET /api/analytics/tags - Tag Analysis ---
@router.get("/tags")
def get_tag_analysis(db: Session = Depends(get_db)):
    """Get comprehensive tag analysis."""
    
    # Tag distribution
    tag_query = (
        db.query(Tag.namespace, Tag.name, func.count(Tag.id))
        .join(Tag.risks)
        .group_by(Tag.namespace, Tag.name)
        .order_by(desc(func.count(Tag.id)))
        .limit(50)
        .all()
    )
    
    return {
        "tags": [
            {"namespace": namespace, "name": name, "tag": f"{namespace}:{name}", "count": count}
            for namespace, name, count in tag_query
        ],
    }


# --- 9. GET /api/analytics/analysis/scores - Analysis Score Distribution ---
@router.get("/analysis/scores")
def get_analysis_scores(db: Session = Depends(get_db)):
    """Get distribution of analysis scores across all risks."""
    
    # Get score distributions
    total_score_dist = (
        db.query(Risk.total_accuracy_score, func.count(Risk.risk_id))
        .filter(Risk.total_accuracy_score.isnot(None))
        .group_by(Risk.total_accuracy_score)
        .order_by(Risk.total_accuracy_score)
        .all()
    )
    
    # Confidence level distribution
    confidence_dist = (
        db.query(Risk.model_confidence_level, func.count(Risk.risk_id))
        .filter(Risk.model_confidence_level.isnot(None))
        .group_by(Risk.model_confidence_level)
        .all()
    )
    
    # Average scores
    avg_scores = db.query(
        func.avg(Risk.total_accuracy_score).label('avg_total'),
        func.avg(Risk.context_clarity_score).label('avg_context'),
        func.avg(Risk.keyword_score).label('avg_keyword'),
        func.avg(Risk.tagging_accuracy_score).label('avg_tagging'),
        func.avg(Risk.evidence_strength_score).label('avg_evidence')
    ).first()
    
    return {
        "score_distribution": [
            {"score": score, "count": count}
            for score, count in total_score_dist
        ],
        "confidence_distribution": {
            level: count for level, count in confidence_dist
        },
        "averages": {
            "total_accuracy": round(avg_scores.avg_total, 1) if avg_scores.avg_total else 0,
            "context_clarity": round(avg_scores.avg_context, 1) if avg_scores.avg_context else 0,
            "keyword": round(avg_scores.avg_keyword, 1) if avg_scores.avg_keyword else 0,
            "tagging_accuracy": round(avg_scores.avg_tagging, 1) if avg_scores.avg_tagging else 0,
            "evidence_strength": round(avg_scores.avg_evidence, 1) if avg_scores.avg_evidence else 0,
        }
    }


# --- 10. GET /api/analytics/analysis/quality - Quality Metrics ---
@router.get("/analysis/quality")
def get_quality_metrics(
    min_score: Optional[int] = Query(None, ge=0, le=100, description="Minimum total accuracy score"),
    confidence: Optional[str] = Query(None, description="Filter by confidence level (high/medium/low)"),
    db: Session = Depends(get_db)
):
    """Get quality metrics and filter risks by analysis scores."""
    
    query = db.query(Risk).filter(Risk.total_accuracy_score.isnot(None))
    
    # Apply filters
    if min_score is not None:
        query = query.filter(Risk.total_accuracy_score >= min_score)
    if confidence:
        query = query.filter(Risk.model_confidence_level == confidence)
    
    total_count = query.count()
    
    # Get top and bottom performers
    top_performers = (
        query.order_by(desc(Risk.total_accuracy_score))
        .limit(10)
        .all()
    )
    
    bottom_performers = (
        query.order_by(asc(Risk.total_accuracy_score))
        .limit(10)
        .all()
    )
    
    return {
        "total_count": total_count,
        "filters": {
            "min_score": min_score,
            "confidence": confidence,
        },
        "top_performers": [
            {
                "risk_id": r.risk_id,
                "risk_title": r.risk_title,
                "total_score": r.total_accuracy_score,
                "confidence": r.model_confidence_level,
                "domains": r.domains,
            }
            for r in top_performers
        ],
        "bottom_performers": [
            {
                "risk_id": r.risk_id,
                "risk_title": r.risk_title,
                "total_score": r.total_accuracy_score,
                "confidence": r.model_confidence_level,
                "domains": r.domains,
            }
            for r in bottom_performers
        ],
    }