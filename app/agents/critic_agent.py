"""Critic agent — gated single-pass quality re-check.

Triggers a SECOND Bedrock call only when the initial extraction looks
weak (low score, low confidence, blank required fields, or hallucination
flags). The critic returns specific FIX SUGGESTIONS with evidence spans
rather than re-doing the entire extraction — much cheaper than a full
re-run.

Cost model:
  - Triggers on ~30-40% of extractions
  - Each critic call costs ~10% of a fresh extraction with prompt caching
  - Net spend at 500 articles/day: +$0.50/month
  - Quality lift: catches "unspecified" sweep that survives Phase 3

Uses Anthropic prompt caching (cache_control on the system prompt + schema)
so repeated invocations share the cached prefix at 90% discount.

Feature-flagged via CRITIC_ENABLED=true (default off until validated).
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger("airisk")


_CRITIC_SYSTEM_PROMPT = """You are a critic for an AI risk extraction pipeline.

You will be given:
  1. The original article text
  2. The structured risk extraction produced by a primary LLM
  3. A list of specific concerns (low confidence, blank fields, etc.)

Your job is to review the extraction and produce CONCRETE FIXES — not a
full re-extraction. For each problem you identify, return a fix object
with the field name, the corrected value, and the evidence span from
the source text that supports it.

CRITICAL RULES:
  - Only suggest fixes you can support with a direct quote from the source
  - If a field genuinely cannot be determined from the article, suggest
    null (the pipeline will route to human review)
  - Do NOT fabricate quotes — if no supporting text exists, set
    "evidence_span" to null
  - If the entire extraction is wrong (e.g. article isn't actually about
    AI), set "drop": true and the pipeline will discard it

Respond with ONLY a JSON object in this shape:

{
  "fixes": [
    {
      "field": "<field_name>",
      "current_value": "<what the primary extraction said>",
      "suggested_value": "<your corrected value, or null>",
      "evidence_span": "<verbatim quote from source, or null>",
      "reason": "<one-sentence justification>"
    }
  ],
  "drop": false,
  "summary": "<2-3 sentence overall assessment>"
}
"""


@dataclass
class Critique:
    fixes: List[dict] = field(default_factory=list)
    drop: bool = False
    summary: str = ""
    cost_usd: float = 0.0
    error: Optional[str] = None

    def applied_to(self, risk: dict) -> tuple[dict, List[str]]:
        """Apply this critique's fixes to a risk dict in place.

        Returns (modified_risk, list_of_changed_field_names).
        Skips fixes lacking evidence (these are the model's lower-confidence
        suggestions and we err on the side of preserving the original).
        """
        changed: List[str] = []
        if self.drop:
            return risk, changed

        for fix in self.fixes:
            field_name = fix.get("field")
            if not field_name or field_name not in risk:
                continue
            evidence = fix.get("evidence_span")
            suggested = fix.get("suggested_value")
            # Skip suggestions without evidence — too risky.
            if evidence is None:
                continue
            # Honor "null" suggestions by blanking the field.
            if suggested is None or (isinstance(suggested, str) and not suggested.strip()):
                if risk.get(field_name):
                    risk[field_name] = None
                    changed.append(field_name)
                continue
            if risk.get(field_name) != suggested:
                risk[field_name] = suggested
                changed.append(field_name)
        return risk, changed


# ---------------------------------------------------------------------------
# Triggering — when should we run the critic?
# ---------------------------------------------------------------------------

_NARRATIVE_FIELDS = (
    "description",
    "attack_vector",
    "observable_indicators",
    "evidence_sources",
)


def should_critique(risk: dict, score: Optional[float], confidence: Optional[str],
                     hallucination_flags: List[str], unknown_fields: List[str]) -> bool:
    """Return True if this extraction is weak enough to warrant a critic call.

    The triggers below catch the failure modes documented in the
    production data analysis:
      - Score below threshold (most common)
      - Low confidence self-report
      - Hallucination guard already flagged duplicates
      - Tool-use captured explicit refusals
      - Required narrative fields are blank/short
    """
    if not isinstance(risk, dict):
        return False
    if hallucination_flags:
        return True
    if unknown_fields:
        return True
    if confidence and confidence.lower() == "low":
        return True
    if score is None or score < 60:
        return True
    # Catch blank narrative fields the score may have overlooked.
    for f in _NARRATIVE_FIELDS:
        v = risk.get(f)
        if not v or (isinstance(v, str) and len(v.strip()) < 15):
            return True
    return False


# ---------------------------------------------------------------------------
# Bedrock call with prompt caching
# ---------------------------------------------------------------------------

def critique(risk_obj: dict, source_text: str) -> Critique:
    """Run a single Bedrock critic call on the extraction.

    Returns a Critique object. On any failure (Bedrock unreachable,
    invalid JSON returned, etc.) returns an empty Critique with an error
    field set — caller proceeds with the original extraction unmodified.
    """
    try:
        from app.llm.bedrock_llm import get_bedrock_client
    except Exception as e:
        logger.warning("critic_agent: bedrock unavailable: %s", e)
        return Critique(error="bedrock_unavailable")

    risk = risk_obj.get("risk") or {}
    concerns = _enumerate_concerns(risk_obj)

    # Cap source text — critic doesn't need the full document, just enough
    # context to verify quotes. 4000 chars covers >95% of typical articles.
    truncated_source = (source_text or "")[:4000]

    user_prompt = f"""ARTICLE TEXT:
{truncated_source}

