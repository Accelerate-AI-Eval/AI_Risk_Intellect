"""Unit tests for OWASP catalog completion + map_to_catalogs.

Verifies that the expanded OWASP_LLM catalog (10 entries with rich keyword
lists) dramatically reduces the rate of OWASP-LLM-GENERAL fallback that
plagued the production dataset (59% of OWASP tags were GENERAL).
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_owasp_catalog_has_all_10_entries():
    """The dormant catalog file should now have all 10 OWASP LLM Top 10 items."""
    p = Path(__file__).resolve().parents[1] / "app" / "catalogs" / "owasp_llm_top10.json"
    catalog = json.loads(p.read_text())
    assert len(catalog) == 10
    expected_ids = {f"OWASP-LLM-{i:02d}" for i in range(1, 11)}
    actual_ids = {item["id"] for item in catalog}
    assert actual_ids == expected_ids


def test_every_catalog_entry_has_keywords():
    """Each OWASP item must have a non-empty keywords list for matching."""
    p = Path(__file__).resolve().parents[1] / "app" / "catalogs" / "owasp_llm_top10.json"
    catalog = json.loads(p.read_text())
    for item in catalog:
        assert "keywords" in item, f"{item['id']} missing keywords"
        assert isinstance(item["keywords"], list), f"{item['id']} keywords not a list"
        assert len(item["keywords"]) > 0, f"{item['id']} keywords empty"


def test_map_to_catalogs_finds_prompt_injection():
    """A risk about prompt injection should map to OWASP-LLM-01, not GENERAL."""
    from app.schemas_helper import map_to_catalogs
    risk = {
        "risk_title": "Prompt injection attack on customer service bot",
        "description": "Attacker bypassed system prompt with malicious user input",
        "attack_vector": "Direct prompt injection",
    }
    tags = map_to_catalogs(risk)
    tag_names = {t["name"] for t in tags}
    assert "OWASP-LLM-01" in tag_names
    assert "OWASP-LLM-GENERAL" not in tag_names


def test_map_to_catalogs_finds_misinformation_for_hallucination():
    """A risk about hallucination should map to OWASP-LLM-09 (Misinformation)."""
    from app.schemas_helper import map_to_catalogs
    risk = {
        "risk_title": "LLM hallucinated court citations",
        "description": "Lawyer cited fabricated cases produced by ChatGPT",
        "attack_vector": "Overreliance on AI-generated content",
    }
    tags = map_to_catalogs(risk)
    tag_names = {t["name"] for t in tags}
    assert "OWASP-LLM-09" in tag_names


def test_map_to_catalogs_general_fallback_only_when_truly_no_match():
    """GENERAL fallback should only fire when no keyword matches at all."""
    from app.schemas_helper import map_to_catalogs
    risk = {
        "risk_title": "Quantum computing breakthrough",
        "description": "Researchers achieve new milestone in superconductor design",
        "attack_vector": "",
    }
    tags = map_to_catalogs(risk)
    tag_names = {t["name"] for t in tags}
    assert "OWASP-LLM-GENERAL" in tag_names


def test_map_to_catalogs_finds_data_poisoning():
    """Data poisoning should map to OWASP-LLM-04, which was missing in old catalog."""
    from app.schemas_helper import map_to_catalogs
    risk = {
        "risk_title": "Training data poisoning attack",
        "description": "Adversary inserted backdoor triggers in fine-tuning dataset",
        "attack_vector": "Data poisoning during fine-tuning",
    }
    tags = map_to_catalogs(risk)
    tag_names = {t["name"] for t in tags}
    assert "OWASP-LLM-04" in tag_names
