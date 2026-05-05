"""Anti-hallucination guard.

Detects template / boilerplate hallucinations by tracking a rolling cache
of recently-seen field hashes. When the LLM produces the SAME rationale
verbatim across many extractions (a strong signal of hallucination —
real risks have unique narratives), we blank the field and flag the risk
for human review.

Background — the production dataset (data/risks-20260412-004617.xlsx)
contained the same severity rationale verbatim across multiple rows:

  "The AI system is being used for critical decision-making processes,
  which increases its potential for error and harm."

That sentence appeared identically across rows 4, 5, 6, 13 of the
sample sheet — articles that ranged from Kubernetes scaling to
language modeling. This guard catches that pattern.

Zero LLM cost — pure in-memory hashing.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections import OrderedDict
from typing import Iterable

logger = logging.getLogger("airisk")

# Fields that carry narrative reasoning and should be unique per extraction.
# Short structural fields (intent="Malicious", primary_risk="Technical Risks")
# are intentionally excluded — those ARE expected to repeat.
_GUARDED_FIELDS = (
    "description",
    "attack_vector",
    "observable_indicators",
    "data_to_identify_risk",
    "evidence_sources",
)

# How many recent extractions to keep in the rolling cache.
_CACHE_SIZE = 200

# How many duplicates of the same field value before we blank it.
# Threshold of 3 was picked from production observation: legitimate enum-like
# values plateau at 1-2 repeats; template hallucinations explode past 3.
_DUPLICATE_THRESHOLD = 3

# Minimum field length to bother hashing. Short values like "Unknown" are
# legitimate enum-ish and should not trigger the guard.
_MIN_LENGTH = 40


class HallucinationGuard:
    """Thread-safe rolling-cache duplicate detector for narrative fields."""

    def __init__(
        self,
        cache_size: int = _CACHE_SIZE,
        duplicate_threshold: int = _DUPLICATE_THRESHOLD,
        min_length: int = _MIN_LENGTH,
        guarded_fields: Iterable[str] = _GUARDED_FIELDS,
    ):
        self._cache_size = cache_size
        self._threshold = duplicate_threshold
        self._min_length = min_length
        self._guarded_fields = tuple(guarded_fields)
        # OrderedDict gives us O(1) insertion + O(1) eviction of oldest entry.
        # Maps (field_name, hash) -> count.
        self._counts: OrderedDict[tuple[str, str], int] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def _hash(value: str) -> str:
        # SHA-1 truncated to 16 chars: collision-resistant enough for a 200-entry cache.
        return hashlib.sha1(value.strip().lower().encode("utf-8")).hexdigest()[:16]

    def _record(self, field: str, value: str) -> int:
        """Record an observation and return the new count for that field+value."""
        h = self._hash(value)
        key = (field, h)
        with self._lock:
            count = self._counts.get(key, 0) + 1
            self._counts[key] = count
            self._counts.move_to_end(key)
            # Evict oldest if over capacity.
            while len(self._counts) > self._cache_size:
                self._counts.popitem(last=False)
        return count

    def check_and_clean(self, risk: dict) -> tuple[dict, list[str]]:
        """Inspect the `risk` dict, blank any duplicated narrative fields,
        and return (cleaned_risk, list_of_flagged_field_names).

        The caller (job_worker) should route any risk with flagged fields
        to human review.
        """
        if not isinstance(risk, dict):
            return risk, []

        flagged: list[str] = []
        for field in self._guarded_fields:
            value = risk.get(field)
            if not isinstance(value, str):
                continue
            stripped = value.strip()
            if len(stripped) < self._min_length:
                continue
            count = self._record(field, stripped)
            if count >= self._threshold:
                logger.warning(
                    "🚨 HALLUCINATION_GUARD: field=%s appeared %d times in last %d extractions; blanking",
                    field, count, self._cache_size,
                )
                # Blank the field so downstream taxonomy / OWASP tagging isn't
                # poisoned by the duplicate value.
                risk[field] = ""
                flagged.append(field)

        return risk, flagged

    def stats(self) -> dict:
        """Return diagnostic counts for the /health/detailed endpoint."""
        with self._lock:
            return {
                "cache_size": len(self._counts),
                "cache_capacity": self._cache_size,
                "duplicate_threshold": self._threshold,
                "duplicates_observed": sum(
                    1 for c in self._counts.values() if c >= self._threshold
                ),
            }


# Module-level singleton — shared across worker invocations within a process.
_guard: HallucinationGuard | None = None


def get_guard() -> HallucinationGuard:
    global _guard
    if _guard is None:
        _guard = HallucinationGuard()
    return _guard
