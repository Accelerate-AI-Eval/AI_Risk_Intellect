"""Cleanup script for "Failed Risk Extraction" stub rows.

The production dataset (data/risks-20260412-004617.xlsx) contains 1,072
rows where risk_title="Failed Risk Extraction" — these are leaked
fallback objects from app/llm/bedrock_llm.py that should never have been
persisted. The Phase 0 fix prevents new stubs from leaking; this script
cleans up the existing ones.

Usage:
    # Dry run (default): show what would be deleted, no changes made
    python -m app.admin_tools.cleanup_stubs

    # Apply: actually delete the stubs and re-queue their source jobs
    python -m app.admin_tools.cleanup_stubs --apply

The script:
  1. Finds all Risk rows with title == "Failed Risk Extraction"
  2. Finds the associated Article + Job rows
  3. Deletes the Risk + Extraction rows
  4. Resets the Job to status='pending' so it gets re-attempted with
     the now-fixed extraction pipeline (which will skip stubs properly)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make `app` importable when running from project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


STUB_TITLES = ("Failed Risk Extraction", "AI Risk Extraction Fallback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true",
        help="Actually delete (default is dry-run).",
    )
    parser.add_argument(
        "--requeue", action="store_true",
        help="Also reset associated Jobs to 'pending' for re-extraction.",
    )
    args = parser.parse_args()

    from app.db import SessionLocal
    from app.models import Risk, Extraction, Job

    db = SessionLocal()
    try:
        stubs = db.query(Risk).filter(Risk.risk_title.in_(STUB_TITLES)).all()
        print(f"Found {len(stubs)} stub Risk rows")

        if not stubs:
            return

        # Show a preview
        print("\nFirst 5 stubs to be deleted:")
        for r in stubs[:5]:
            print(f"  Risk_ID={r.risk_id}  title={r.risk_title!r}  created={r.created_at}")

        if not args.apply:
            print("\n[DRY RUN] Pass --apply to actually delete.")
            return

        # Find associated articles via Extraction join table
        risk_ids = [r.risk_id for r in stubs]
        extractions = db.query(Extraction).filter(Extraction.risk_id.in_(risk_ids)).all()
        article_ids = {e.article_id for e in extractions}
        print(f"\nAssociated extractions: {len(extractions)}")
        print(f"Associated articles: {len(article_ids)}")

        # Delete extractions, then risks
        for e in extractions:
            db.delete(e)
        for r in stubs:
            db.delete(r)
        db.commit()
        print(f"Deleted {len(extractions)} extractions and {len(stubs)} risks")

        if args.requeue:
            article_urls = {a.url for a in db.query(__import__('app.models', fromlist=['Article']).Article).filter_by(id__in=list(article_ids)).all()}
            jobs = db.query(Job).filter(Job.url.in_(article_urls)).all()
            for j in jobs:
                j.status = "pending"
                j.tries = 0
                j.last_error = None
            db.commit()
            print(f"Re-queued {len(jobs)} jobs as 'pending'")

    finally:
        db.close()


if __name__ == "__main__":
    main()
