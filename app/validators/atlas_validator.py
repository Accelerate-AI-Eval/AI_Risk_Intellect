"""MITRE ATLAS attack-pattern validator (v5.4.0).

Source: https://github.com/mitre-atlas/atlas-data — STIX 2.1 bundles.
This validator works against `app/catalogs/atlas_v5_4_0.json`, which
captures the 16 tactics + 27 highest-signal techniques (including the
2026 additions: AML.T0072 Publish Poisoned AI Agent Tool and
AML.T0073 Escape to Host).

For each Technical/Security risk, this validator:
  1. Matches the risk's text against ATLAS technique keywords
  2. Returns matching technique IDs (e.g., AML.T0051) for tagging
  3. Identifies the relevant ATLAS tactics

Cost: $0 (purely local lookup).
Feature-flagged via ATLAS_VALIDATION_ENABLED=true.
"""

from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import List

logger = logging.getLogger("airisk")

CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalogs" / "atlas_v5_4_0.json"


@lru_cache(maxsize=1)
def _load_catalog() -> dict:
    if not CATALOG_PATH.exists():
        logger.warning("atlas_validator: catalog missing at %s", CATALOG_PATH)
        return {}
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("atlas_validator: failed to parse catalog: %s", e)
        return {}


def _is_security_risk(risk: dict) -> bool:
    """Only run ATLAS matching on Technical/Security risks — saves cycles."""
    primary = (risk.get("primary_risk") or "").lower()
    secondary = (risk.get("secondary_risks") or "").lower()
    if "technical" in primary:
        return True
    if "security" in secondary or "privacy" in secondary or "data risk" in secondary:
        return True
    # Also catch security-flavored attack vectors regardless of primary class.
    av = (risk.get("attack_vector") or "").lower()
    return any(k in av for k in (
        "injection", "exfiltrat", "vulnerab", "exploit", "attack", "adversar"
    ))


def validate(risk: dict) -> dict:
    """Find matching MITRE ATLAS techniques for this risk.

    Returns:
      {
        "matched": bool,
        "techniques": [{"id": "AML.T0051", "name": "...", "tactics": [...]}, ...],
        "tactic_ids": ["AML.TA0004", ...],   # union of all matched techniques' tactics
      }
    """
    catalog = _load_catalog()
    if not catalog:
        return {"matched": False, "error": "catalog_missing", "techniques": []}

    if not _is_security_risk(risk):
        return {"matched": False, "skipped": "not_security_risk", "techniques": []}

    text = " ".join([
        risk.get("risk_title") or "",
        risk.get("description") or "",
        risk.get("attack_vector") or "",
        risk.get("observable_indicators") or "",
        risk.get("risk_type_detected") or "",
    ]).lower()

    # Build a quick lookup: tactic_id -> name for the response.
    tactics_by_id = {t["id"]: t["name"] for t in catalog.get("tactics", [])}

    matched_techniques: List[dict] = []
    matched_tactic_ids: set = set()

    for technique in catalog.get("techniques", []):
        keywords = technique.get("keywords", [])
        # Sort keywords descending by length so multi-word matches win.
        for kw in sorted(keywords, key=len, reverse=True):
            if kw.lower() in text:
                tactic_ids = technique.get("tactic_ids", [])
                matched_techniques.append({
                    "id": technique["id"],
                    "name": technique["name"],
                    "matched_keyword": kw,
                    "tactic_ids": tactic_ids,
                    "tactic_names": [tactics_by_id.get(tid, tid) for tid in tactic_ids],
                })
                matched_tactic_ids.update(tactic_ids)
                break  # one match per technique is enough

    return {
        "matched": bool(matched_techniques),
        "techniques": matched_techniques,
        "tactic_ids": sorted(matched_tactic_ids),
    }


def is_enabled() -> bool:
    return os.getenv("ATLAS_VALIDATION_ENABLED", "false").lower() in ("1", "true", "yes")
