"""Coverage planner agent — steers source selection toward under-represented domains.

The production dataset (6,066 risks) shows skewed taxonomy distribution:
  33%  AI System Safety, Failures, & Limitations
  20%  Misinformation
  14%  Human-Computer Interaction
  12%  Malicious Actors
  10%  Discrimination & Toxicity
   8%  Privacy & Security
   1%  Socioeconomic & Environmental

The planner queries the last 7 days of extractions, computes domain
coverage, and asks Bedrock Haiku to recommend which 5 sources from the
available pool should be prioritized this cycle to balance coverage.

Cost: runs once per discovery cycle (every 30 min) → 48 calls/day with
Haiku ≈ $0.05/day = $1.50/month.

Feature-flagged via COVERAGE_PLANNER_ENABLED=true.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional

logger = logging.getLogger("airisk")


# Target distribution: roughly equal coverage across 7 domains.
# Deviation from this target drives which sources get prioritized.
_DOMAIN_TARGET_PCT = {
    "1. Discrimination & Toxicity": 14.3,
    "2. Privacy & Security": 14.3,
    "3. Misinformation": 14.3,
    "4. Malicious Actors": 14.3,
    "5. Human-Computer Interaction": 14.3,
    "6. Socioeconomic & Environmental": 14.3,
    "7. AI System Safety, Failures, & Limitations": 14.3,
}


@dataclass
class CoveragePlan:
    prioritized_sources: List[str] = field(default_factory=list)
    rationale: str = ""
    under_represented_domains: List[str] = field(default_factory=list)
    cost_usd: float = 0.0
    used_llm: bool = False
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Distribution snapshot (DB query)
# ---------------------------------------------------------------------------

def _get_domain_distribution(db_session, days: int = 7) -> dict:
    """Return {domain: count} for risks created in the last `days` days."""
    try:
        from app.models import Risk
        cutoff = datetime.utcnow() - timedelta(days=days)
        rows = (
            db_session.query(Risk.domains)
            .filter(Risk.created_at >= cutoff)
            .all()
        )
        counter: Counter = Counter()
        for (d,) in rows:
            if d:
                counter[d] += 1
        return dict(counter)
    except Exception as e:
        logger.warning("coverage_planner: failed to query distribution: %s", e)
        return {}


def _under_represented(distribution: dict, threshold_pct: float = 5.0) -> List[str]:
    """Return list of domains whose coverage is more than `threshold_pct`
    points below the target."""
    total = sum(distribution.values())
    if total == 0:
        return list(_DOMAIN_TARGET_PCT.keys())
    out = []
    for domain, target in _DOMAIN_TARGET_PCT.items():
        actual_pct = 100 * distribution.get(domain, 0) / total
        if actual_pct < target - threshold_pct:
            out.append(domain)
    return out


# ---------------------------------------------------------------------------
# Bedrock call
# ---------------------------------------------------------------------------

_PLANNER_SYSTEM_PROMPT = """You are a discovery coverage planner for an AI risk crawler.

Given:
  - The current 7-day taxonomy distribution (which risk domains are over- or under-covered)
  - The list of available RSS sources (with their typical content focus)
  - The crawler's per-cycle cap

Pick 5 sources from the available list to prioritize THIS cycle to improve domain balance. Favor sources that historically produce risks in under-covered domains.

Respond with ONLY a JSON object:
{
  "prioritized_sources": ["source_name_1", "source_name_2", ...],
  "rationale": "<one-sentence justification>"
}
"""


def _llm_plan(distribution: dict, available_sources: List[str],
              under_represented: List[str], cap: int) -> CoveragePlan:
    """Call Bedrock Haiku to pick prioritized sources."""
    try:
        from app.llm.bedrock_llm import get_bedrock_client
    except Exception as e:
        return CoveragePlan(error=f"bedrock_unavailable:{e}",
                             prioritized_sources=available_sources[:cap])

    user_prompt = f"""CURRENT 7-DAY DOMAIN DISTRIBUTION (count per domain):
{json.dumps(distribution, indent=2)}

UNDER-REPRESENTED DOMAINS (>5pp below target):
{json.dumps(under_represented, indent=2)}

AVAILABLE SOURCES:
{json.dumps(available_sources, indent=2)}

PER-CYCLE CAP: {cap}

Pick the 5 sources to prioritize this cycle to improve coverage."""

    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 400,
        "temperature": 0.2,
        "system": _PLANNER_SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_prompt}],
    }

    try:
        client = get_bedrock_client()
        response = client.client.invoke_model(
            modelId=client.model_id,
            body=json.dumps(request_body),
        )
        body = json.loads(response["body"].read())
        usage = body.get("usage", {})
        cost = client._compute_cost(
            usage.get("input_tokens", 0),
            usage.get("output_tokens", 0),
        )
        text_blocks = [b for b in (body.get("content") or []) if b.get("type") == "text"]
        if not text_blocks:
            return CoveragePlan(error="empty_response", cost_usd=cost,
                                 prioritized_sources=available_sources[:5])
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_blocks[0]["text"].strip())
        parsed = json.loads(raw)
        prioritized = parsed.get("prioritized_sources", [])
        # Defensive — only keep sources that are actually in the available list.
        valid = [s for s in prioritized if s in available_sources][:5]
        if not valid:
            valid = available_sources[:5]
        return CoveragePlan(
            prioritized_sources=valid,
            rationale=str(parsed.get("rationale", ""))[:500],
            under_represented_domains=under_represented,
            cost_usd=cost,
            used_llm=True,
        )
    except Exception as e:
        logger.warning("coverage_planner: llm call failed: %s", e)
        return CoveragePlan(error=f"call_failed:{e}",
                             prioritized_sources=available_sources[:5])


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def plan_cycle(available_sources: List[str], cap: int = 5,
                db_session=None) -> CoveragePlan:
    """Decide which sources to prioritize for the next discovery cycle.

    Args:
        available_sources: All source names from config/sources.yaml
        cap: How many to prioritize (default 5)
        db_session: Optional pre-opened SQLAlchemy session
                    (planner opens its own when None)
    """
    if not available_sources:
        return CoveragePlan(prioritized_sources=[], rationale="no_sources")

    close_db = False
    if db_session is None:
        try:
            from app.db import SessionLocal
            db_session = SessionLocal()
            close_db = True
        except Exception:
            db_session = None

    distribution: dict = {}
    if db_session is not None:
        try:
            distribution = _get_domain_distribution(db_session, days=7)
        finally:
            if close_db:
                try:
                    db_session.close()
                except Exception:
                    pass

    under = _under_represented(distribution)

    # If everything is balanced (or DB empty), no planning needed — return
    # round-robin slice for free.
    if not under:
        return CoveragePlan(
            prioritized_sources=available_sources[:cap],
            rationale="distribution_balanced",
            under_represented_domains=[],
        )

    return _llm_plan(distribution, available_sources, under, cap)


def is_enabled() -> bool:
    return os.getenv("COVERAGE_PLANNER_ENABLED", "false").lower() in ("1", "true", "yes")
