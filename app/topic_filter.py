# app/topic_filter.py
import re

# Key AI-risk-relevant terms and patterns
AI_RISK_KEYWORDS = [
    "ai risk", "artificial intelligence risk", "llm risk", "ai governance",
    "ai safety", "alignment", "responsible ai", "ai ethics", "ai regulation",
    "model misuse", "prompt injection", "data poisoning", "privacy leakage",
    "adversarial attack", "red teaming", "model security", "safety testing",
    "responsible deployment", "ai assurance", "mitre atlas", "nist ai rmf",
    "owasp llm", "ai compliance", "ai oversight", "ai risk management",
    "ai safety research", "ai trust", "responsible model", "ai transparency",
    "governance framework", "frontier model", "open-weight llm", "ai incident",
    "model evaluation", "risk mitigation", "ai red teaming", "model governance"
]

# Compile regex once for speed
AI_RISK_PAT = re.compile("|".join(re.escape(k) for k in AI_RISK_KEYWORDS), re.IGNORECASE)

def looks_like_ai_risk_article(text: str, title: str = "") -> bool:
    """
    Returns True if article text/title looks related to AI risk, safety, or governance.
    """
    if not text:
        return False
    haystack = (title + " " + text[:2000]).lower()
    return bool(AI_RISK_PAT.search(haystack))
