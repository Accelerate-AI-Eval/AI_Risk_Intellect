# app/update.py

from __future__ import annotations

import logging
from sqlalchemy.orm import Session
from app.db import SessionLocal
from app.models import Job

logger = logging.getLogger("airisk")


def run() -> None:
    db: Session = SessionLocal()
    logger.info("Updating jobs with status='running' → 'done'")

    try:
        running_jobs = db.query(Job).filter(Job.status == "running").all()
        logger.info("Found %d running job(s).", len(running_jobs))

        if not running_jobs:
            logger.info("Nothing to update.")
            return

        for job in running_jobs:
            logger.info(" - Job %s: running → done", job.id)
            job.status = "done"

        db.commit()
        logger.info("Commit successful.")

    except Exception as e:
        logger.error("ERROR while updating jobs: %s", e)
        db.rollback()
    finally:
        db.close()
        logger.info("Database session closed.")


if __name__ == "__main__":
    run()
