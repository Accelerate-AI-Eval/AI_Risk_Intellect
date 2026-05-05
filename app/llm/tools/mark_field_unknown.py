"""mark_field_unknown — gives the LLM a way to refuse honestly.

This is the most important of the 4 tools. Without it, the LLM
hallucinates rather than admit it doesn't know. With it, we get
explicit refusals (which downstream pipeline routes to human review)
instead of "unspecified" garbage poisoning the dataset.

The tool doesn't actually DO anything server-side — it just records
the refusal so the orchestrator (bedrock_llm) knows to mark the
extracted risk for review.
"""

from __future__ import annotations


TOOL_SPEC = {
    "name": "mark_field_unknown",
    "description": (
        "Use this when you genuinely cannot determine a field's value "
        "from the article text. DO NOT GUESS — call this tool instead. "
        "Examples: the article doesn't mention an Actor, the harm is "
        "not described, the timing is unclear. The pipeline will route "
        "the resulting risk to human review."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "field_name": {
                "type": "string",
                "description": (
                    "Which field cannot be determined. One of: actor, "
                    "asset, capability, harm, attack_vector, intent, "
                    "timing, observable_indicators, evidence_sources, "
                    "sector, industry."
                ),
            },
            "reason": {
                "type": "string",
                "description": (
                    "Brief explanation of why the field cannot be "
                    "determined from the source text."
                ),
            },
        },
        "required": ["field_name", "reason"],
    },
}


def run(field_name: str, reason: str) -> dict:
    """Tool entry point. Returns a confirmation the orchestrator can read.

    The bedrock_llm orchestrator collects all `mark_field_unknown` calls
    made during a single extraction and uses them to:
      1. Mark the listed fields as null in the final output
      2. Route the risk to human review (review_status = pending_review)
      3. Log the refusal reasons for prompt-improvement analysis
    """
    return {
        "acknowledged": True,
        "field_name": field_name,
        "reason": reason,
    }
