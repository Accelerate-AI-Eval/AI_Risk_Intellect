"""Unit tests for the 4 Phase 3 LLM tools."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# --- extract_named_entities ---------------------------------------------------

def test_extract_named_entities_finds_repeated_orgs():
    from app.llm.tools.extract_named_entities import run
    text = (
        "OpenAI announced a new safety initiative. OpenAI's CEO Sam Altman "
        "said the move was prompted by concerns from researchers. OpenAI "
        "has been criticized previously by Anthropic and Google DeepMind."
    )
    out = run(text)
    assert "entities" in out
    # OpenAI appears 3x, should be in the result
    assert any("OpenAI" in e for e in out["entities"])


def test_extract_named_entities_handles_empty():
    from app.llm.tools.extract_named_entities import run
    out = run("")
    assert out["entities"] == []


# --- lookup_owasp_id ---------------------------------------------------------

def test_lookup_owasp_id_finds_prompt_injection():
    from app.llm.tools.lookup_owasp_id import run
    out = run(["prompt", "injection", "attack"])
    matches = out.get("matches", [])
    assert any(m["id"] == "OWASP-LLM-01" for m in matches)


def test_lookup_owasp_id_empty_keywords():
    from app.llm.tools.lookup_owasp_id import run
    out = run([])
    assert out["matches"] == []


# --- search_evidence (BM25) --------------------------------------------------

def test_search_evidence_finds_relevant_sentence():
    from app.llm.tools.search_evidence import run
    source = (
        "The weather was nice today. Tesla's Autopilot system failed to "
        "detect the stationary truck and the vehicle crashed at 70 mph. "
        "Joshua Brown was the driver involved in the accident."
    )
    out = run("Tesla Autopilot truck crash", source)
    spans = out.get("spans", [])
    assert len(spans) >= 1
    # The most relevant sentence should rank first
    assert "Tesla" in spans[0]["text"] or "Autopilot" in spans[0]["text"]
    # Offsets must be valid into the source
    assert 0 <= spans[0]["start"] < spans[0]["end"] <= len(source)


def test_search_evidence_empty_inputs():
    from app.llm.tools.search_evidence import run
    assert run("", "anything")["spans"] == []
    assert run("query", "")["spans"] == []


# --- mark_field_unknown ------------------------------------------------------

def test_mark_field_unknown_acknowledges():
    from app.llm.tools.mark_field_unknown import run
    out = run("actor", "Article does not name a specific company")
    assert out["acknowledged"] is True
    assert out["field_name"] == "actor"
    assert out["reason"] == "Article does not name a specific company"


# --- Tool registry -----------------------------------------------------------

def test_registry_lists_all_4_tools():
    from app.llm.tools.registry import get_tool_specs
    specs = get_tool_specs()
    names = {s["name"] for s in specs}
    assert names == {
        "extract_named_entities",
        "lookup_owasp_id",
        "search_evidence",
        "mark_field_unknown",
    }


def test_registry_executes_tool_by_name():
    from app.llm.tools.registry import execute_tool
    result = execute_tool("mark_field_unknown",
                          {"field_name": "asset", "reason": "missing"})
    assert result["acknowledged"] is True


def test_registry_handles_unknown_tool_gracefully():
    from app.llm.tools.registry import execute_tool
    result = execute_tool("nonexistent_tool", {})
    assert "error" in result


def test_registry_handles_bad_args_gracefully():
    from app.llm.tools.registry import execute_tool
    # missing required arg
    result = execute_tool("mark_field_unknown", {})
    assert "error" in result
