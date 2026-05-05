"""Unit tests for app/agents/coverage_planner.py.

DB query path uses a stub session; LLM call is not exercised.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.coverage_planner import (
    _under_represented,
    _DOMAIN_TARGET_PCT,
    plan_cycle,
    CoveragePlan,
)


def test_under_represented_when_distribution_is_skewed():
    # Heavily skewed distribution like the production data — domain 7 dominates.
    distribution = {
        "7. AI System Safety, Failures, & Limitations": 2000,
        "1. Discrimination & Toxicity": 50,
        "6. Socioeconomic & Environmental": 5,
    }
    under = _under_represented(distribution, threshold_pct=5.0)
    # Domains 1-5 (except 7) should be flagged as under-represented.
    assert "6. Socioeconomic & Environmental" in under
    assert "1. Discrimination & Toxicity" in under
    # Domain 7 is OVER-represented, not under.
    assert "7. AI System Safety, Failures, & Limitations" not in under


def test_under_represented_when_balanced():
    """When all 7 domains have ~equal counts, none is under-represented."""
    distribution = {name: 100 for name in _DOMAIN_TARGET_PCT}
    under = _under_represented(distribution, threshold_pct=5.0)
    assert under == []


def test_under_represented_when_empty():
    """Empty DB → all 7 domains count as under-represented."""
    under = _under_represented({}, threshold_pct=5.0)
    assert len(under) == 7


def test_plan_cycle_with_no_sources_returns_empty():
    plan = plan_cycle([], cap=5)
    assert plan.prioritized_sources == []


def test_plan_cycle_falls_back_when_balanced(monkeypatch):
    """When distribution is balanced, no LLM call needed.

    Pass a fake db_session to skip the SessionLocal import path and
    monkeypatch _get_domain_distribution so the result is balanced.
    """
    sources = ["src_a", "src_b", "src_c"]

    from app.agents import coverage_planner as cp
    monkeypatch.setattr(cp, "_get_domain_distribution",
                         lambda db, days=7: {name: 100 for name in cp._DOMAIN_TARGET_PCT})

    # Pass a non-None db_session so plan_cycle skips the SessionLocal import.
    class FakeSession:
        def close(self):
            pass

    plan = cp.plan_cycle(sources, cap=2, db_session=FakeSession())
    assert plan.prioritized_sources == ["src_a", "src_b"]
    assert plan.rationale == "distribution_balanced"
    assert plan.used_llm is False
