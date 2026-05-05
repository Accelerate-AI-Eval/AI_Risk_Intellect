"""
feedback_utils.py
-----------------
Utilities for the human-in-the-loop feedback pipeline.

Key responsibilities:
  1. Decide whether a Risk needs human review.
  2. Anonymize Risk + RiskReview data before writing a FeedbackSample.
  3. Assign quality tiers (gold / silver / bronze) to FeedbackSamples.
  4. Build few-shot prompt blocks from in-use gold samples.

Privacy rule: FeedbackSample MUST NEVER contain URLs, article IDs,
or any field that can be traced back to a source record or session.
"""

import json
import re
import logging
from typing import Optional

logger = logging.getLogger("airisk")

# ---------------------------------------------------------------------------
# Review routing thresholds
# ---------------------------------------------------------------------------

REVIEW_SCORE_THRESHOLD = 60       # risks with total_accuracy_score below this go to human queue
REVIEW_CONFIDENCE_FLAGS = {"low"}  # model_confidence_level values that trigger review
SNIPPET_CHARS = 600               # max characters to store per feedback snippet


# ---------------------------------------------------------------------------
# 1. Review gate
# ---------------------------------------------------------------------------

def needs_human_review(risk) -> bool:
    """Return True if this Risk should be routed to the human review queue."""
    if risk.total_accuracy_score is None:
        return True
    if risk.total_accuracy_score < REVIEW_SCORE_THRESHOLD:
        return True
    if risk.model_confidence_level in REVIEW_CONFIDENCE_FLAGS:
        return True
    return False


# ---------------------------------------------------------------------------
# 2. Anonymization helpers
# ---------------------------------------------------------------------------

_URL_PATTERN = re.compile(
    r"https?://[^\s\"'<>]+"
    r"|www\.[a-zA-Z0-9\-]+\.[a-z]{2,}(?:/[^\s\"'<>]*)?",
    re.IGNORECASE,
)


def _scrub_urls(text: str) -> str:
    return _URL_PATTERN.sub("[URL]", text)


def _truncate_snippet(text: str, max_chars: int = SNIPPET_CHARS) -> str:
    """Keep the snippet short to limit exposure of source content."""
    if not text:
        return ""
    return text[:max_chars].strip()


def _infer_domain(risk) -> Optional[str]:
    """Best-effort domain label from the risk record (no source lookup)."""
    if risk.domains:
        # domains may be comma-separated; take the first
        parts = str(risk.domains).split(",")
        return parts[0].strip() if parts else None
    if risk.primary_risk:
        return str(risk.primary_risk).strip()
    return None


def _classify_correction(risk, review) -> Optional[str]:
    """
    Infer what kind of correction was made, based on which fields changed.
    Returns a string label used for bias/pattern analysis.
    """
    if review.correction_type:
        return review.correction_type

    if review.verdict == "rejected":
        return "hallucination"

    changed = []
    if review.corrected_primary_risk and review.corrected_primary_risk != risk.primary_risk:
        changed.append("primary_risk")
    if review.corrected_domains and review.corrected_domains != risk.domains:
        changed.append("domains")
    if review.corrected_description:
        changed.append("description")

    if not changed:
        return None
    if "primary_risk" in changed or "domains" in changed:
        return "misclassification"
    return "incomplete"


def _build_verified_output(risk, review) -> dict:
    """Merge the original LLM output with reviewer corrections."""
    original = {
        "risk_title":       risk.risk_title,
        "domains":          risk.domains,
        "description":      risk.description,
        "attack_vector":    risk.attack_vector,
        "primary_risk":     risk.primary_risk,
        "secondary_risks":  risk.secondary_risks,
        "sector":           risk.sector,
        "industry":         risk.industry,
        "intent":           risk.intent,
        "timing":           risk.timing,
    }

    if review.verdict == "approved":
        return original

    # Apply corrections
    corrected = dict(original)
    if review.corrected_risk_title:
        corrected["risk_title"] = review.corrected_risk_title
    if review.corrected_primary_risk:
        corrected["primary_risk"] = review.corrected_primary_risk
    if review.corrected_secondary_risks is not None:
        corrected["secondary_risks"] = review.corrected_secondary_risks
    if review.corrected_domains is not None:
        corrected["domains"] = review.corrected_domains
    if review.corrected_description:
        corrected["description"] = review.corrected_description

    return corrected


