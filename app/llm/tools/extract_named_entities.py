"""Named-entity extraction tool — gives the LLM real Actor candidates.

The production data showed 24/46 sample rows with `Actor=unspecified` —
the LLM was guessing because it had no entity-extraction grounding.
This tool exposes a deterministic NER routine the model can call.

Two implementations, picked at runtime:
  1. spaCy if available — best quality, ~150ms/call
  2. Lightweight regex fallback — no extra dep, decent recall

Returns proper-noun phrases that look like organizations or people,
filtered by minimum length and frequency to drop noise.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from typing import List

logger = logging.getLogger("airisk")


# Tool definition for the Anthropic Messages API tool-use block.
TOOL_SPEC = {
    "name": "extract_named_entities",
    "description": (
        "Extract named entities (organizations, people, products) from "
        "the article text. Returns up to 10 entity candidates. Use this "
        "when you need to fill the Actor or Asset field — do NOT invent "
        "names. If the tool returns an empty list, mark the field "
        "unknown via mark_field_unknown."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The article text to extract entities from.",
            },
        },
        "required": ["text"],
    },
}


# Common single words that look capitalized but are not entities.
_NOISE = {
    "The", "A", "An", "I", "We", "You", "They", "He", "She", "It",
    "This", "That", "These", "Those", "On", "In", "By", "For", "To",
    "From", "With", "And", "Or", "But", "If", "Then", "While", "When",
    "After", "Before", "During", "Article", "Title", "URL", "Source",
    "Page", "Read", "Click", "Share", "Subscribe", "Comment",
    "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December",
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
    "Saturday", "Sunday",
}


def _spacy_extract(text: str, limit: int = 10) -> List[str]:
    """Use spaCy NER if installed."""
    import spacy  # type: ignore

    nlp = _get_spacy_nlp()
    if nlp is None:
        raise RuntimeError("spacy model not loaded")

    doc = nlp(text[:5000])  # Cap input length for speed
    seen, out = set(), []
    # ORG, PERSON, PRODUCT are most useful for Actor/Asset fields
    for ent in doc.ents:
        if ent.label_ not in ("ORG", "PERSON", "PRODUCT", "GPE", "FAC"):
            continue
        normalized = ent.text.strip()
        if len(normalized) < 2 or normalized in _NOISE:
            continue
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(normalized)
        if len(out) >= limit:
            break
    return out


_spacy_nlp = None


def _get_spacy_nlp():
    """Lazily load the spaCy model — None if not installed."""
    global _spacy_nlp
    if _spacy_nlp is not None:
        return _spacy_nlp
    try:
        import spacy  # type: ignore
        try:
            _spacy_nlp = spacy.load("en_core_web_sm")
        except OSError:
            logger.info("extract_named_entities: spacy 'en_core_web_sm' not installed; using regex fallback")
            _spacy_nlp = None
    except ImportError:
        _spacy_nlp = None
    return _spacy_nlp


# Regex pattern for proper-noun phrases (1-4 capitalized words, optionally
# joined by 'of', 'and', '&'). Captures things like "OpenAI", "Department of
# Justice", "Kenya AI Lab".
_PROPER_NOUN_PHRASE = re.compile(
    r"\b(?:[A-Z][a-zA-Z]+(?:\s+(?:of|and|&)\s+|[\s\-])?){1,4}[A-Z][a-zA-Z]+\b"
)


def _regex_extract(text: str, limit: int = 10) -> List[str]:
    """Lightweight fallback when spaCy isn't available."""
    matches = _PROPER_NOUN_PHRASE.findall(text[:5000])
    counter: Counter = Counter()
    for m in matches:
        m = m.strip()
        if len(m) < 3 or m in _NOISE:
            continue
        # Drop "all caps" matches that are likely acronyms in headers (FOO BAR)
        # — kept only if 2+ words in length.
        if m.isupper() and len(m.split()) < 2:
            continue
        counter[m] += 1

    # Prefer entities that appear more than once — likely the article's subject.
    # If nothing repeats, return top-N by appearance order.
    repeated = [name for name, count in counter.most_common() if count >= 2]
    if repeated:
        return repeated[:limit]
    return [name for name, _ in counter.most_common(limit)]


def run(text: str) -> dict:
    """Tool entry point. Returns {"entities": [...], "method": "spacy|regex"}."""
    if not text or not isinstance(text, str):
        return {"entities": [], "method": "noop"}

    if _get_spacy_nlp() is not None:
        try:
            entities = _spacy_extract(text)
            return {"entities": entities, "method": "spacy"}
        except Exception as e:
            logger.debug("extract_named_entities: spacy failed (%s), using regex", e)

    entities = _regex_extract(text)
    return {"entities": entities, "method": "regex"}
