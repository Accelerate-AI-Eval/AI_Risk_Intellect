# app/risk_quality.py
"""
Risk quality utilities for the new 21-field schema.
Simplified to focus on evidence validation and quality scoring.
"""
from __future__ import annotations

import json
import re
import logging
from typing import Dict, Tuple, Any

logger = logging.getLogger("risk_quality")
logger.setLevel(logging.INFO)

if not any(isinstance(h, logging.FileHandler) and getattr(h, 'name', None) == 'risk_quality.log'
           for h in logger.handlers):
    fh = logging.FileHandler("risk_quality.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(fh)

# ---------- Evidence verification & trimming ----------
def _clip(i: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, i))

def verify_and_trim_evidence(text: str, risk: Dict[str, Any], window: int = 420) -> Tuple[Dict, Dict]:
    """
    Verify evidence quality for new schema.
    Uses risk_title and description for keyword extraction.
    Returns (evidence_span, meta).
    """
    logger.info("🧩 [risk_quality] === VERIFY + TRIM EVIDENCE START ===")
    logger.info("🧩 Text length: %s characters", len(text))
    
    meta = {"evidence_ok": False, "repair": ""}
    
    # For new schema, we don't have evidence_span in the risk object
    # Instead, we'll create a good evidence window based on content
    
    # Extract keywords from risk_title and description
    cand = " ".join([
        (risk.get("risk_title") or ""),
        (risk.get("description") or "")[:200],  # First 200 chars of description
        (risk.get("attack_vector") or "")
    ])
    
    tokens = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", cand)]
    tokens = list(dict.fromkeys(tokens))[:8]
    
    if not tokens:
        # Fallback to beginning of text
        logger.info("🧩 [risk_quality] No keywords found, using text head")
        meta.update({"evidence_ok": True, "repair": "fallback-head"})
        return {"start": 0, "end": min(window, len(text))}, meta
    
    # Find best matching window
    best = (0, 0, -1)
    low = text.lower()
    for i in range(0, len(text), max(60, window // 2)):
        j = min(len(text), i + window)
        span = low[i:j]
        hits = sum(1 for tk in tokens if tk and tk in span)
        if hits > best[2]:
            best = (i, j, hits)
    
    s2, e2, hits = best
    meta.update({"evidence_ok": hits > 0, "repair": "keyword-window" if hits > 0 else "fallback-head"})
    logger.info("🧩 [risk_quality] Evidence found -> method=%s hits=%s span=(%s,%s)",
                meta["repair"], hits, s2, e2)
    logger.info("🧩 [risk_quality] === VERIFY + TRIM EVIDENCE END ===")
    
    if hits == 0:
        s2, e2 = 0, min(window, len(text))
    
    return {"start": s2, "end": e2}, meta

# ---------- Field Enhancement ----------
def enhance_risk_fields(snippet: str, risk: Dict[str, Any]) -> Dict[str, Any]:
    """
    Enhance risk fields with better content if they're too generic.
    For new 21-field schema.
    """
    logger.info("🧩 [risk_quality] === ENHANCE RISK FIELDS START ===")
    
    # Check if fields need enhancement
    def needs_enhancement(field_value: str, min_length: int = 15) -> bool:
        if not field_value:
            return True
        val = str(field_value).strip().lower()
        if val in {"", "unknown", "n/a", "na", "to be determined", "placeholder"}:
            return True
        return len(val) < min_length
    
    # Enhance observable_indicators if needed
    if needs_enhancement(risk.get("observable_indicators")):
        snip = snippet.lower()
        indicators = []
        if "error" in snip or "failure" in snip:
            indicators.append("System errors or failures")
        if "unauthorized" in snip or "access" in snip:
            indicators.append("Unauthorized access attempts")
        if "data" in snip and ("leak" in snip or "exposure" in snip):
            indicators.append("Data exposure or leakage")
        
        if indicators:
            risk["observable_indicators"] = "; ".join(indicators)
            logger.info("🧩 [risk_quality] Enhanced observable_indicators")
    
    # Enhance data_to_identify_risk if needed
    if needs_enhancement(risk.get("data_to_identify_risk")):
        risk["data_to_identify_risk"] = "System logs, monitoring data, security alerts, user reports"
        logger.info("🧩 [risk_quality] Enhanced data_to_identify_risk")
    
    logger.info("🧩 [risk_quality] === ENHANCE RISK FIELDS END ===")
    return risk

# ---------- Sanitizer for boilerplate ----------
def strip_boilerplate(snippet: str) -> str:
    """Remove common boilerplate from text snippets."""
    # Drop obvious navigation/link-only lines
    lines = [ln for ln in snippet.splitlines() if not re.match(r"^\s*https?://|^\s*[*•-]\s", ln)]
    out = "\n".join(lines).strip()
    # Collapse excessive whitespace
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"Computer Science\s*>\s*[^\\n]+\n", "", out)
    out = re.sub(r"\[Submitted.*?\]", "", out)
    return out[:800].rstrip()
