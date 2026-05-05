# app/exports/export_routes.py

from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Article, Extraction, Risk, Tag

# Optional pandas support
try:
    import pandas as pd
except Exception:
    pd = None


router = APIRouter()


# ---------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------

def _exports_dir() -> Path:
    d = (Path.cwd() / "exports").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d

# ---------------------------------------------------------------------
# Filtering logic
# ---------------------------------------------------------------------

def _apply_filters(query, primary_risk, secondary_risk, domains, source,
                   created_after, created_before):
    """Apply filters using new risk schema."""
    
    if primary_risk:
        query = query.filter(Risk.primary_risk.ilike(f"%{primary_risk}%"))

    if secondary_risk:
        query = query.filter(Risk.secondary_risks.ilike(f"%{secondary_risk}%"))
    
    if domains:
        query = query.filter(Risk.domains.ilike(f"%{domains}%"))

    if source:
        query = query.join(Risk.extractions).join(Extraction.article).filter(Article.url.ilike(f"%{source}%"))

    if created_after:
        query = query.filter(Risk.created_at >= created_after)

    if created_before:
        query = query.filter(Risk.created_at <= created_before)

    return query


# ---------------------------------------------------------------------
# Export endpoint
# ---------------------------------------------------------------------

@router.get("/export/risks", include_in_schema=True)
def export_risks(
    primary_risk: str | None = Query(None, description="Filter by primary risk category"),
    secondary_risk: str | None = Query(None, description="Filter by secondary risk category"),
    domains: str | None = Query(None, description="Filter by industry domain"),
    source: str | None = Query(None, description="Filter by article URL"),
    created_after: datetime | None = Query(None),
    created_before: datetime | None = Query(None),
    db: Session = Depends(get_db),
):
    """
    Export all risks to Excel/CSV with optional filtering using new 21-field schema.

    Params:
    - primary_risk: filter by primary risk category (Technical/Operational/Business Risks)
    - secondary_risk: filter by secondary risk category
    - domains: filter by industry domain (e.g., "Healthcare", "Finance")
    - source: match Article.url
    - created_after/before: datetime bounds
    """

    # --- Query risks ------------------------------------------------------
    q = db.query(Risk).order_by(Risk.risk_id.asc())
    q = _apply_filters(q, primary_risk, secondary_risk, domains, source,
                       created_after, created_before)
    risks = q.all()

    # --- Build rows -------------------------------------------------------
    rows_risks = []
    rows_articles = []
    rows_tags = []

    for r in risks:
        # Get associated articles through extractions
        extractions = db.query(Extraction).filter(Extraction.risk_id == r.risk_id).all()
        articles = [ext.article for ext in extractions if ext.article]
        
        for a in articles:
            # Risk sheet
            rows_risks.append({
                "Risk_ID": f"RISK-{r.risk_id}",
                "Risk_Title": r.risk_title or "",
                "Domains": r.domains or "",
                "Description": r.description or "",
                "Attack_Vector": r.attack_vector or "",
                "Observable_Indicators": r.observable_indicators or "",
                "Data_to_Identify_Risk": r.data_to_identify_risk or "",
                "Evidence_Sources": r.evidence_sources or "",
                "Intent": r.intent or "",
                "Timing": r.timing or "",
                "Risk_Type_Detected": r.risk_type_detected or "",
                "Primary_Risk": r.primary_risk or "",
                "Secondary_Risks": r.secondary_risks or "",
                "Sector": r.sector or "",
                "Industry": r.industry or "",
                "Article_ID": a.id,
                "Article_Title": a.title or "",
                "Article_URL": a.url or "",
                "Created_At": r.created_at.isoformat() if r.created_at else "",
            })

            # Article sheet
            rows_articles.append({
                "Article_ID": a.id,
                "Title": a.title or "",
                "URL": a.url or "",
                "Created_At": a.created_at.isoformat() if a.created_at else "",
            })

        # Tags sheet
        for t in r.tags:
            rows_tags.append({
                "Risk_ID": r.risk_id,
                "Namespace": t.namespace,
                "Tag": t.name,
            })

    # ---------------------------------------------------------------------
    # Write to file
    # ---------------------------------------------------------------------
    out_dir = _exports_dir()
    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    xlsx_path = out_dir / f"risks-{ts}.xlsx"
    csv_path = out_dir / f"risks-{ts}.csv"

    # If pandas unavailable → CSV only
    if pd is None:
        import csv
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows_risks[0].keys()) if rows_risks else [])
            writer.writeheader()
            writer.writerows(rows_risks)
        return FileResponse(str(csv_path), filename=csv_path.name)

    # Full Excel export
    df_risks = pd.DataFrame(rows_risks)
    df_articles = pd.DataFrame(rows_articles)
    df_tags = pd.DataFrame(rows_tags)

    try:
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as w:
            df_risks.to_excel(w, index=False, sheet_name="Risks")
            df_articles.to_excel(w, index=False, sheet_name="Articles")
            df_tags.to_excel(w, index=False, sheet_name="Tags")

        return FileResponse(str(xlsx_path), filename=xlsx_path.name)

    except Exception:
        df_risks.to_csv(csv_path, index=False)
        return FileResponse(str(csv_path), filename=csv_path.name)
