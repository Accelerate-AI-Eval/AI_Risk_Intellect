"""Router agent — picks the right specialist prompt for each article.

The production data showed that a single generic extraction prompt
produces:
  - 65% of risks defaulted to "model_misuse_prompt_injection"
  - 59% of OWASP tags defaulted to OWASP-LLM-GENERAL
  - 25-36% failure rate on news sites vs 6% on arxiv

By routing each article to a content-class-specific prompt, we tailor
the extraction to the article's structure and reduce the taxonomy
collapse.

Routing strategy:
  1. Cheap deterministic checks first (URL domain, keyword patterns)
     handle the obvious cases for free
  2. Ambiguous content gets a single Haiku call (~$0.0001) to classify

Five specialists live in app/llm/prompts/specialists/:
  news_incident.txt        — for news domains
  research_paper.txt       — for arxiv/ACM/IEEE
  policy_document.txt      — for gov/EU/NIST/ISO
  vulnerability_advisory.txt — for CVE/vendor advisories
  bias_fairness.txt        — for discrimination/fairness incidents

Feature-flagged via ROUTER_ENABLED=true (default off until validated).
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

logger = logging.getLogger("airisk")


SPECIALISTS_DIR = Path(__file__).resolve().parents[1] / "llm" / "prompts" / "specialists"

# Mapping of specialist name -> filename
_SPECIALIST_FILES = {
    "news_incident": "news_incident.txt",
    "research_paper": "research_paper.txt",
    "policy_document": "policy_document.txt",
    "vulnerability_advisory": "vulnerability_advisory.txt",
    "bias_fairness": "bias_fairness.txt",
}


@dataclass
class RouteDecision:
    specialist: str          # one of the keys above, or "default" for no routing
    reason: str
    confidence: float
    cost_usd: float
    used_llm: bool


# ---------------------------------------------------------------------------
# Domain-based shortcuts (free)
# ---------------------------------------------------------------------------

_DOMAIN_HINTS = {
    "research_paper": (
        "arxiv.org", "aclweb.org", "openreview.net", "papers.nips.cc",
        "papers.nips.cc", "proceedings.neurips.cc", "proceedings.mlr.press",
        "ieee.org", "ieeexplore.ieee.org", "acm.org", "dl.acm.org",
        "link.springer.com", "sciencedirect.com",
    ),
    "policy_document": (
        "nist.gov", "gov.uk", "europa.eu", "eur-lex.europa.eu",
        "iso.org", "oecd.org", "whitehouse.gov", "congress.gov",
        "ftc.gov", "ec.europa.eu", "ema.europa.eu",
    ),
    "vulnerability_advisory": (
        "nvd.nist.gov", "cve.mitre.org", "cve.org", "cisa.gov",
        "github.com/advisories",
    ),
}


_BIAS_KEYWORDS = (
    "bias", "discrimination", "racist", "sexist", "fairness",
    "disparate impact", "protected class", "demographic parity",
)

_VULN_KEYWORDS = (
    "cve-", "cvss", "patch", "vulnerability", "exploit", "0-day",
    "zero-day", "advisory",
)


def _domain_lookup(url: str) -> Optional[str]:
    """Free domain-based routing for the obvious cases.

    We check most-specific specialists first (vulnerability_advisory >
    policy_document) so e.g. nvd.nist.gov routes to vulnerability_advisory
    not policy_document (the latter would match the substring 'nist.gov').
    """
    if not url:
        return None
    url_lower = url.lower()
    # Order matters: most-specific first.
    for specialist in ("vulnerability_advisory", "research_paper", "policy_document"):
        for d in _DOMAIN_HINTS.get(specialist, ()):
            if d in url_lower:
                return specialist
    return None


def _keyword_lookup(title: str, snippet: str) -> Optional[str]:
    """Free keyword-based routing for the obvious cases."""
    blob = (title + " " + snippet).lower()
    # Vulnerability advisories often have CVE-YYYY-NNNNN in the title.
    if re.search(r"cve[-\s]\d{4}[-\s]\d+", blob):
        return "vulnerability_advisory"
    if any(k in blob for k in _VULN_KEYWORDS):
        return "vulnerability_advisory"
    # Bias/fairness needs strong signals to override news routing.
    bias_hits = sum(1 for k in _BIAS_KEYWORDS if k in blob)
    if bias_hits >= 2:
        return "bias_fairness"
    return None


# ---------------------------------------------------------------------------
# Specialist prompt loader (cached)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=8)
def _load_specialist_prompt(specialist: str) -> Optional[str]:
    """Read the specialist prompt file. Cached for the lifetime of the process."""
    filename = _SPECIALIST_FILES.get(specialist)
    if not filename:
        return None
    p = SPECIALISTS_DIR / filename
    if not p.exists():
        logger.warning("router_agent: specialist prompt missing: %s", p)
        return None
    return p.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# LLM-based routing (~$0.0001/call)
# ---------------------------------------------------------------------------

_ROUTER_SYSTEM_PROMPT = """You are a content classifier for an AI risk extraction pipeline.

