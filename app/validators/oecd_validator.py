"""OECD AI Incidents Monitor (AIM) harm-classification validator.

Source: https://oecd.ai/en/incidents — formal incident vs hazard
taxonomy with 4 harm categories from "Defining AI incidents and
related terms" (May 2024).

For each risk, this validator:
  1. Decides whether it's an INCIDENT (actual harm) or HAZARD (potential harm)
  2. Classifies the harm into one of 4 categories (a, b, c, d)
  3. Adds tags for downstream regulatory compliance use cases

Cost: $0 (purely rule-based).
Feature-flagged via OECD_VALIDATION_ENABLED=true.
"""

from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import List

logger = logging.getLogger("airisk")

CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalogs" / "oecd_aim_taxonomy.json"


@lru_cache(maxsize=1)
def _load_catalog() -> dict:
    if not CATALOG_PATH.exists():
        logger.warning("oecd_validator: catalog missing at %s", CATALOG_PATH)
        return {}
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("oecd_validator: failed to parse catalog: %s", e)
        return {}


def _classify_incident_vs_hazard(text_lower: str, catalog: dict) -> str:
    """Return 'incident' or 'hazard' based on temporal/factual indicators.

    Heuristic: count incident-vs-hazard signal words. Defaults to 'hazard'
    on tie, since extracted risks are often potential rather than realized.
    """
    iv = catalog.get("incident_vs_hazard", {})
    incident_indicators = iv.get("incident", {}).get("indicators", [])
    hazard_indicators = iv.get("hazard", {}).get("indicators", [])

    incident_hits = sum(1 for ind in incident_indicators if ind in text_lower)
    hazard_hits = sum(1 for ind in hazard_indicators if ind in text_lower)

    return "incident" if incident_hits > hazard_hits else "hazard"


def classify_harm(risk: dict) -> dict:
    """Classify the risk into OECD harm categories (a/b/c/d).

    Returns:
      {
        "matched": bool,
        "type":     "incident" | "hazard",
        "categories": [
          {"id": "a", "name": "Health & Bodily Harm", "matched_keywords": [...]},
          ...
        ],
        "primary_category": str,   # the highest-confidence single category
      }
    """
    catalog = _load_catalog()
    if not catalog:
        return {"matched": False, "error": "catalog_missing"}

    text = " ".join([
        risk.get("risk_title") or "",
        risk.get("description") or "",
        risk.get("attack_vector") or "",
        risk.get("observable_indicators") or "",
        risk.get("evidence_sources") or "",
    ])
    text_lower = text.lower()

    if not text_lower.strip():
        return {"matched": False, "error": "no_text"}

    # Step 1: incident vs hazard
    incident_type = _classify_incident_vs_hazard(text_lower, catalog)

    # Step 2: harm category — risks may match multiple categories.
    matched_categories: List[dict] = []
    primary_category = None
    primary_score = 0

    for category in catalog.get("harm_categories", []):
        keywords = category.get("keywords", [])
        matches = [kw for kw in keywords if kw in text_lower]
        if matches:
            matched_categories.append({
                "id": category["id"],
                "name": category["name"],
                "matched_keywords": matches,
                "score": len(matches),
            })
            if len(matches) > primary_score:
                primary_score = len(matches)
                primary_category = category["id"]

    if not matched_categories:
        return {
            "matched": False,
            "type": incident_type,
            "categories": [],
        }

    # Sort by score descending so the most-supported category is first.
    matched_categories.sort(key=lambda c: c["score"], reverse=True)

    return {
        "matched": True,
        "type": incident_type,
        "categories": matched_categories,
        "primary_category": primary_category,
    }


def is_enabled() -> bool:
    return os.getenv("OECD_VALIDATION_ENABLED", "false").lower() in ("1", "true", "yes")
