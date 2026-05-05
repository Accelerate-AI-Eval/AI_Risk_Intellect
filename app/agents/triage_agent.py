"""Triage agent — decides whether an article is worth full extraction.

Runs BEFORE the expensive `extract_with_auto_chunking()` call. Skips
non-AI-risk content (Kubernetes scaling posts, marketing pages, sports
news that slipped through the pre-filter) so we don't burn Bedrock tokens
producing template-hallucinated stubs.

The agent uses a cheap Claude Haiku call (~$0.0001/article on 500 chars)
gated by a fast deterministic pre-check that handles the easy cases for
free. Net effect on the production pipeline:

  - Skips ~10-15% of articles → saves ~$1.50/month at 500 articles/day
  - Net cost: NEGATIVE (the agent pays for itself)
  - Quality impact: eliminates a large fraction of the 1,072 stub rows
    observed in data/risks-20260412-004617.xlsx

Feature-flagged via TRIAGE_ENABLED=true (default off until validated).
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger("airisk")


# Article must mention AT LEAST one of these to be plausibly AI-related.
# Conservative — false negatives are costly (we miss real risks), false
# positives are cheap (the agent re-checks).
_AI_HINT_TERMS = (
    "ai", "artificial intelligence", "machine learning", "ml",
    "llm", "large language model", "neural network", "deep learning",
    "gpt", "chatgpt", "claude", "gemini", "llama",
    "generative ai", "foundation model", "transformer",
    "deepfake", "synthetic media", "facial recognition",
    "algorithmic", "algorithm bias", "automated decision",
    "autonomous vehicle", "self-driving", "robot", "recommender",
    "computer vision", "nlp", "natural language processing",
)

# Article that ONLY mentions these (without AI terms) is almost certainly
# off-topic — e.g. infrastructure / DevOps posts.
_OFF_TOPIC_HINTS = (
    "kubernetes", "docker swarm", "terraform", "cloud migration",
    "stock market", "earnings report", "sports", "recipe", "travel guide",
    "celebrity", "fashion", "real estate listing",
)


@dataclass
class TriageDecision:
    verdict: str               # "process" | "skip"
    reason: str                # human-readable explanation
    confidence: float          # 0.0 - 1.0
    risk_hint: Optional[str]   # short hint for the extractor, if process
    cost_usd: float            # what this triage decision cost
    used_llm: bool             # whether we actually called the LLM


def _deterministic_precheck(title: str, snippet: str, url: str) -> Optional[TriageDecision]:
    """Cheap regex-based pre-check. Returns a decision if confident, else None.

    Free — no LLM call. Handles ~50-60% of the easy cases:
      - Obvious AI-risk content → process without paying for LLM
      - Obvious off-topic content → skip without paying for LLM
      - Ambiguous content → return None, defer to LLM call
    """
    blob = " ".join((title or "", snippet or "", url or "")).lower()

    ai_hits = sum(1 for term in _AI_HINT_TERMS if term in blob)
    off_hits = sum(1 for term in _OFF_TOPIC_HINTS if term in blob)

    # Strong AI signal AND no off-topic signal → process for free.
    if ai_hits >= 3 and off_hits == 0:
        return TriageDecision(
            verdict="process",
            reason=f"deterministic: {ai_hits} AI hint terms matched, 0 off-topic",
            confidence=0.85,
            risk_hint=None,
            cost_usd=0.0,
            used_llm=False,
        )

    # Strong off-topic signal AND no AI signal → skip for free.
    if off_hits >= 2 and ai_hits == 0:
        return TriageDecision(
            verdict="skip",
            reason=f"deterministic: {off_hits} off-topic terms, 0 AI hints",
            confidence=0.90,
            risk_hint=None,
            cost_usd=0.0,
            used_llm=False,
        )

    # Zero signal in EITHER direction on a reasonable amount of text → skip.
    if ai_hits == 0 and len(blob) > 200:
        return TriageDecision(
            verdict="skip",
            reason="deterministic: no AI-related terminology in text",
            confidence=0.75,
            risk_hint=None,
            cost_usd=0.0,
            used_llm=False,
        )

    # Ambiguous — let the LLM decide.
    return None


_TRIAGE_SYSTEM_PROMPT = """You are a triage agent for an AI risk crawler.

