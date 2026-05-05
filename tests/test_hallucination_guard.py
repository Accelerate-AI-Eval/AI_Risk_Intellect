"""Unit tests for app/quality/hallucination_guard.py"""

import sys
from pathlib import Path

# Make `app` importable when running tests directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.quality.hallucination_guard import HallucinationGuard


def _long_text(seed: str) -> str:
    """Produce a >40-char string so it passes the _MIN_LENGTH guard."""
    return seed + " " * max(0, 50 - len(seed)) + "padding text here"


def test_unique_values_pass_through():
    """First time a field value is seen, nothing should be flagged."""
    guard = HallucinationGuard()
    risk = {
        "description": _long_text("Tesla autopilot crashed killing pedestrian"),
        "attack_vector": _long_text("Driver overrelied on autonomous features"),
    }
    cleaned, flags = guard.check_and_clean(risk)
    assert flags == []
    assert cleaned["description"] == risk["description"]


def test_duplicate_value_blanked_after_threshold():
    """Same value seen 3 times → blanked on 3rd extraction."""
    guard = HallucinationGuard(duplicate_threshold=3)
    template = _long_text("The AI system is being used for critical decision-making")

    # First two extractions: not flagged yet.
    for _ in range(2):
        risk = {"description": template}
        cleaned, flags = guard.check_and_clean(risk)
        assert flags == []
        assert cleaned["description"] == template

    # Third occurrence: flagged and blanked.
    risk = {"description": template}
    cleaned, flags = guard.check_and_clean(risk)
    assert flags == ["description"]
    assert cleaned["description"] == ""


def test_short_values_not_guarded():
    """Short enum-like values like 'Unknown' should NEVER be flagged
    even if they appear thousands of times."""
    guard = HallucinationGuard(duplicate_threshold=3)
    for _ in range(10):
        risk = {"description": "Unknown"}
        cleaned, flags = guard.check_and_clean(risk)
        assert flags == []
        assert cleaned["description"] == "Unknown"


def test_case_insensitive():
    """Same content with different casing should still be detected as duplicate."""
    guard = HallucinationGuard(duplicate_threshold=2)
    template_a = _long_text("The system has been operational for several years")
    template_b = template_a.upper()

    guard.check_and_clean({"description": template_a})
    cleaned, flags = guard.check_and_clean({"description": template_b})
    assert flags == ["description"]


def test_different_fields_tracked_independently():
    """Same string in description vs attack_vector should NOT cross-contaminate."""
    guard = HallucinationGuard(duplicate_threshold=2)
    template = _long_text("Something specific about an AI failure mode")

    # Trigger threshold on description.
    guard.check_and_clean({"description": template})
    cleaned, flags = guard.check_and_clean({"description": template})
    assert "description" in flags

    # Same text used as attack_vector — first occurrence in that field, not flagged.
    cleaned, flags = guard.check_and_clean({"attack_vector": template})
    assert flags == []


def test_stats_returns_dict():
    """Stats endpoint must return a dict (used by /health/detailed)."""
    guard = HallucinationGuard()
    s = guard.stats()
    assert isinstance(s, dict)
    assert "cache_size" in s
    assert "cache_capacity" in s
    assert "duplicate_threshold" in s


def test_handles_non_dict_gracefully():
    """If risk is not a dict, return it unchanged with no flags."""
    guard = HallucinationGuard()
    cleaned, flags = guard.check_and_clean(None)  # type: ignore
    assert cleaned is None
    assert flags == []
