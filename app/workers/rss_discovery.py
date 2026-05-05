# app/workers/rss_discovery.py

import asyncio
import logging
import os
import random
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Set, Any
from urllib.parse import urlparse

import feedparser
import yaml

from app.db import SessionLocal
from app.models import Article, Job

log = logging.getLogger("airisk")

DEFAULT_INTERVAL_MIN = 15
DEFAULT_MAX_PER_CYCLE = 50

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "sources.yaml"


# --------------------------------------------------------
# Config Helpers
# --------------------------------------------------------
def _load_config(path: str | None = None) -> Dict[str, Any]:
    cfg_path = Path(path) if path else DEFAULT_CONFIG
    with open(cfg_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _normalize(u: str) -> str:
    u = (u or "").strip()
    if not u:
        return u
    p = urlparse(u)
    scheme = p.scheme or "https"
    netloc = p.netloc.lower()
    path = p.path or "/"
    q = f"?{p.query}" if p.query else ""
    return f"{scheme}://{netloc}{path}{q}"


def _gather_rss_sources(cfg: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    for section in ("news", "research"):
        for item in cfg.get(section, []) or []:
            if str(item.get("type", "")).lower() == "rss":
                urls.append(item.get("url"))
    return urls


# --------------------------------------------------------
# DB Helpers
# --------------------------------------------------------
def _known_urls(db) -> Set[str]:
    return {u for (u,) in db.query(Article.url).all()}


def _already_enqueued(db) -> Set[str]:
    return {u for (u,) in db.query(Job.url).all()}


def _enqueue(db, urls: Iterable[str]) -> int:
    now = datetime.utcnow()
    cnt = 0
    for u in urls:
        db.add(Job(url=u, status="pending", tries=0, last_error="", created_at=now, updated_at=now))
        cnt += 1
    db.commit()
    return cnt


# --------------------------------------------------------
# RSS Discovery
# --------------------------------------------------------
async def discover_urls_by_source(cfg: Dict[str, Any]) -> Dict[str, List[str]]:
    """Discover URLs grouped by source for balanced selection."""
    urls_by_source = defaultdict(list)

    feeds = _gather_rss_sources(cfg)
    log.info("[rss-discovery] scanning %d RSS feeds", len(feeds))

    for feed_url in feeds:
        try:
            parsed = feedparser.parse(feed_url)
            source_urls = []
            
            for entry in parsed.entries:
                link = entry.get("link")
                if link:
                    source_urls.append(_normalize(link))
            
            # Randomize order within each source
            random.shuffle(source_urls)
            urls_by_source[feed_url] = source_urls
            
            log.info("[rss-discovery] found %d URLs from %s", len(source_urls), feed_url)
            
        except Exception:
            log.exception("[rss-discovery] RSS parse error for %s", feed_url)

    return dict(urls_by_source)


def _balanced_selection(urls_by_source: Dict[str, List[str]], cap: int) -> List[str]:
    """Select URLs with balanced representation from all sources.

    When the Phase 6 coverage planner is enabled, prioritized sources from
    the planner are placed first in the rotation so they get the largest
    share of the cap. The default (planner disabled or no recommendation)
    behavior is identical to the original round-robin.
    """
    if not urls_by_source or cap <= 0:
        return []

    sources = list(urls_by_source.keys())

    # Phase 6: coverage planner reordering. Best-effort — failures fall back
    # to plain round-robin so discovery never blocks on the planner.
    try:
        from app.agents import coverage_planner
        if coverage_planner.is_enabled():
            plan = coverage_planner.plan_cycle(sources)
            if plan.prioritized_sources:
                # Move planner-prioritized sources to the front, preserve
                # the rest in original order.
                priority_set = set(plan.prioritized_sources)
                sources = (
                    [s for s in plan.prioritized_sources if s in urls_by_source]
                    + [s for s in sources if s not in priority_set]
                )
                log.info("[rss-discovery] coverage_planner: prioritized=%s reason=%r cost=$%.5f",
                         plan.prioritized_sources, plan.rationale, plan.cost_usd)
    except Exception as e:
        log.warning("[rss-discovery] coverage_planner failed, using round-robin: %s", e)

    selected_urls = []

    # Calculate how many URLs per source (round-robin style)
    urls_per_source = max(1, cap // len(sources))
    remaining_cap = cap

    log.info("[rss-discovery] balanced selection: %d sources, ~%d URLs per source",
             len(sources), urls_per_source)
    
    # First pass: get equal share from each source
    for source in sources:
        if remaining_cap <= 0:
            break
            
        source_urls = urls_by_source[source]
        take = min(urls_per_source, len(source_urls), remaining_cap)
        
        selected_urls.extend(source_urls[:take])
        remaining_cap -= take
        
        log.info("[rss-discovery] selected %d URLs from %s", take, source)
    
    # Second pass: fill remaining slots randomly from all sources
    if remaining_cap > 0:
        all_remaining = []
        for source, urls in urls_by_source.items():
            # Skip URLs already selected
            start_idx = min(urls_per_source, len(urls))
            all_remaining.extend(urls[start_idx:])
        
        random.shuffle(all_remaining)
        selected_urls.extend(all_remaining[:remaining_cap])
        
        log.info("[rss-discovery] filled %d remaining slots randomly", 
                 min(remaining_cap, len(all_remaining)))
    
    return selected_urls


# --------------------------------------------------------
# Main Loop
# --------------------------------------------------------
async def auto_ingest_loop(stop_event: asyncio.Event, config_path: str | None = None, run_once: bool = False):
    cfg = _load_config(config_path)

    interval = int(os.getenv("AUTO_INGEST_INTERVAL_MIN", str(DEFAULT_INTERVAL_MIN)))
    cap = int(os.getenv("AUTO_INGEST_MAX_PER_CYCLE", str(DEFAULT_MAX_PER_CYCLE)))

    log.info("[rss-discovery] started (interval=%s min, cap=%s, run_once=%s)", interval, cap, run_once)

    while not stop_event.is_set():
        t0 = time.time()
        try:
            # Get URLs grouped by source
            urls_by_source = await discover_urls_by_source(cfg)
            db = SessionLocal()

            known = _known_urls(db)
            seen = _already_enqueued(db)

            # Filter out known/seen URLs from each source
            filtered_by_source = {}
            for source, urls in urls_by_source.items():
                new_urls = [u for u in urls if u and u not in known and u not in seen]
                if new_urls:
                    filtered_by_source[source] = new_urls

            # Apply balanced selection with cap
            selected_urls = _balanced_selection(filtered_by_source, cap)

            if selected_urls:
                n = _enqueue(db, selected_urls)
                log.info("[rss-discovery] queued %d new articles (balanced across %d sources)", 
                         n, len(filtered_by_source))
            else:
                log.info("[rss-discovery] no new URLs this cycle")

            db.close()

        except Exception:
            log.exception("[rss-discovery] error during cycle")

        # In run_once mode (e.g. EventBridge-scheduled task), exit after one cycle
        if run_once:
            log.info("[rss-discovery] run_once=True, exiting after one cycle")
            return

        # Sleep for interval OR exit early if stopping
        elapsed = int(time.time() - t0)
        sleep_s = max(5, interval * 60 - elapsed)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=sleep_s)
        except asyncio.TimeoutError:
            pass