# ---------------------------------------------------------------------------
# 3. Anonymize for FeedbackSample
# ---------------------------------------------------------------------------

def anonymize_for_feedback(risk, review) -> dict:
    """
    Produce a dict suitable for creating a FeedbackSample.

    Strips all source-identifying information. The returned dict has
    NO article_id, NO URL, NO risk_id — deliberately.
    """
    # Build a context snippet from the risk description (not the raw article)
    raw_snippet = risk.description or ""
    if risk.observable_indicators:
        raw_snippet += " " + risk.observable_indicators
    if risk.attack_vector:
        raw_snippet += " " + risk.attack_vector

    clean_snippet = _scrub_urls(_truncate_snippet(raw_snippet))

    llm_output = {
        "risk_title":      risk.risk_title,
        "domains":         risk.domains,
        "primary_risk":    risk.primary_risk,
        "secondary_risks": risk.secondary_risks,
        "description":     risk.description,
        "intent":          risk.intent,
        "timing":          risk.timing,
        "sector":          risk.sector,
        "industry":        risk.industry,
    }

    return {
        "source_text_snippet": clean_snippet,
        "source_domain":       _infer_domain(risk),
        "llm_output_json":     llm_output,
        "llm_model_name":      risk.model_name,
        "llm_score":           risk.total_accuracy_score,
        "verified_output_json": _build_verified_output(risk, review),
        "verdict":             review.verdict,
        "correction_type":     _classify_correction(risk, review),
    }


# ---------------------------------------------------------------------------
# 4. Quality tier assignment
# ---------------------------------------------------------------------------

QUALITY_GATES = {
    "gold": {
        "min_llm_score":  70,
        "verdicts":       {"approved"},
        "min_snippet_len": 80,
    },
    "silver": {
        "min_llm_score":  50,
        "verdicts":       {"corrected"},
        "min_snippet_len": 50,
    },
}


def assign_quality_tier(sample) -> str:
    """
    Assign gold / silver / bronze to a FeedbackSample.
    Bronze = stored but NOT used in prompting without manual curation.
    """
    snippet_len = len(sample.source_text_snippet or "")
    score       = sample.llm_score or 0
    verdict     = sample.verdict or ""

    if (
        verdict in QUALITY_GATES["gold"]["verdicts"]
        and score >= QUALITY_GATES["gold"]["min_llm_score"]
        and snippet_len >= QUALITY_GATES["gold"]["min_snippet_len"]
    ):
        return "gold"

    if (
        verdict in QUALITY_GATES["silver"]["verdicts"]
        and score >= QUALITY_GATES["silver"]["min_llm_score"]
        and snippet_len >= QUALITY_GATES["silver"]["min_snippet_len"]
    ):
        return "silver"

    return "bronze"


# ---------------------------------------------------------------------------
# 5. Few-shot example builder (for prompt augmentation)
# ---------------------------------------------------------------------------

def format_few_shot_block(samples: list) -> str:
    """
    Format a list of FeedbackSample objects into a prompt block.
    Called by extract_utils when building the augmented prompt.
    """
    if not samples:
        return ""

    lines = ["## Verified Extraction Examples\n"]
    for i, s in enumerate(samples, 1):
        lines.append(f"### Example {i}")
        lines.append(f"Context: {s.source_text_snippet}")
        lines.append("Expected output:")
        lines.append("```json")
        lines.append(json.dumps(s.verified_output_json, indent=2))
        lines.append("```\n")

    return "\n".join(lines)