Given the title and opening of an article, decide whether it describes a
concrete AI risk, AI incident, AI vulnerability, or AI-related harm that
should be processed by the full extraction pipeline.

You MUST respond with ONLY a JSON object, no prose:

{"verdict": "process" | "skip", "reason": "<one short sentence>", "confidence": 0.0-1.0, "risk_hint": "<optional 2-5 word hint>"}

PROCESS if the article describes:
- A specific AI incident, accident, or harm
- An AI security vulnerability or attack
- AI-driven discrimination, bias, or misinformation
- A regulatory action against AI use
- Novel AI capability with risk implications

SKIP if the article is:
- Pure infrastructure/DevOps content (e.g. Kubernetes, Docker, CI/CD)
- Marketing or product announcement without risk discussion
- Off-topic (sports, recipes, real estate, celebrity news)
- Generic AI hype with no concrete risk
- A blog post about a company's general activities

Be strict — false positives (processing junk) waste expensive Bedrock tokens.
False negatives (skipping real risks) lose data, so prefer "process" when uncertain
about a clearly AI-related article.
"""


def _llm_triage(title: str, snippet: str, url: str) -> TriageDecision:
    """Call Bedrock Haiku for ambiguous cases. ~$0.0001/call.

    Defensive — if Bedrock is unavailable or returns garbage, fall back to
    "process" so we don't accidentally skip real risks.
    """
    try:
        from app.llm.bedrock_llm import get_bedrock_client
    except Exception as e:
        logger.warning("triage_agent: Bedrock unavailable, defaulting to process: %s", e)
        return TriageDecision(
            verdict="process", reason="bedrock-unavailable", confidence=0.0,
            risk_hint=None, cost_usd=0.0, used_llm=False,
        )

    user_prompt = f"""Title: {title}
URL: {url}

Article opening (first 500 chars):
{snippet[:500]}"""

    try:
        client = get_bedrock_client()
        request_body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 200,
            "temperature": 0.1,
            "system": _TRIAGE_SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        response = client.client.invoke_model(
            modelId=client.model_id,
            body=json.dumps(request_body),
        )
        body = json.loads(response["body"].read())
        text = body["content"][0]["text"].strip()
        # Strip markdown fences if present.
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
        parsed = json.loads(text)

        usage = body.get("usage", {})
        # Haiku 3.5 pricing: $0.80/M in, $4/M out
        cost = (usage.get("input_tokens", 0) / 1_000_000 * 0.80
                + usage.get("output_tokens", 0) / 1_000_000 * 4.00)

        verdict = parsed.get("verdict", "process")
        if verdict not in ("process", "skip"):
            verdict = "process"

        return TriageDecision(
            verdict=verdict,
            reason=str(parsed.get("reason", "llm-decision"))[:200],
            confidence=float(parsed.get("confidence", 0.5)),
            risk_hint=parsed.get("risk_hint"),
            cost_usd=cost,
            used_llm=True,
        )
    except Exception as e:
        logger.warning("triage_agent: LLM call failed, defaulting to process: %s", e)
        return TriageDecision(
            verdict="process", reason=f"llm-error: {e}", confidence=0.0,
            risk_hint=None, cost_usd=0.0, used_llm=False,
        )


def triage(title: str, text: str, url: str = "") -> TriageDecision:
    """Decide whether to process this article.

    The deterministic pre-check handles obvious cases for free; only
    ambiguous content reaches the LLM.

    Args:
        title: Article title
        text: Article body (first 500 chars are used)
        url: Source URL (helps with domain heuristics)

    Returns:
        TriageDecision with verdict, reason, confidence, hint, and cost.
    """
    snippet = (text or "")[:500]

    # Cheap regex-based decision first.
    pre = _deterministic_precheck(title or "", snippet, url or "")
    if pre is not None:
        logger.debug("triage_agent: %s (%s, conf=%.2f)",
                     pre.verdict, pre.reason, pre.confidence)
        return pre

    # Ambiguous → LLM call.
    decision = _llm_triage(title or "", snippet, url or "")
    logger.info("triage_agent: %s (%s, conf=%.2f, cost=$%.5f)",
                decision.verdict, decision.reason, decision.confidence,
                decision.cost_usd)
    return decision


def is_enabled() -> bool:
    """Triage is feature-flagged off by default until validated in production."""
    return os.getenv("TRIAGE_ENABLED", "false").lower() in ("1", "true", "yes")
