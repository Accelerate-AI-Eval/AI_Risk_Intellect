"""Prompt loader with TTL cache + active-version awareness.

Replaces direct reads of `app/llm/system_prompt.txt` with a tiered loader:

  1. PromptVersion.is_active in DB (most recent curator-approved prompt)
  2. Static fallback at app/llm/system_prompt.txt

Cached with a short TTL (default 60s) so the worker doesn't query the DB
on every extraction. The cache can also be invalidated explicitly via
`invalidate_cache()` when a new prompt is activated through the API.

Also exposes `get_few_shot_block(db)` which queries gold-tier in-use
FeedbackSamples and renders them via `format_few_shot_block()`.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger("airisk")

_PROMPT_CACHE_TTL_SEC = int(os.getenv("PROMPT_CACHE_TTL_SEC", "60"))
_FEW_SHOT_CACHE_TTL_SEC = int(os.getenv("FEW_SHOT_CACHE_TTL_SEC", "300"))
_FEW_SHOT_LIMIT = int(os.getenv("FEW_SHOT_LIMIT", "3"))
_FEW_SHOT_ENABLED_DEFAULT = "false"

_STATIC_PROMPT_PATH = Path(__file__).resolve().parents[1] / "llm" / "system_prompt.txt"


# ---------------------------------------------------------------------------
# Cache state (module-level, thread-safe)
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_prompt_cache: tuple[Optional[str], float] = (None, 0.0)        # (text, expires_at)
_prompt_version_cache: tuple[Optional[str], float] = (None, 0.0)  # (version_tag, expires_at)
_few_shot_cache: tuple[Optional[str], float] = (None, 0.0)


# ---------------------------------------------------------------------------
# Static fallback
# ---------------------------------------------------------------------------

def _load_static_prompt() -> str:
    """Read the bundled fallback system prompt from disk."""
    try:
        return _STATIC_PROMPT_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.error("prompt_loader: static prompt missing at %s", _STATIC_PROMPT_PATH)
        return "You are a risk extraction assistant. Output valid JSON matching the provided schema."


# ---------------------------------------------------------------------------
# Active prompt fetch (DB-aware, cached)
# ---------------------------------------------------------------------------

def get_active_prompt(db_session=None) -> str:
    """Return the currently active system prompt.

    Tries the active PromptVersion row first; falls back to the static file.
    Never raises — degrades to the static prompt on any DB error so the
    extraction pipeline keeps working.
    """
    global _prompt_cache, _prompt_version_cache

    now = time.time()
    with _lock:
        cached_text, expires_at = _prompt_cache
        if cached_text is not None and now < expires_at:
            return cached_text

    text: Optional[str] = None
    version_tag: Optional[str] = None

    # Try DB-backed active PromptVersion.
    if db_session is None:
        try:
            from app.db import SessionLocal
            db_session = SessionLocal()
            close_db = True
        except Exception as e:
            logger.debug("prompt_loader: cannot open DB session, using static prompt: %s", e)
            db_session = None
            close_db = False
    else:
        close_db = False

    if db_session is not None:
        try:
            from app.models import PromptVersion
            row = (
                db_session.query(PromptVersion)
                .filter(PromptVersion.is_active == True)  # noqa: E712 — SQLAlchemy
                .order_by(PromptVersion.created_at.desc())
                .first()
            )
            if row is not None:
                text = row.content
                version_tag = row.version_tag
        except Exception as e:
            logger.warning("prompt_loader: DB read failed (%s) — falling back to static", e)
        finally:
            if close_db:
                try:
                    db_session.close()
                except Exception:
                    pass

    # Fall back to static file if no active version found.
    if not text:
        text = _load_static_prompt()
        version_tag = "static"

    expires_at = now + _PROMPT_CACHE_TTL_SEC
    with _lock:
        _prompt_cache = (text, expires_at)
        _prompt_version_cache = (version_tag, expires_at)

    return text


def get_active_prompt_version() -> Optional[str]:
    """Return the version_tag of the currently active prompt (for logging/tracking)."""
    with _lock:
        return _prompt_version_cache[0]


def invalidate_cache() -> None:
    """Force the next call to re-read from disk/DB.

    Called by the route handler that activates a new PromptVersion so the
    worker doesn't have to wait for the TTL to expire.
    """
    global _prompt_cache, _prompt_version_cache, _few_shot_cache
    with _lock:
        _prompt_cache = (None, 0.0)
        _prompt_version_cache = (None, 0.0)
        _few_shot_cache = (None, 0.0)
    logger.info("prompt_loader: cache invalidated")


# ---------------------------------------------------------------------------
# Few-shot block (from in-use gold FeedbackSamples)
# ---------------------------------------------------------------------------

def is_few_shot_enabled() -> bool:
    return os.getenv("ENABLE_FEW_SHOT", _FEW_SHOT_ENABLED_DEFAULT).lower() in ("1", "true", "yes")


def get_few_shot_block(db_session=None, limit: int = _FEW_SHOT_LIMIT) -> str:
    """Build a few-shot prompt block from gold-tier in-use FeedbackSamples.

    Returns "" when:
      - ENABLE_FEW_SHOT is false (default)
      - No samples are available
      - DB unreachable

    Cached for 5 min — sample promotion is an infrequent operation.
    """
    if not is_few_shot_enabled():
        return ""

    global _few_shot_cache
    now = time.time()
    with _lock:
        cached, expires_at = _few_shot_cache
        if cached is not None and now < expires_at:
            return cached

    block = ""
    close_db = False
    if db_session is None:
        try:
            from app.db import SessionLocal
            db_session = SessionLocal()
            close_db = True
        except Exception:
            db_session = None

    if db_session is not None:
        try:
            from app.models import FeedbackSample
            from app.utils.feedback_utils import format_few_shot_block

            samples = (
                db_session.query(FeedbackSample)
                .filter(FeedbackSample.sample_status == "in_use")
                .filter(FeedbackSample.quality_tier == "gold")
                .order_by(FeedbackSample.created_at.desc())
                .limit(limit)
                .all()
            )
            block = format_few_shot_block(samples) if samples else ""
        except Exception as e:
            logger.warning("prompt_loader: few-shot DB read failed: %s", e)
        finally:
            if close_db:
                try:
                    db_session.close()
                except Exception:
                    pass

    expires_at = now + _FEW_SHOT_CACHE_TTL_SEC
    with _lock:
        _few_shot_cache = (block, expires_at)
    return block
