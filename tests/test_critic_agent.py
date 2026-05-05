"""Unit tests for app/agents/critic_agent.py.

LLM call path is not exercised here (would require Bedrock mocking); we
focus on the trigger heuristic and the fix-application logic.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.critic_agent import Critique, should_critique


def test_should_critique_when_score_low():
    assert should_critique({"description": "x" * 50}, score=40, confidence="high",
                           hallucination_flags=[], unknown_fields=[])


def test_should_critique_when_confidence_low():
    assert should_critique({"description": "x" * 50}, score=80, confidence="low",
                           hallucination_flags=[], unknown_fields=[])


def test_should_critique_when_hallucination_flagged():
    assert should_critique({"description": "x" * 50}, score=80, confidence="high",
                           hallucination_flags=["description"], unknown_fields=[])


def test_should_critique_when_tool_use_unknown_set():
    assert should_critique({"description": "x" * 50}, score=80, confidence="high",
                           hallucination_flags=[], unknown_fields=["actor"])


def test_should_critique_when_blank_narrative_field():
    risk = {"description": "x" * 50, "attack_vector": "  "}  # blank
    assert should_critique(risk, score=80, confidence="high",
                           hallucination_flags=[], unknown_fields=[])


def test_should_not_critique_when_all_good():
    risk = {
        "description": "A long enough description value",
        "attack_vector": "Specific attack vector text",
        "observable_indicators": "Specific observable indicators",
        "evidence_sources": "Specific evidence sources here",
    }
    assert not should_critique(risk, score=80, confidence="high",
                                hallucination_flags=[], unknown_fields=[])


def test_critique_applied_to_changes_field():
    critique = Critique(fixes=[
        {
            "field": "actor",
            "current_value": "unspecified",
            "suggested_value": "OpenAI",
            "evidence_span": "OpenAI announced a new safety policy",
            "reason": "Article explicitly names OpenAI",
        }
    ])
    risk = {"actor": "unspecified", "description": "intact"}
    out, changed = critique.applied_to(risk)
    assert out["actor"] == "OpenAI"
    assert "actor" in changed
    assert out["description"] == "intact"  # other fields untouched


def test_critique_skips_fix_without_evidence():
    """Defensive: don't apply suggestions that lack evidence."""
    critique = Critique(fixes=[
        {
            "field": "actor",
            "current_value": "unspecified",
            "suggested_value": "Made up name",
            "evidence_span": None,
            "reason": "Just a guess",
        }
    ])
    risk = {"actor": "unspecified"}
    out, changed = critique.applied_to(risk)
    assert out["actor"] == "unspecified"
    assert changed == []


def test_critique_drop_returns_unmodified():
    critique = Critique(drop=True, fixes=[
        {"field": "actor", "suggested_value": "X", "evidence_span": "x"},
    ])
    risk = {"actor": "unspecified"}
    out, changed = critique.applied_to(risk)
    assert out["actor"] == "unspecified"
    assert changed == []
