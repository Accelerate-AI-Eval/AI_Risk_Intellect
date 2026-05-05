"""Unit tests for V.2-V.5 validators (MIT, MITRE ATLAS, NIST, OECD).

All four are local-lookup validators (no network), so the test suite
can exercise them fully.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# === Phase V.2: MIT AI Risk Repository ====================================

def test_mit_validator_matches_bias_to_subdomain_1_1():
    from app.validators.mit_validator import validate
    risk = {
        "risk_title": "Discrimination in hiring algorithm",
        "description": "The hiring tool showed gender and racial bias against women and minorities",
        "attack_vector": "Biased training data perpetuating historical discrimination",
    }
    out = validate(risk)
    assert out["matched"] is True
    # MIT subdomain 1.1 = "Unfair discrimination and misrepresentation"
    assert out["subdomain_id"] == "1.1"
    assert out["domain_id"] == "1"


def test_mit_validator_matches_prompt_injection_to_2_2():
    from app.validators.mit_validator import validate
    risk = {
        "risk_title": "Prompt injection in customer service bot",
        "description": "Attacker bypassed system prompt with malicious user input adversarial example",
        "attack_vector": "Direct prompt injection",
    }
    out = validate(risk)
    assert out["matched"] is True
    # MIT subdomain 2.2 = "AI system security vulnerabilities and attacks"
    assert out["subdomain_id"] == "2.2"


def test_mit_validator_returns_no_match_for_garbage():
    from app.validators.mit_validator import validate
    out = validate({"risk_title": "x", "description": "y"})
    assert out["matched"] is False


# === Phase V.3: MITRE ATLAS ===============================================

def test_atlas_validator_matches_prompt_injection_to_T0051():
    from app.validators.atlas_validator import validate
    risk = {
        "risk_title": "LLM prompt injection vulnerability",
        "description": "Attacker injected instructions via prompt manipulation",
        "attack_vector": "Indirect prompt injection through retrieved content",
        "primary_risk": "Technical Risks",
        "secondary_risks": "Security Risk",
    }
    out = validate(risk)
    assert out["matched"] is True
    technique_ids = [t["id"] for t in out["techniques"]]
    assert "AML.T0051" in technique_ids


def test_atlas_validator_matches_data_poisoning():
    from app.validators.atlas_validator import validate
    risk = {
        "risk_title": "Training data poisoning attack on classifier",
        "description": "Adversary inserted backdoor triggers in compromised training data",
        "attack_vector": "Data poisoning during model training",
        "primary_risk": "Technical Risks",
        "secondary_risks": "Security Risk",
    }
    out = validate(risk)
    assert out["matched"] is True
    technique_ids = [t["id"] for t in out["techniques"]]
    # Could match either AML.T0019 (Publish Poisoned Datasets) or AML.T0020 (Poison Training Data)
    assert any(t in ("AML.T0019", "AML.T0020") for t in technique_ids)


def test_atlas_validator_skips_non_security_risks():
    """Performance optimization: skip non-Technical/Security risks."""
    from app.validators.atlas_validator import validate
    risk = {
        "risk_title": "Discrimination in hiring",
        "description": "Bias in algorithm",
        "primary_risk": "Operational Risks",
        "secondary_risks": "Compliance/Regulatory Risk",
    }
    out = validate(risk)
    assert out["matched"] is False
    assert out.get("skipped") == "not_security_risk"


# === Phase V.4: NIST AI 600-1 GenAI Profile ==============================

def test_nist_validator_matches_llm_hallucination_to_CONFAB():
    from app.validators.nist_validator import validate
    risk = {
        "risk_title": "ChatGPT hallucinated court citations",
        "description": "The LLM fabricated case names that did not exist, lawyer was sanctioned",
        "attack_vector": "Overreliance on AI-generated content",
    }
    out = validate(risk)
    assert out["matched"] is True
    assert out["category_id"] == "CONFAB"


def test_nist_validator_matches_genai_prompt_injection_to_INFO_SECURITY():
    from app.validators.nist_validator import validate
    risk = {
        "risk_title": "Prompt injection in LLM-powered chatbot",
        "description": "GPT-4 based assistant was jailbroken via crafted prompts",
        "attack_vector": "Prompt injection",
    }
    out = validate(risk)
    assert out["matched"] is True
    assert out["category_id"] == "INFO_SECURITY"


def test_nist_validator_skips_non_genai_risks():
    """NIST AI 600-1 only applies to generative AI."""
    from app.validators.nist_validator import validate
    risk = {
        "risk_title": "Industrial robot crushed worker at Volkswagen plant",
        "description": "Automated assembly robot malfunction",
    }
    out = validate(risk)
    assert out["matched"] is False
    assert out.get("skipped") == "not_genai_risk"


# === Phase V.5: OECD AIM ==================================================

def test_oecd_classifies_fatal_crash_as_incident_health():
    from app.validators.oecd_validator import classify_harm
    risk = {
        "risk_title": "Tesla Autopilot fatal crash",
        "description": "Driver Joshua Brown was killed when the Tesla Model S crashed into a truck",
        "attack_vector": "Autopilot failure to detect stationary obstacle",
    }
    out = classify_harm(risk)
    assert out["matched"] is True
    assert out["type"] == "incident"
    assert out["primary_category"] == "a"  # Health & Bodily Harm


def test_oecd_classifies_potential_vulnerability_as_hazard():
    from app.validators.oecd_validator import classify_harm
    risk = {
        "risk_title": "Vulnerability in LLM inference API",
        "description": "Researchers demonstrated that the API could be exploited to leak training data",
        "attack_vector": "Membership inference attack",
        "observable_indicators": "May result in privacy violation",
    }
    out = classify_harm(risk)
    # Should classify as hazard (potential, not actual)
    assert out["type"] == "hazard"


def test_oecd_handles_empty_risk():
    from app.validators.oecd_validator import classify_harm
    out = classify_harm({})
    assert out["matched"] is False


# === Aggregator =============================================================

def test_aggregator_runs_all_validators_when_disabled():
    """When all validators are disabled (default), aggregator returns
    minimal result with no errors."""
    from app.validators.aggregator import validate_all
    out = validate_all({"risk_title": "Test", "description": "Test"})
    assert "_summary" in out
    assert "tags" in out
    assert isinstance(out["tags"], list)
