"""Unit tests for the triage agent's deterministic pre-check.

The LLM call path is not unit-tested here (would require Bedrock mocking);
we focus on the cheap regex pre-check that handles ~50-60% of cases for free.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.triage_agent import _deterministic_precheck, triage


def test_obvious_ai_content_processed_for_free():
    """Strong AI signal + no off-topic → process without LLM call."""
    title = "GPT-4 hallucination causes legal sanctions for AI-using lawyer"
    text = "An LLM used by a law firm fabricated case citations. The machine learning model produced false legal authorities."
    decision = _deterministic_precheck(title, text, "https://news.example/llm-lawyer")
    assert decision is not None
    assert decision.verdict == "process"
    assert decision.used_llm is False
    assert decision.cost_usd == 0.0


def test_obvious_devops_skipped_for_free():
    """Strong off-topic signal + no AI → skip without LLM call."""
    title = "Scaling Kubernetes to 2500 nodes"
    text = "We migrated our Docker swarm cluster using Terraform for cloud migration. The infrastructure was rebuilt."
    decision = _deterministic_precheck(title, text, "https://blog.example/k8s-scale")
    assert decision is not None
    assert decision.verdict == "skip"
    assert decision.used_llm is False


def test_no_signal_at_all_skipped():
    """Real article text with no AI mentions → skip."""
    title = "City council approves new park budget"
    text = (
        "The city council voted unanimously last night to approve a new "
        "budget allocation for park improvements across the metropolitan area. "
        "The funds will support playground renovations and tree planting."
    )
    decision = _deterministic_precheck(title, text, "https://localnews.example/park")
    assert decision is not None
    assert decision.verdict == "skip"


def test_ambiguous_returns_none():
    """1-2 AI mentions in otherwise neutral content → defer to LLM."""
    title = "Tech company announces quarterly results"
    text = "The tech company reported revenue growth driven partly by AI products."
    decision = _deterministic_precheck(title, text, "https://finance.example/q3")
    assert decision is None  # Defer to LLM


def test_triage_function_returns_decision():
    """End-to-end triage call returns a TriageDecision."""
    decision = triage(
        title="Tesla autopilot crashes — 3 deaths reported",
        text="The Tesla autonomous vehicle system failed to detect a stopped vehicle. The AI driver-assist made an unsafe lane change.",
        url="https://example.com/news",
    )
    assert decision.verdict in ("process", "skip")
    assert 0.0 <= decision.confidence <= 1.0