PRIMARY LLM EXTRACTION:
{json.dumps(risk, indent=2, ensure_ascii=False)}

CONCERNS TO REVIEW:
{chr(10).join(f'- {c}' for c in concerns) if concerns else '- General quality review (no specific concerns flagged)'}

Review the extraction. Return ONLY a JSON object with fixes, drop, and summary."""

    # Use prompt caching on the system prompt block — Anthropic charges
    # 90% less for cached input tokens. The system prompt is identical
    # across all critic calls so this is a big win.
    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 1500,
        "temperature": 0.1,
        "system": [
            {
                "type": "text",
                "text": _CRITIC_SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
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
            return Critique(error="empty_response", cost_usd=cost)

        raw = text_blocks[0]["text"].strip()
        # Strip markdown fences if present.
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip()
        parsed = json.loads(raw)

        return Critique(
            fixes=parsed.get("fixes", []) or [],
            drop=bool(parsed.get("drop", False)),
            summary=str(parsed.get("summary", ""))[:500],
            cost_usd=cost,
        )
    except json.JSONDecodeError as e:
        logger.warning("critic_agent: invalid JSON in response: %s", e)
        return Critique(error=f"json_decode:{e}")
    except Exception as e:
        logger.warning("critic_agent: call failed: %s", e)
        return Critique(error=f"call_failed:{e}")


def _enumerate_concerns(risk_obj: dict) -> List[str]:
    """Build the human-readable concerns list shown to the critic."""
    concerns: List[str] = []
    risk = risk_obj.get("risk") or {}
    justification = risk_obj.get("justification") or {}
    self_assessment = justification.get("self_assessment") or {}

    score = self_assessment.get("total_score")
    confidence = self_assessment.get("confidence_level")
    if score is not None and score < 60:
        concerns.append(f"Self-reported total_score is low ({score}/100)")
    if confidence and confidence.lower() == "low":
        concerns.append("Self-reported confidence_level is 'low'")

    for f in _NARRATIVE_FIELDS:
        v = risk.get(f)
        if not v or (isinstance(v, str) and len(v.strip()) < 15):
            concerns.append(f"Field '{f}' is blank or suspiciously short")

    unknown = risk_obj.get("_tool_use_unknown_fields") or []
    if unknown:
        concerns.append(f"Primary LLM marked these fields unknown: {unknown}")

    flags = risk_obj.get("_hallucination_flags") or []
    if flags:
        concerns.append(f"Hallucination guard blanked these duplicated fields: {flags}")

    return concerns


def is_enabled() -> bool:
    return os.getenv("CRITIC_ENABLED", "false").lower() in ("1", "true", "yes")
