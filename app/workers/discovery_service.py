# app/workers/discovery_service.py

import asyncio
import logging
import os
import signal
import sys
from pathlib import Path

# Ensure imports work when launched as subprocess
project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project_root))

from app.workers.rss_discovery import auto_ingest_loop
from app.workers import state

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [DISCOVERY] %(levelname)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("airisk")

stop_flag = False

def handle_sigterm(signum, frame):
    global stop_flag
    stop_flag = True
    log.warning("[discovery-service] shutdown signal received")

signal.signal(signal.SIGTERM, handle_sigterm)
signal.signal(signal.SIGINT, handle_sigterm)


async def discovery_loop():
    # When RUN_ONCE=true, exit after a single discovery cycle. Used by
    # EventBridge-scheduled ECS tasks that should not run indefinitely.
    run_once = os.getenv("RUN_ONCE", "false").lower() in ("1", "true", "yes")

    log.info("[discovery-service] Discovery loop starting (run_once=%s)", run_once)

    stop_event = asyncio.Event()
    state.discovery_stop = stop_event
    state.discovery_enabled = True

    cfg_path = str(project_root / "config" / "sources.yaml")

    try:
        await auto_ingest_loop(stop_event, cfg_path, run_once=run_once)
    except asyncio.CancelledError:
        log.info("[discovery-service] cancelled")
    except Exception as e:
        log.exception("[discovery-service] crash: %s", e)

    log.info("[discovery-service] exiting")


if __name__ == "__main__":
    log.info("[discovery-service] booting")
    try:
        asyncio.run(discovery_loop())
    except KeyboardInterrupt:
        log.info("[discovery-service] KeyboardInterrupt → exiting")
