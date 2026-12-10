"""RQ-10: retention job for AI predictions.

Deletes noshow_risk_prediction rows created MORE than 24 calendar months before `now`
(a row exactly 24 months old is kept). Review rows (ai_review_log) that point at a
deleted prediction are deleted in the same transaction, because the foreign key would
otherwise block the delete and they have no meaning without the prediction.
Appointments (openemr_postcalendar_events) are never touched: they belong to OpenEMR.

created_at is written by SQLite's datetime('now'), i.e. UTC "YYYY-MM-DD HH:MM:SS".
"""

from __future__ import annotations

import calendar
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from config.json_logger import log_event

RETENTION_MONTHS = 24


@dataclass(frozen=True)
class PurgeResult:
    cutoff: str
    predictions_deleted: int
    reviews_deleted: int


def cutoff_for(now: datetime, months: int = RETENTION_MONTHS) -> str:
    """now minus `months` calendar months; a day that does not exist (29 Feb) is clamped."""
    total = now.year * 12 + (now.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    day = min(now.day, calendar.monthrange(year, month)[1])
    return now.replace(year=year, month=month, day=day).strftime("%Y-%m-%d %H:%M:%S")


def purge_old_predictions(
    conn: sqlite3.Connection,
    now: datetime | None = None,
    months: int = RETENTION_MONTHS,
    log_dir: str | None = None,
) -> PurgeResult:
    now = now or datetime.now(UTC).replace(tzinfo=None)
    cutoff = cutoff_for(now, months)
    old = "SELECT id FROM noshow_risk_prediction WHERE created_at < ?"
    reviews = conn.execute(
        f"DELETE FROM ai_review_log WHERE prediction_id IN ({old})", (cutoff,)
    ).rowcount
    predictions = conn.execute(
        "DELETE FROM noshow_risk_prediction WHERE created_at < ?", (cutoff,)
    ).rowcount
    conn.commit()
    if log_dir is None:
        from config.settings import get_settings

        log_dir = get_settings().log_dir
    log_event(
        log_dir,
        "scheduler.jsonl",
        event="retention_purge",
        cutoff=cutoff,
        deleted_count=predictions,
    )
    return PurgeResult(cutoff, predictions, reviews)
