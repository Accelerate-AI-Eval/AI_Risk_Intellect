import logging
from app.db import Base, engine, SessionLocal
from app import models  # noqa: F401  # ensures all models are imported/registered

logger = logging.getLogger("airisk")

def drop_all():
    Base.metadata.drop_all(bind=engine)

def create_all():
    Base.metadata.create_all(bind=engine)

if __name__ == "__main__":
    logger.warning("WARNING: This will DROP and RECREATE all tables defined in app.models.")
    confirm = input("Type 'yes' to proceed: ").strip().lower()
    if confirm != "yes":
        logger.info("Aborted.")
        raise SystemExit(1)

    logger.info("Dropping tables...")
    drop_all()
    logger.info("Creating tables...")
    create_all()
    logger.info("Done.")
