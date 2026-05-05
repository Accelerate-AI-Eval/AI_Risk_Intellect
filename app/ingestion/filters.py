# app/filters.py
import re
from typing import Tuple, List, Optional


class SkipIngest(Exception):
    """Raise to signal a non-fatal skip (404, not AI-related, too small, etc.)."""
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# ---------- Soft 404 / empty-content detection ----------

_SOFT_404_PAT = re.compile(r"(404|not\s+found|page\s+not\s+found|page\s+removed|gone|error\s+404)", re.I)

def looks_like_soft_404(
    html: str,
    status: int,
    extracted_text: Optional[str] = None,
    min_text_bytes: int = 500,
) -> bool:
    """Detect real and 'soft' 404s or nav-only pages."""
    if status in (404, 410, 451):
        return True
    if html and _SOFT_404_PAT.search((html[:2000] or "")):
        return True
    if extracted_text is not None and len(extracted_text.strip()) < min_text_bytes:
        return True
    return False


# ---------- Fast AI-topic classifier (regex keywords; no LLM) ----------

AI_INCLUDE = [
    r"\b(ai|artificial intelligence)\b",
    r"\b(llm|large language model|language model)\b",
    r"\b(machine learning|ml|deep learning|neural network)\b",
    r"\b(embedding|token|inference|fine[- ]?tuning|rlhf|safety|alignment)\b",
    r"\b(prompt|prompt injection|jailbreak|hallucination|red teaming)\b",
    r"\b(model weights?|training data|dataset|inference api)\b",
    r"\b(privacy|pii|data leakage|governance|compliance) in (ai|ml)\b",
]

AI_EXCLUDE = [
    r"\b(sports|football|basketball|baseball|soccer|golf|tennis)\b",
    r"\b(recipes?|cooking|travel|tourism|celebrity|fashion|beauty)\b",
    r"\b(stock photos?|coupon|promo|giveaway)\b",
]

def _hit_count(text: str, patterns: List[str]) -> int:
    low = (text or "").lower()
    return sum(1 for p in patterns if re.search(p, low))

def classify_ai_related(
    text: str, title: str = "", url: str = "", include_threshold: int = 2
) -> Tuple[bool, dict]:
    """Simple deterministic filter; returns (is_ai_related, details)."""
    blob = " ".join([title or "", url or "", text or ""]).strip()
    inc = _hit_count(blob, AI_INCLUDE)
    exc = _hit_count(blob, AI_EXCLUDE)
    decision = (inc - exc) >= include_threshold
    return decision, {"include_hits": inc, "exclude_hits": exc, "threshold": include_threshold}
