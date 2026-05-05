"""MIT AI Risk Repository validator (v4 taxonomy).

Source: https://airisk.mit.edu/ — version 4 has 1,725 risks across 7
domains and 25 subdomains. The full risk database lives in a Google
Sheet; we instead transcribe the TAXONOMY structure (which is much
smaller and stable) into app/catalogs/mit_airisk_v4.json.

For each newly extracted risk, this validator:
  1. Identifies the closest MIT subdomain via keyword overlap
  2. Adds a `mit_airisk:<subdomain_id>` tag (e.g., mit_airisk:1.1)
  3. Detects taxonomy drift — when our domain disagrees with MIT's
     nearest match, flag for review

Cost: $0 (purely local lookup).
Feature-flagged via MIT_VALIDATION_ENABLED=true.
"""

from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

logger = logging.getLogger("airisk")

CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalogs" / "mit_airisk_v4.json"


@lru_cache(maxsize=1)
def _load_catalog() -> dict:
    """Load and cache the MIT taxonomy JSON."""
    if not CATALOG_PATH.exists():
        logger.warning("mit_validator: catalog missing at %s", CATALOG_PATH)
        return {}
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        logger.error("mit_validator: failed to parse catalog: %s", e)
        return {}


def _tokenize(text: str) -> set[str]:
    """Lowercase + alpha-only token set for keyword overlap matching."""
    return set(re.findall(r"[a-z][a-z\-]{2,}", (text or "").lower()))


def _score_subdomain(risk_tokens: set[str], subdomain: dict) -> float:
    """Compute a similarity score between a risk and a MIT subdomain.

    Uses keyword overlap weighted by keyword specificity (longer keywords
    score higher). Score is normalized to 0-1.
    """
    keywords = subdomain.get("keywords", [])
    if not keywords:
        return 0.0

    score = 0.0
    matched_count = 0
    total_weight = 0.0
    for kw in keywords:
        # Multi-word keywords (e.g. "prompt injection") need substring match;
        # single-word keywords use token-set membership.
        if " " in kw:
            # Reconstruct the input as a single string for substring check.
            # We don't have that here; approximate by checking if all words
            # of the keyword are in the token set.
            kw_words = set(kw.lower().split())
            if kw_words.issubset(risk_tokens):
                weight = len(kw_words) * 1.5  # multi-word matches are stronger
                score += weight
                matched_count += 1
            total_weight += len(kw_words) * 1.5
        else:
            kw_lower = kw.lower()
            weight = max(1.0, len(kw_lower) / 5.0)
            if kw_lower in risk_tokens:
                score += weight
                matched_count += 1
            total_weight += weight

    if total_weight == 0:
        return 0.0
    return score / total_weight


def validate(risk: dict) -> dict:
    """Find the closest MIT subdomain for this risk.

    Returns:
      {
        "matched":          bool,
        "subdomain_id":     str,        # e.g. "1.1"
        "subdomain_name":   str,
        "domain_id":        str,        # e.g. "1"
        "domain_name":      str,
        "score":            float,      # 0-1, our similarity confidence
        "domain_disagreement": bool,    # True if our `domains` field
                                        # disagrees with MIT's match
      }
    """
    catalog = _load_catalog()
    if not catalog:
        return {"matched": False, "error": "catalog_missing"}

    # Build the searchable text from risk fields.
    text_parts = [
        risk.get("risk_title") or "",
        risk.get("description") or "",
        risk.get("attack_vector") or "",
        risk.get("risk_type_detected") or "",
    ]
    risk_tokens = _tokenize(" ".join(text_parts))
    if not risk_tokens:
        return {"matched": False, "error": "no_extractable_tokens"}

    # Score every subdomain across all domains.
    best_score = 0.0
    best_subdomain: Optional[dict] = None
    best_domain: Optional[dict] = None

    for domain in catalog.get("domains", []):
        for subdomain in domain.get("subdomains", []):
            s = _score_subdomain(risk_tokens, subdomain)
            if s > best_score:
                best_score = s
                best_subdomain = subdomain
                best_domain = domain

    # Threshold: require minimum overlap so we don't tag random matches.
    if best_subdomain is None or best_score < 0.10:
        return {"matched": False, "score": best_score}

    # Detect taxonomy drift: our risk.domains starts with the MIT domain ID/name?
    our_domain = (risk.get("domains") or "").strip()
    mit_domain_marker = best_domain.get("id", "")
    mit_domain_name = best_domain.get("name", "")
    domain_disagreement = bool(
        our_domain and not (
            our_domain.startswith(f"{mit_domain_marker}.")
            or our_domain.startswith(f"{mit_domain_marker} ")
            or mit_domain_name.lower() in our_domain.lower()
        )
    )

    return {
        "matched": True,
        "subdomain_id": best_subdomain.get("id"),
        "subdomain_name": best_subdomain.get("name"),
        "domain_id": best_domain.get("id"),
        "domain_name": best_domain.get("name"),
        "score": round(best_score, 3),
        "domain_disagreement": domain_disagreement,
    }


def is_enabled() -> bool:
    return os.getenv("MIT_VALIDATION_ENABLED", "false").lower() in ("1", "true", "yes")
