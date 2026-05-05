# app/workers/worker_service.py

import sys
import asyncio
import logging
import signal
from pathlib import Path

# --------------------------------------------------------
# FIX: Ensure project root is in PYTHONPATH BEFORE imports
# --------------------------------------------------------
project_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project_root))

# Now imports work correctly
from app.workers.job_worker import job_worker
from app.workers import state


# --------------------------------------------------------
# Logging setup
# --------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [WORKER] %(levelname)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

log = logging.getLogger("airisk")


# --------------------------------------------------------
# Shutdown handling
# --------------------------------------------------------
stop_flag = False

def handle_sigterm(signum, frame):
    global stop_flag
    log.warning("[worker-service] Received shutdown signal.")
    stop_flag = True

signal.signal(signal.SIGTERM, handle_sigterm)
signal.signal(signal.SIGINT, handle_sigterm)


# --------------------------------------------------------
# Worker loop
# --------------------------------------------------------
async def worker_loop():
    log.info("[worker-service] Worker loop started.")
    state.worker_enabled = True

    while not stop_flag:
        try:
            await job_worker()    # <-- processes one job
        except Exception as e:
            log.exception("[worker-service] job_worker crashed: %s", e)

        await asyncio.sleep(1)

    log.info("[worker-service] Worker loop exiting cleanly.")


# --------------------------------------------------------
# Entry point
# --------------------------------------------------------
if __name__ == "__main__":
    log.info("[worker-service] Booting worker service")

    try:
        asyncio.run(worker_loop())
    except KeyboardInterrupt:
        log.info("[worker-service] KeyboardInterrupt received, shutting down...")
