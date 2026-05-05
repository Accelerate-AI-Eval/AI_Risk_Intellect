"""Unit tests for app/utils/prompt_loader.py.

Exercises the static fallback path (no DB) and the cache invalidation
behavior. Full DB-backed paths are covered by integration tests.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.utils import prompt_loader


def test_get_active_prompt_returns_static_when_db_fails(monkeypatch):
    """When SessionLocal can't be imported / fails, fall back to the
    static system_prompt.txt and never raise."""
    prompt_loader.invalidate_cache()

    # Force the dynamic import inside get_active_prompt to fail by
    # nuking the SessionLocal attribute on app.db (or breaking the import).
    # We simulate failure by passing a session that errors on query().
    class FailingSession:
        def query(self, *args, **kwargs):
            raise RuntimeError("simulated db failure")

        def close(self):
            pass

    text = prompt_loader.get_active_prompt(db_session=FailingSession())
    assert isinstance(text, str)
    assert len(text) > 0
    # Active version should be 'static' (the fallback marker)
    assert prompt_loader.get_active_prompt_version() == "static"


def test_invalidate_cache_resets_state():
    """invalidate_cache() must reset both the prompt and few-shot caches."""
    # Prime the cache with anything.
    prompt_loader._prompt_cache = ("dummy", 9999999999.0)
    prompt_loader._prompt_version_cache = ("dummy_v", 9999999999.0)
    prompt_loader._few_shot_cache = ("dummy_few", 9999999999.0)

    prompt_loader.invalidate_cache()

    assert prompt_loader._prompt_cache == (None, 0.0)
    assert prompt_loader._prompt_version_cache == (None, 0.0)
    assert prompt_loader._few_shot_cache == (None, 0.0)


def test_few_shot_disabled_by_default(monkeypatch):
    """ENABLE_FEW_SHOT defaults to false → empty block returned."""
    prompt_loader.invalidate_cache()
    monkeypatch.delenv("ENABLE_FEW_SHOT", raising=False)
    block = prompt_loader.get_few_shot_block()
    assert block == ""


def test_is_few_shot_enabled_respects_env(monkeypatch):
    monkeypatch.setenv("ENABLE_FEW_SHOT", "true")
    assert prompt_loader.is_few_shot_enabled() is True
    monkeypatch.setenv("ENABLE_FEW_SHOT", "false")
    assert prompt_loader.is_few_shot_enabled() is False
    monkeypatch.setenv("ENABLE_FEW_SHOT", "1")
    assert prompt_loader.is_few_shot_enabled() is True