Given an article title, URL, and opening, classify it into ONE of these 6 categories so the right specialist extractor is invoked:

  news_incident          — News article describing a specific AI incident, accident, or harm
  research_paper         — Academic paper (arxiv, ACM, IEEE) describing AI capability or vulnerability research
  policy_document        — Government/regulatory document (NIST, EU AI Act, ISO, etc.)
  vulnerability_advisory — CVE entry or vendor security advisory
  bias_fairness          — Article specifically about AI discrimination, bias, or unfair outcomes
  default                — None of the above (use the generic extractor)

Respond with ONLY a JSON object, no prose:
{"specialist": "<one_of_above>", "reason": "<short justification>", "confidence": 0.0-1.0}
"""


def _llm_route(title: str, snippet: str, url: str) -> RouteDecision:
    """Call Bedrock Haiku to classify ambiguous articles. ~$0.0001/call."""
    try:
        from app.llm.bedrock_llm import get_bedrock_client
    except Exception as e:
        logger.warning("router_agent: bedrock unavailable: %s", e)
        return RouteDecision(
            specialist="default", reason="bedrock_unavailable",
            confidence=0.0, cost_usd=0.0, used_llm=False,
        )

    user_prompt = f"""Title: {title}
URL: {url}

Article opening (first 400 chars):
{snippet[:400]}"""

    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 150,
        "temperature": 0.1,
        "system": _ROUTER_SYSTEM_PROMPT,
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
            return RouteDecision(specialist="default", reason="empty_response",
                                  confidence=0.0, cost_usd=cost, used_llm=True)
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_blocks[0]["text"].strip())
        parsed = json.loads(raw)

        specialist = parsed.get("specialist", "default")
        if specialist not in _SPECIALIST_FILES and specialist != "default":
            specialist = "default"

        return RouteDecision(
            specialist=specialist,
            reason=str(parsed.get("reason", "llm_decision"))[:200],
            confidence=float(parsed.get("confidence", 0.5)),
            cost_usd=cost,
            used_llm=True,
        )
    except Exception as e:
        logger.warning("router_agent: LLM call failed: %s", e)
        return RouteDecision(specialist="default", reason=f"llm_error:{e}",
                              confidence=0.0, cost_usd=0.0, used_llm=False)


def route(title: str, text: str, url: str = "") -> RouteDecision:
    """Pick a specialist for this article.

    Returns a RouteDecision with the specialist key. Caller passes the
    specialist's prompt to bedrock_llm via the system_prompt_override
    kwarg.
    """
    snippet = (text or "")[:400]

    # 1. Free domain-based routing.
    by_domain = _domain_lookup(url or "")
    if by_domain:
        return RouteDecision(specialist=by_domain, reason=f"domain_match:{url}",
                              confidence=0.95, cost_usd=0.0, used_llm=False)

    # 2. Free keyword-based routing for vuln/bias.
    by_keyword = _keyword_lookup(title or "", snippet)
    if by_keyword:
        return RouteDecision(specialist=by_keyword, reason="keyword_match",
                              confidence=0.85, cost_usd=0.0, used_llm=False)

    # 3. Ambiguous → LLM call.
    return _llm_route(title or "", snippet, url or "")


def get_specialist_prompt(specialist: str) -> Optional[str]:
    """Load the specialist prompt file. Returns None if specialist == "default"
    or the file is missing — caller should fall back to the active prompt."""
    if specialist == "default":
        return None
    return _load_specialist_prompt(specialist)


def is_enabled() -> bool:
    return os.getenv("ROUTER_ENABLED", "false").lower() in ("1", "true", "yes")
