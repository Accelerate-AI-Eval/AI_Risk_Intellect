"""Unit tests for the taxonomy normalizer in app/llm/repair.py.

Validates that free-text variants observed in production data
(data/risks-20260412-004617.xlsx) collapse to canonical enum values.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.llm.repair import (
    _fingerprint,
    _normalize_taxonomy_value,
    _RISK_TYPE_CANONICAL,
)


def test_fingerprint_strips_punctuation_and_case():
    assert _fingerprint("Algorithmic Bias") == "algorithmicbias"
    assert _fingerprint("algorithmic-bias") == "algorithmicbias"
    assert _fingerprint("ALGORITHMIC_BIAS") == "algorithmicbias"
    assert _fingerprint("Bias and Discrimination") == "biasanddiscrimination"


def test_canonical_collapse_for_bias_variants():
    """The 3 production variants of "algorithmic bias" should collapse."""
    assert _normalize_taxonomy_value("Algorithmic Bias", _RISK_TYPE_CANONICAL) == "Algorithmic Bias"
    assert _normalize_taxonomy_value("Algorithmic bias", _RISK_TYPE_CANONICAL) == "Algorithmic Bias"
    assert _normalize_taxonomy_value("Bias and Discrimination", _RISK_TYPE_CANONICAL) == "Algorithmic Bias"


def test_canonical_collapse_for_technical_performance_variants():
    """455 rows used 'Technical/Performance Risk', 35 used 'Technical Performance Risk'."""
    assert _normalize_taxonomy_value(
        "Technical/Performance Risk", _RISK_TYPE_CANONICAL
    ) == "Technical/Performance Risk"
    assert _normalize_taxonomy_value(
        "Technical Performance Risk", _RISK_TYPE_CANONICAL
    ) == "Technical/Performance Risk"


def test_unknown_value_returned_unchanged():
    """If we don't have a mapping, return the original (don't drop data)."""
    novel = "Some Brand New Risk Category Never Seen Before"
    assert _normalize_taxonomy_value(novel, _RISK_TYPE_CANONICAL) == novel


def test_handles_empty_and_none():
    assert _normalize_taxonomy_value("", _RISK_TYPE_CANONICAL) == ""
    assert _normalize_taxonomy_value(None, _RISK_TYPE_CANONICAL) is None  # type: ignore
