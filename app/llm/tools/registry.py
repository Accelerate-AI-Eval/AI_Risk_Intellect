"""Tool registry — central dispatch for the 4 extraction tools.

Used by `bedrock_llm.py` when handling `tool_use` content blocks
returned by Claude. Maps tool names to their `run()` implementations
and exposes the tool specs (Anthropic input_schema format).
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List

from . import (
    extract_named_entities,
    lookup_owasp_id,
    search_evidence,
    mark_field_unknown,
)

logger = logging.getLogger("airisk")


# Map tool name -> (spec, runner). Order in TOOL_SPECS matters for the API
# call — Claude prefers earlier-listed tools when ambiguous.
_TOOLS: Dict[str, Dict[str, Any]] = {
    "extract_named_entities": {
        "spec": extract_named_entities.TOOL_SPEC,
        "run": extract_named_entities.run,
    },
    "lookup_owasp_id": {
        "spec": lookup_owasp_id.TOOL_SPEC,
        "run": lookup_owasp_id.run,
    },
    "search_evidence": {
        "spec": search_evidence.TOOL_SPEC,
        "run": search_evidence.run,
    },
    "mark_field_unknown": {
        "spec": mark_field_unknown.TOOL_SPEC,
        "run": mark_field_unknown.run,
    },
}


def get_tool_specs() -> List[Dict[str, Any]]:
    """Return all tool specs as a list, suitable for the Anthropic API
    `tools` parameter."""
    return [t["spec"] for t in _TOOLS.values()]


def execute_tool(tool_name: str, tool_input: dict) -> dict:
    """Execute a tool by name with the given input.

    Returns a dict that will be sent back to Claude as the tool_result.
    Never raises — errors are returned in the result dict so the model
    can react and continue.
    """
    tool = _TOOLS.get(tool_name)
    if tool is None:
        logger.warning("registry: unknown tool %r requested", tool_name)
        return {"error": f"unknown_tool:{tool_name}"}

    runner: Callable = tool["run"]
    try:
        return runner(**tool_input)
    except TypeError as e:
        logger.warning("registry: bad arguments to %s: %s", tool_name, e)
        return {"error": f"bad_arguments:{e}"}
    except Exception as e:
        logger.exception("registry: tool %s failed", tool_name)
        return {"error": f"execution_failed:{e}"}
