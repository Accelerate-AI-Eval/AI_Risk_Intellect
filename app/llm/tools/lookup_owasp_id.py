"""OWASP LLM Top 10 lookup tool.

Replaces the LLM's guessing about OWASP categorization with a direct
catalog lookup. Reads from `app/catalogs/owasp_llm_top10.json` (the
completed 10-entry catalog from Phase V.6) and returns matching IDs
plus their full definitions so the model has grounding to cite.
"""

from __future__ import annotations

import logging
from typing import List

logger = logging.getLogger("airisk")


TOOL_SPEC = {
    "name": "lookup_owasp_id",
    "description": (
        "Look up matching OWASP LLM Top 10 categories given keywords from "
        "the risk. Returns the full category definitions (id, name, "
        "description) for each match. Use this BEFORE assigning OWASP "
        "tags — do NOT guess OWASP IDs from memory. If no match, the "
        "risk should fall back to OWASP-LLM-GENERAL."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "keywords": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "List of keywords derived from the risk title, "
                    "description, and attack vector."
                ),
            },
        },
        "required": ["keywords"],
    },
}


def run(keywords: List[str]) -> dict:
    """Tool entry point. Returns matching OWASP categories with full definitions."""
    if not keywords:
        return {"matches": []}

    # Import here to avoid circular dependencies — schemas_helper depends on
    # the catalogs being loaded.
    from app.schemas_helper import CATALOGS, _build_owasp_keyword_index

    catalog = CATALOGS.get("owasp_llm_top10") or []
    if not catalog:
        return {"matches": [], "error": "owasp_catalog_not_loaded"}

    # Build full lookup map from keyword -> {id, name, description}
    catalog_by_id = {entry["id"]: entry for entry in catalog if entry.get("id")}
    keyword_index = _build_owasp_keyword_index()

    blob = " ".join(k.lower() for k in keywords if isinstance(k, str))

    seen_ids = set()
    matches = []
    for kw, owasp_id in keyword_index:
        if owasp_id in seen_ids:
            continue
        if kw in blob:
            entry = catalog_by_id.get(owasp_id)
            if entry:
                matches.append({
                    "id": entry["id"],
                    "name": entry["name"],
                    "description": entry["description"],
                    "matched_keyword": kw,
                })
                seen_ids.add(owasp_id)

    return {"matches": matches}
