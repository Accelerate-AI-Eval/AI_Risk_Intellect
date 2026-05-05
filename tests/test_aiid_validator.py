"""Unit tests for AIID validator (network-free).

Tests the keyword extraction and similarity scoring logic. The actual
GraphQL call is not exercised here — that's covered by integration tests.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validators.aiid_validator import (
    _extract_keywords,
    _score_match,
    cross_reference,
    AIIDMatch,
)


def test_extract_keywords_drops_stopwords():
    risk = {
        "risk_title": "AI System Used For Critical Decisions",
        "description": "The AI risk model was used in a system that made decisions",
    }
    keywords = _extract_keywords(risk)
    # 'ai', 'system', 'risk', 'model', 'use', 'used', 'using' should be dropped
    assert "ai" not in keywords
    assert "system" not in keywords
    assert "risk" not in keywords
    # Distinctive words should be kept
    assert any("decision" in k for k in keywords)


def test_extract_keywords_caps_at_8():
    risk = {
        "risk_title": "alpha beta gamma delta epsilon zeta",
        "description": "eta theta iota kappa lambda mu nu xi omicron pi rho sigma",
    }
    keywords = _extract_keywords(risk)
    assert len(keywords) <= 8


def test_score_match_high_for_same_incident():
    """Two descriptions of the Tesla autopilot crash should score high."""
    our_risk = {
        "risk_title": "Tesla Autopilot fatal crash",
        "description": "Driver Joshua Brown died when Tesla Model S Autopilot failed to detect a truck",
    }
    their_incident = {
        "title": "Joshua Brown Tesla Autopilot fatality",
        "description": "Tesla Model S in Autopilot mode collided with a tractor-trailer killing the driver",
    }
    score = _score_match(our_risk, their_incident)
    assert score > 0.15  # Distinctive shared keywords: tesla, autopilot, brown, joshua


def test_score_match_low_for_unrelated():
    our_risk = {
        "risk_title": "Tesla Autopilot crash",
        "description": "Self-driving car killed pedestrian in Arizona",
    }
    their_incident = {
        "title": "Facebook ad targeting bias",
        "description": "Discriminatory ad delivery algorithm targeted protected classes",
    }
    score = _score_match(our_risk, their_incident)
    assert score < 0.1


def test_cross_reference_returns_match_object_when_no_keywords():
    """If we can't extract keywords, return a graceful no-match."""
    result = cross_reference({"risk_title": "", "description": ""})
    assert isinstance(result, AIIDMatch)
    assert result.matched is False
    # Either novelty_flag or an explicit error should be set
    assert result.novelty_flag or result.error is not None
