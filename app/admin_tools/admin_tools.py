# app/admin_tools/admin_tools.py

from __future__ import annotations
import csv
import io
import json
import logging
from datetime import datetime
from pathlib import Path as _Path
from typing import Any, Dict, List
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse

from sqlalchemy.orm import Session

try:
    import pandas as pd
except Exception:
    pd = None

from app.db import get_db, SessionLocal, Base, engine
from app.models import Article, Extraction, Risk, Control, Tag
from app.utils.industry_classifier import classify
from app.llm.local_llm import generate_json as _genjson
from app.aid_import import convert_aiid_to_risk_rows, enqueue_aiid_rows

log = logging.getLogger("airisk.admin")

# ============================================================
# SMALL HELPERS
# ============================================================

def _is_hx(request) -> bool:
    """Return True if the request was made via HTMX."""
    return request.headers.get("hx-request", "").lower() == "true"


def _html(msg: str, status: str = ""):
    """Return HTMLResponse-style HTML text."""
    cls = (
        "ok" if status == "ok"
        else "warn" if status == "warn"
        else "err" if status == "err"
        else ""
    )
    return f'<div class="status {cls}"><pre>{msg}</pre></div>'


def _exports_dir() -> _Path:
    """Ensure the exports directory exists and return its path."""
    d = (_Path.cwd() / "exports").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d

def _flatten_controls(payload: Dict[str, Any]) -> str:
    """Flatten controls array into a readable string."""
    ctrls = (payload.get("controls") or []) if isinstance(payload, dict) else []
    out: List[str] = []
    for c in ctrls:
        if not isinstance(c, dict):
            continue
        ref = (c.get("control_ref") or "").strip()
        name = (c.get("name") or "").strip()
        score = c.get("score")
        if score is None:
            out.append(f"{ref} — {name}".strip(" —"))
        else:
            out.append(f"{ref} — {name} (score={score})".strip())
    return " ; ".join(out)

def _meta_field(payload: Dict[str, Any], *path: str, default=None):
    """Extract nested field from payload metadata."""
    cur: Any = payload
    for k in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k)
    return cur if cur is not None else default

# ============================================================
# DB DROP / CREATE HELPERS
# ============================================================

def _drop_all():
    """Drop all tables defined in app.models (destructive)."""
    Base.metadata.drop_all(bind=engine)

def _create_all():
    """Recreate all tables defined in app.models."""
    Base.metadata.create_all(bind=engine)


# ============================================================
# EXPORT RISKS
# ============================================================

def export_risks_xlsx(db: Session):
    """Export risks and their metadata to XLSX or CSV."""
    rows: List[Dict[str, Any]] = []
    risks = db.query(Risk).order_by(Risk.risk_id.asc()).all()

    for r in risks:
        # Get associated articles through extractions
        extractions = db.query(Extraction).filter(Extraction.risk_id == r.risk_id).all()
        articles = [ext.article for ext in extractions if ext.article]
        
        for a in articles:
            snippet = (a.raw_text[:500] or "").strip() if a.raw_text else ""

            rows.append({
                "Risk_ID": f"RISK-{r.risk_id}",
                "Article_ID": a.id,
                "Article_Title": a.title or "",
                "Article_URL": a.url or "",
                "Created_At": r.created_at.isoformat() if r.created_at else "",
                
                # Risk fields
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
                
                # Evidence info
                "Evidence_Snippet": snippet,
                
                # Metadata
                "Tags": ", ".join([f"{t.namespace}:{t.name}" for t in r.tags]),
                "Model_Name": r.model_name or "",
            })

    outdir = _exports_dir()
    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    xlsx_path = outdir / f"risks-{ts}.xlsx"
    csv_path = outdir / f"risks-{ts}.csv"

    if pd is None:
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            if rows:
                writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            else:
                f.write("")
        return FileResponse(str(csv_path), filename=csv_path.name, media_type="text/csv")

    df = pd.DataFrame(rows)
    try:
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as w:
            df.to_excel(w, index=False, sheet_name="Risks")
        return FileResponse(str(xlsx_path), filename=xlsx_path.name,
                            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception:
        df.to_csv(csv_path, index=False, encoding="utf-8")
        return FileResponse(str(csv_path), filename=csv_path.name, media_type="text/csv")


# ============================================================
# DB RESET
# ============================================================

def admin_db_reset(request, confirm: str):
    """Reset the entire database schema."""
    from fastapi.responses import JSONResponse, HTMLResponse
    if confirm != "RESET":
        msg = "DB reset is destructive. Re-submit with confirm=RESET."
        return HTMLResponse(_html(msg, status="warn")) if _is_hx(request) else JSONResponse(
            {"status": "blocked", "detail": "Missing confirm=RESET"}, status_code=400
        )
    _drop_all()
    _create_all()
    msg = f"Database reset complete @ {datetime.utcnow().isoformat()}Z"
    return HTMLResponse(_html(msg, status="ok")) if _is_hx(request) else {"status": "ok", "detail": msg}


# ============================================================
# AIID IMPORT
# ============================================================

async def admin_import_aiid(request, incidents_file, reports_file, dry_run: bool, use_llm: bool):
    """Parse AIID files and enqueue jobs."""
    incidents_data = (await incidents_file.read()).decode("utf-8", errors="ignore")
    reports_data = (await reports_file.read()).decode("utf-8", errors="ignore")

    incidents_io = io.StringIO(incidents_data)
    reports_io = io.StringIO(reports_data)

    rows = convert_aiid_to_risk_rows(
        incidents_file=incidents_io,
        reports_file=reports_io,
        use_llm=False,
    )

    if not rows:
        return HTMLResponse(_html("AIID import produced 0 rows.")) if _is_hx(request) else {"status": "empty", "jobs_created": 0}

    db = SessionLocal()
    try:
        count = enqueue_aiid_rows(db, rows)
    finally:
        db.close()

    msg = f"AIID import enqueued {count} job(s)."
    return HTMLResponse(_html(msg, status="ok")) if _is_hx(request) else {"status": "ok", "jobs_created": count}


# ============================================================
# LLM SWITCH
# ============================================================

def switch_llm(request, mode: str):
    """Switch between local or Claude LLM."""
    from fastapi.responses import HTMLResponse
    from app.llm.local_llm import _save_provider, _load_provider
    mode = (mode or "").strip().lower()
    if mode not in ("local", "claude"):
        return HTMLResponse(_html(f"Invalid mode: {mode}", status="err"))
    _save_provider(mode)
    current = _load_provider()
    return HTMLResponse(f"<div id='llm-status'>Current provider: <b>{current.upper()}</b></div>")


def llm_status():
    """Return current LLM provider."""
    from fastapi.responses import HTMLResponse
    from app.llm.local_llm import _load_provider
    mode = _load_provider()
    return HTMLResponse(f"<div id='llm-status'>Current provider: <b>{mode.upper()}</b></div>")


# ============================================================
# INDUSTRY / SECTOR BACKFILL
# ============================================================

def admin_backfill_industry_sector(limit: int, use_llm: bool, db: Session):
    """
    This function is deprecated as the new schema has LLM classify risks directly.
    Keeping for backwards compatibility but it does nothing.
    """
    return {"status": "ok", "message": "Function deprecated - LLM handles classification", "updated": 0, "examined": 0}
