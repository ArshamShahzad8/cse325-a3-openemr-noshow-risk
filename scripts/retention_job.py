"""Run the RQ-10 retention job once: python -m scripts.retention_job [--db PATH]

Meant to be scheduled (e.g. daily cron / Windows Task Scheduler)."""

from __future__ import annotations

import argparse

from config.settings import get_settings
from data_access.db import connect, init_db
from scheduler.retention import purge_old_predictions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=None, help="SQLite path (default: DB_PATH setting)")
    args = parser.parse_args()
    settings = get_settings()
    with connect(args.db or settings.db_path) as conn:
        init_db(conn)
        result = purge_old_predictions(conn, log_dir=settings.log_dir)
    print(
        f"cutoff={result.cutoff} predictions_deleted={result.predictions_deleted} "
        f"reviews_deleted={result.reviews_deleted}"
    )


if __name__ == "__main__":
    main()
