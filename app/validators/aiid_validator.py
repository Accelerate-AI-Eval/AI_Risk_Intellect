"""AIID cross-reference validator.

Cross-references newly-extracted risks against the AI Incident Database
(https://incidentdatabase.ai/) — a curated catalog of ~3,500+ documented
real-world AI incidents maintained by the Responsible AI Collaborative.

The AIID exposes a public read-only GraphQL endpoint at
`/api/graphql` (https://incidentdatabase.ai/api/graphql).

Use cases:
  1. **Known incident detection** — if our extraction matches an existing
     AIID incident with high similarity, inherit AIID's editor-curated
     severity and add `aiid_known_incident:<id>` tag.
  2. **Novelty detection** — if no match found, flag as `potentially_novel`
     for human review (these are the most valuable to publish).
  3. **Severity calibration** — for matched incidents, compare our score
     against AIID's editor judgment to detect drift.

Cost: $0 (free public API). We cache aggressively — incidents change slowly
(~10s/week) so a 24h TTL is fine.

Feature-flagged via AIID_VALIDATION_ENABLED=true.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Optional

logger = logging.getLogger("airisk")

AIID_GRAPHQL_URL = os.getenv(
    "AIID_GRAPHQL_URL",
    "https://incidentdatabase.ai/api/graphql",
)
AIID_TIMEOUT_SEC = int(os.getenv("AIID_TIMEOUT_SEC", "10"))
AIID_CACHE_TTL_SEC = int(os.getenv("AIID_CACHE_TTL_SEC", str(24 * 3600)))


@dataclass
class AIIDMatch:
    """Result of an AIID cross-reference query."""
    matched: bool
    incident_id: Optional[int] = None
    incident_title: Optional[str] = None
    similarity_score: float = 0.0
    aiid_severity: Optional[str] = None
    matched_keywords: list = field(default_factory=list)
    novelty_flag: bool = False  # True if no match found
    error: Optional[str] = None


class _SimpleTTLCache:
    """Lightweight in-memory cache with TTL. Avoids adding a Redis dep."""

    def __init__(self, ttl_sec: int):
        self._ttl = ttl_sec
        self._store: dict = {}
        self._lock = Lock()

    def get(self, key: str):
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if time.time() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value):
        with self._lock:
            self._store[key] = (value, time.time() + self._ttl)


_cache = _SimpleTTLCache(AIID_CACHE_TTL_SEC)


def _extract_keywords(risk: dict) -> list[str]:
    """Pull salient keywords from a risk for AIID search.

    Strategy: take risk_title + the most distinctive nouns from description.
    Strips common AI-domain stopwords ('ai', 'system', 'risk') that would
    match almost everything in AIID.
    """
    import re
    title = (risk.get("risk_title") or "").lower()
    desc = (risk.get("description") or "")[:400].lower()

    # Tokenize, drop short tokens and AI-domain stopwords.
    stopwords = {
        "the", "a", "an", "and", "or", "of", "in", "on", "to", "for",
        "with", "by", "is", "are", "was", "were", "this", "that", "be",
        "ai", "system", "risk", "model", "use", "used", "using", "from",
    }
    words = re.findall(r"[a-z][a-z\-]{3,}", title + " " + desc)
    seen, keywords = set(), []
    for w in words:
        if w in stopwords or w in seen:
            continue
        seen.add(w)
        keywords.append(w)
        if len(keywords) >= 8:
            break
    return keywords


def _query_aiid(keywords: list[str]) -> Optional[dict]:
    """Query the AIID GraphQL endpoint for incidents matching keywords.

    Returns the raw GraphQL response dict, or None on failure.
    Network-aware: uses a short timeout and degrades gracefully so the
    extraction pipeline is never blocked by AIID outages.
    """
    if not keywords:
        return None

    cache_key = "aiid:" + ",".join(sorted(keywords))
    cached = _cache.get(cache_key)
    if cached is not None:
        return cached

    # Build a search query — AIID's GraphQL schema uses a `searchString`
    # parameter for full-text search over incidents.
    search_string = " ".join(keywords[:5])  # AIID's full-text is forgiving
    query = """
    query($search: String!) {
      incidents(query: { search_text: $search }, limit: 5) {
        incident_id
        title
        description
        date
      }
    }
    """
    payload = {"query": query, "variables": {"search": search_string}}

    try:
        import requests
        r = requests.post(
            AIID_GRAPHQL_URL,
            json=payload,
            timeout=AIID_TIMEOUT_SEC,
            headers={"User-Agent": "ai-risk-crawler/1.0 (+validation)"},
        )
        r.raise_for_status()
        data = r.json()
        _cache.set(cache_key, data)
        return data
    except Exception as e:
        logger.warning("aiid_validator: query failed: %s", e)
        return None


def _score_match(risk: dict, aiid_incident: dict) -> float:
    """Compute similarity score between our risk and an AIID incident.

    Uses Jaccard similarity over keyword sets — fast and dependency-free.
    Production deployment can swap this for embedding similarity later.
    """
    our_kw = set(_extract_keywords(risk))
    their_text = " ".join([
        aiid_incident.get("title") or "",
        aiid_incident.get("description") or "",
    ]).lower()

    import re
    their_words = set(re.findall(r"[a-z][a-z\-]{3,}", their_text))
    if not our_kw:
        return 0.0
    intersection = our_kw & their_words
    union = our_kw | their_words
    if not union:
        return 0.0
    return len(intersection) / len(union)


def cross_reference(risk: dict, threshold: float = 0.20) -> AIIDMatch:
    """Cross-reference a risk against AIID. Returns AIIDMatch.

    Threshold tuned empirically: 0.20 Jaccard ≈ "shares 1/5 of distinctive
    keywords" — high enough to filter coincidence, low enough to catch
    paraphrased reports of the same incident.
    """
    keywords = _extract_keywords(risk)
    if not keywords:
        return AIIDMatch(matched=False, novelty_flag=True,
                         error="no_extractable_keywords")

    response = _query_aiid(keywords)
    if response is None:
        return AIIDMatch(matched=False, error="aiid_unreachable")

    incidents = (response.get("data") or {}).get("incidents") or []
    if not incidents:
        return AIIDMatch(matched=False, novelty_flag=True,
                         matched_keywords=keywords)

    # Score each candidate, keep the best.
    best = max(
        ((inc, _score_match(risk, inc)) for inc in incidents),
        key=lambda t: t[1],
        default=(None, 0.0),
    )
    candidate, score = best
    if candidate is None or score < threshold:
        return AIIDMatch(matched=False, novelty_flag=True,
                         matched_keywords=keywords,
                         similarity_score=score)

    return AIIDMatch(
        matched=True,
        incident_id=candidate.get("incident_id"),
        incident_title=candidate.get("title"),
        similarity_score=score,
        matched_keywords=keywords,
        novelty_flag=False,
    )


def is_enabled() -> bool:
    return os.getenv("AIID_VALIDATION_ENABLED", "false").lower() in ("1", "true", "yes")
