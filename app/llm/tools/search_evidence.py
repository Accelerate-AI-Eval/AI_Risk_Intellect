"""Evidence-search tool — BM25-like retrieval over article sentences.

Replaces the LLM's tendency to invent quotes/evidence with a real
retrieval call against the source text. Returns the top-N matching
spans with their character offsets so the model can cite them
verifiably.

Implementation: dependency-free BM25 over sentence chunks. We don't
import `rank-bm25` because it adds a transitive numpy dep we'd rather
avoid for one tool — the implementation here is ~30 lines and fast
enough for typical article lengths.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from typing import List

logger = logging.getLogger("airisk")


TOOL_SPEC = {
    "name": "search_evidence",
    "description": (
        "Search the article text for the best evidence supporting a given "
        "claim. Returns up to 3 sentence spans with character offsets so "
        "you can cite specific text. Use this when populating "
        "evidence_sources or when you need to verify a claim. Do NOT "
        "fabricate quotes — if no good match is returned, mark "
        "evidence_sources unknown."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "claim": {
                "type": "string",
                "description": "The claim or keywords to find evidence for.",
            },
            "source_text": {
                "type": "string",
                "description": "The full article text to search.",
            },
        },
        "required": ["claim", "source_text"],
    },
}


_TOKEN = re.compile(r"[a-z][a-z\-]{2,}")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def _tokenize(text: str) -> List[str]:
    return _TOKEN.findall(text.lower())


def _split_sentences(text: str) -> List[tuple[int, int, str]]:
    """Split text into sentences with their character offsets."""
    if not text:
        return []
    out: List[tuple[int, int, str]] = []
    start = 0
    for sent in _SENTENCE_SPLIT.split(text):
        sent_stripped = sent.strip()
        if not sent_stripped:
            continue
        # Find this sentence's offset in the source — needed for citing.
        idx = text.find(sent_stripped, start)
        if idx == -1:
            idx = start
        end = idx + len(sent_stripped)
        out.append((idx, end, sent_stripped))
        start = end
    return out


def _bm25_scores(query_tokens: List[str], docs: List[List[str]],
                 k1: float = 1.5, b: float = 0.75) -> List[float]:
    """Compute BM25 score for each doc against the query.

    Standard formula — no dependency on rank_bm25 or numpy.
    """
    n_docs = len(docs)
    if n_docs == 0 or not query_tokens:
        return []

    avgdl = sum(len(d) for d in docs) / n_docs

    # Document frequency for each query term.
    df: Counter = Counter()
    for d in docs:
        seen = set(d)
        for q in query_tokens:
            if q in seen:
                df[q] += 1

    # IDF (Robertson-Sparck Jones variant, with +1 smoothing for non-negativity).
    idf = {q: math.log(1 + (n_docs - df[q] + 0.5) / (df[q] + 0.5)) for q in set(query_tokens)}

    scores = []
    for d in docs:
        d_len = len(d)
        d_tf: Counter = Counter(d)
        score = 0.0
        for q in query_tokens:
            if q not in d_tf:
                continue
            tf = d_tf[q]
            num = tf * (k1 + 1)
            denom = tf + k1 * (1 - b + b * d_len / avgdl) if avgdl else tf + k1
            score += idf[q] * num / max(denom, 1e-9)
        scores.append(score)
    return scores


def run(claim: str, source_text: str, top_k: int = 3) -> dict:
    """Tool entry point. Returns top-K matching sentence spans."""
    if not claim or not source_text:
        return {"spans": []}

    sentences = _split_sentences(source_text)
    if not sentences:
        return {"spans": []}

    query_tokens = _tokenize(claim)
    if not query_tokens:
        return {"spans": []}

    docs = [_tokenize(s) for _, _, s in sentences]
    scores = _bm25_scores(query_tokens, docs)

    # Pair sentences with scores, drop zero-scoring ones, return top-K.
    ranked = sorted(
        ((sentences[i], scores[i]) for i in range(len(sentences)) if scores[i] > 0),
        key=lambda t: t[1],
        reverse=True,
    )[:top_k]

    return {
        "spans": [
            {
                "text": sent,
                "start": start,
                "end": end,
                "score": round(score, 3),
            }
            for (start, end, sent), score in ranked
        ],
    }
