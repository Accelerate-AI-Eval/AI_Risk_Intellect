"""NIST AI 600-1 Generative AI Profile validator.

Source: https://www.nist.gov/itl/ai-risk-management-framework
NIST AI 600-1 (July 2024) defines 12 risk categories specific to or
amplified by generative AI, with 200+ governance actions across the 4
RMF functions (Govern / Map / Measure / Manage).

For each risk, this validator:
  1. Detects whether the risk involves generative AI (LLM, diffusion,
     foundation model). If not, returns matched=False and skips.
  2. Maps the risk to the closest NIST AI 600-1 risk category via
     keyword overlap.
  3. Adds a `nist_genai:<category_id>` tag for downstream consumers.

Cost: $0 (purely local lookup).
Feature-flagged via NIST_VALIDATION_ENABLED=true.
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

CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalogs" / "nist_ai_600_1.json"


# Keywords that indicate the risk involves GENERATIVE AI specifically.
# Phase V.4 only matters for GenAI risks — non-GenAI risks should fall
# back to the broader NIST AI RMF (not implemented here).
_GENAI_INDICATORS = (
    "generative ai", "genai", "llm", "large language model", "gpt",
    "chatgpt", "claude", "gemini", "llama", "mistral", "foundation model",
    "diffusion model", "stable diffusion", "dall-e", "midjourney",
    "transformer", "text generation", "image generation", "synthetic media",
    "deepfake", "prompt", "rag", "retrieval-augmented",
)


@lru_cache(maxsize=1)
def _load_catalog() -> dict:
    if not CATALOG_PATH.exists():
        logger.warning("nist_validator: catalog missing at %s", CATALOG_PATH)
        return {}
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("nist_validator: failed to parse catalog: %s", e)
        return {}


def _is_genai_risk(text: str) -> bool:
    text_lower = text.lower()
    return any(indicator in text_lower for indicator in _GENAI_INDICATORS)


def validate(risk: dict) -> dict:
    """Map this risk to the closest NIST AI 600-1 category.

    Returns:
      {
        "matched": bool,
        "category_id":   str,    # e.g. "INFO_SECURITY"
        "category_name": str,
        "description":   str,
        "score":         float,  # 0-1 confidence
        "matched_keywords": [str, ...],
      }
    """
    catalog = _load_catalog()
    if not catalog:
        return {"matched": False, "error": "catalog_missing"}

    full_text = " ".join([
        risk.get("risk_title") or "",
        risk.get("description") or "",
        risk.get("attack_vector") or "",
        risk.get("risk_type_detected") or "",
    ])

    # Skip non-GenAI risks — NIST AI 600-1 specifically targets generative AI.
    if not _is_genai_risk(full_text):
        return {"matched": False, "skipped": "not_genai_risk"}

    text_lower = full_text.lower()

    best_score = 0.0
    best_category = None
    best_matches: List[str] = []

    for category in catalog.get("categories", []):
        keywords = category.get("keywords", [])
        if not keywords:
            continue
        matches = [kw for kw in keywords if kw.lower() in text_lower]
        if not matches:
            continue
        # Score = matches/total, weighted by avg keyword length to favor specific matches.
        avg_specificity = sum(len(kw) for kw in matches) / len(matches) / 10.0
        score = (len(matches) / len(keywords)) * (1.0 + avg_specificity)
        if score > best_score:
            best_score = score
            best_category = category
            best_matches = matches

    if best_category is None or best_score < 0.05:
        return {"matched": False, "score": best_score}

    return {
        "matched": True,
        "category_id": best_category.get("id"),
        "category_name": best_category.get("name"),
        "description": best_category.get("description"),
        "score": round(best_score, 3),
        "matched_keywords": best_matches,
    }


def is_enabled() -> bool:
    return os.getenv("NIST_VALIDATION_ENABLED", "false").lower() in ("1", "true", "yes")
