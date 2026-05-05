"""Unit tests for app/agents/router_agent.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.router_agent import (
    _domain_lookup,
    _keyword_lookup,
    get_specialist_prompt,
    route,
    _SPECIALIST_FILES,
)


# --- Domain-based routing (free) ---------------------------------------------

def test_domain_lookup_routes_arxiv_to_research():
    assert _domain_lookup("https://arxiv.org/abs/2510.01427") == "research_paper"


def test_domain_lookup_routes_nist_to_policy():
    assert _domain_lookup("https://www.nist.gov/itl/ai-risk-management-framework") == "policy_document"


def test_domain_lookup_routes_cve_to_vulnerability():
    assert _domain_lookup("https://nvd.nist.gov/vuln/detail/CVE-2026-12345") == "vulnerability_advisory"


def test_domain_lookup_returns_none_for_unknown():
    assert _domain_lookup("https://nytimes.com/some-article") is None


# --- Keyword-based routing (free) --------------------------------------------

def test_keyword_lookup_finds_cve_pattern():
    assert _keyword_lookup("CVE-2026-12345 in LangChain", "patch available") == "vulnerability_advisory"


def test_keyword_lookup_routes_bias_articles():
    title = "Algorithmic discrimination in hiring"
    snippet = "The bias in the hiring algorithm caused disparate impact on protected classes"
    assert _keyword_lookup(title, snippet) == "bias_fairness"


def test_keyword_lookup_returns_none_for_general_news():
    assert _keyword_lookup("New AI startup raises funding", "Series B led by VCs") is None


# --- Specialist prompt loading -----------------------------------------------

def test_all_5_specialist_prompts_exist_on_disk():
    """Phase 5 requires all 5 specialist prompt files to exist."""
    for specialist in _SPECIALIST_FILES:
        prompt = get_specialist_prompt(specialist)
        assert prompt is not None, f"Specialist prompt missing: {specialist}"
        assert len(prompt) > 200, f"Specialist prompt too short: {specialist}"


def test_get_specialist_prompt_default_returns_none():
    assert get_specialist_prompt("default") is None


def test_get_specialist_prompt_unknown_returns_none():
    assert get_specialist_prompt("nonexistent_specialist") is None


# --- End-to-end route() ------------------------------------------------------

def test_route_uses_domain_when_obvious():
    decision = route(
        title="Some paper title",
        text="Abstract here",
        url="https://arxiv.org/abs/2510.01427",
    )
    assert decision.specialist == "research_paper"
    assert decision.used_llm is False
    assert decision.cost_usd == 0.0
