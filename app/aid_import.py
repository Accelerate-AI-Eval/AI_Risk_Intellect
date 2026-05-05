# app/aid_import.py
"""
AIID (AI Incident Database) import utilities.
"""
from __future__ import annotations

import ast
import csv
import json
import logging
from typing import Any, Dict, List, IO
from datetime import datetime

log = logging.getLogger("airisk.aid_import")


def _parse_list_field(value: Any) -> List[str]:
    """
    AIID uses JSON-ish strings like '["foo", "bar"]'.
    Return a list of strings; fall back to [] on errors.
    """
    if isinstance(value, str) and value.strip():
        try:
            v = ast.literal_eval(value)
            if isinstance(v, list):
                return [str(x) for x in v]
        except Exception:
            pass
    return []


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _load_csv(f: IO[str]) -> List[Dict[str, Any]]:
    f.seek(0)
    reader = csv.DictReader(f)
    return list(reader)


def convert_aiid_to_risk_rows(
    incidents_file: IO[str],
    reports_file: IO[str],
    use_llm: bool = False,
) -> List[Dict[str, Any]]:
    """
    Read AI Incident Database CSVs and convert them into rows that can be passed
    into the job system for processing with the new risk schema.

    - incidents_file: incidents.csv
    - reports_file: reports.csv
    - use_llm: whether to ask the LLM to enrich (currently unused, done in worker)
    """
    log.info("Starting convert...")
    incidents = _load_csv(incidents_file)
    log.info("Loaded incidents: %d", len(incidents))
    reports = _load_csv(reports_file)
    log.info("Loaded reports: %d", len(reports))

    # Index reports by number
    reports_by_number: Dict[int, Dict[str, Any]] = {}
    for r in reports:
        try:
            rn = int(r.get("report_number"))
        except Exception:
            continue
        reports_by_number[rn] = r

    rows: List[Dict[str, Any]] = []

    for incident in incidents:
        incident_id = str(incident.get("incident_id") or "").strip()
        desc = (incident.get("description") or "").strip()
        log.info("Processing incident %s", incident_id)
        
        # parse incident.reports: "[1, 2, 3]"
        reports_raw = incident.get("reports")
        if isinstance(reports_raw, str) and reports_raw.strip():
            try:
                report_numbers = ast.literal_eval(reports_raw)
            except Exception:
                report_numbers = []
        else:
            report_numbers = []

        deployers = _parse_list_field(incident.get("Alleged deployer of AI system"))
        developers = _parse_list_field(incident.get("Alleged developer of AI system"))
        harmed = _parse_list_field(incident.get("Alleged harmed or nearly harmed parties"))

        # Build context for new schema
        entities_involved = ", ".join(sorted(set(deployers + developers)))
        affected_parties = ", ".join(sorted(set(harmed)))

        for rn in report_numbers:
            log.info("  Report: %s", rn)
            try:
                rn_int = int(rn)
            except Exception:
                continue

            rep = reports_by_number.get(rn_int)
            if not rep:
                continue

            url = (rep.get("url") or "").strip()
            title = (rep.get("title") or "").strip()
            text = (rep.get("text") or "") or ""
            snippet = text[:500]

            # If the report has no URL, synthesize an internal, stable one
            if not url:
                url = f"aiid://report/{rn_int}"

            # Base row for new schema (LLM will enrich in worker)
            base_row: Dict[str, Any] = {
                "Article_URL": url,
                "Article_Title": title,
                
                # New schema fields (will be enriched by LLM in worker)
                "Risk_Title": desc[:100] if desc else title[:100],
                "Description": desc or snippet,
                "Attack_Vector": "To be determined from incident analysis",
                "Observable_Indicators": "Incident reported in AIID database",
                "Data_to_Identify_Risk": "Incident reports, news articles, documentation",
                "Evidence_Sources": f"AIID Incident {incident_id}, Report {rn_int}",
                "Intent": "Unknown",
                "Timing": "Historical incident",
                "Risk_Type_Detected": "AI Incident",
                "Primary_Risk": "Technical Risks",
                "Secondary_Risks": "Technical/Performance Risk",
                "Domains": "7. AI System Safety, Failures, & Limitations",
                
                # Context for enrichment
                "Entities_Involved": entities_involved,
                "Affected_Parties": affected_parties,
                "Evidence_Snippet": snippet,
                
                # AIID-specific metadata
                "aiid_report_text": text,
                "aiid_incident_description": desc,
                "aiid_report_number": rn_int,
                "aiid_incident_id": incident_id,
            }

            # Build Tags: always include source + ids
            tags = [
                "source:aiid",
                f"aiid_incident:{incident_id}",
                f"aiid_report:{rn_int}",
            ]
            base_row["Tags"] = ",".join(tags)

            rows.append(base_row)

    # Ensure all expected columns exist
    expected_cols = [
        "Article_URL", "Article_Title", "Risk_Title", "Description",
        "Attack_Vector", "Observable_Indicators", "Data_to_Identify_Risk", 
        "Evidence_Sources", "Intent", "Timing", "Risk_Type_Detected", 
        "Primary_Risk", "Secondary_Risks", "Domains", "Evidence_Snippet", "Tags",
    ]
    for row in rows:
        for c in expected_cols:
            row.setdefault(c, "")
        
        row.setdefault("aiid_report_text", "")
        row.setdefault("aiid_incident_description", "")
        row.setdefault("aiid_report_number", None)
        row.setdefault("aiid_incident_id", None)
        row.setdefault("Entities_Involved", "")
        row.setdefault("Affected_Parties", "")

    return rows
    
# ---------------------------------------------------------------------
# NEW: enqueue AIID rows as jobs
# ---------------------------------------------------------------------
from sqlalchemy.orm import Session
from app.models import AIIDJob

def enqueue_aiid_rows(db: Session, rows: List[Dict[str, Any]]) -> int:
    """
    Create an AIIDJob for each AIID risk-row.

    The worker will later:
      - enrich the row (via LLM if needed)
      - create Article + Risk + Extraction with new schema
    """
    count = 0
    for row in rows:
        url = row.get("Article_URL", "").strip()

        # fallback URL if real URL missing
        if not url:
            rn = row.get("aiid_report_number") or "unknown"
            url = f"aiid://report/{rn}"
        
        # Check if job already exists
        existing = (
            db.query(AIIDJob)
            .filter(AIIDJob.url == url)
            .filter(AIIDJob.status.in_(["pending", "running"]))
            .first()
        )
        
        if existing:
            continue
        
        job = AIIDJob(
            url=url,
            kind="aiid",
            source="aiid",
            aiid_context=row,
            status="pending"
        )
        db.add(job)
        count += 1

    db.commit()
    return count
