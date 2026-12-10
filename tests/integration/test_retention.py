"""RQ-10: retention job deletes noshow_risk_prediction rows older than 24 months."""

from datetime import datetime

from data_access.db import connect, init_db
from data_access.repositories import AppointmentRepository, PredictionRepository
from scheduler.retention import cutoff_for, purge_old_predictions
from tests.testcases.helpers import read_log, rows

NOW = datetime(2026, 12, 11, 12, 0, 0)  # cut-off = 2024-12-11 12:00:00


def _pred_at(conn, eid, created_at):
    pid = PredictionRepository(conn).insert(
        request_id=f"r-{created_at}",
        pc_eid=eid,
        score=0.3,
        band="MEDIUM",
        source="AI",
        model_version="mock-0.1",
        latency_ms=1.0,
        fallback_used=False,
        needs_review=False,
    )
    conn.execute("UPDATE noshow_risk_prediction SET created_at = ? WHERE id = ?", (created_at, pid))
    return pid


def test_rq10_retention_deletes_only_rows_older_than_24_months(tmp_path):
    db, logs = str(tmp_path / "r.db"), str(tmp_path / "logs")
    with connect(db) as conn:
        init_db(conn)
        eid = AppointmentRepository(conn).insert(
            "P-1", "DR-1", "2024-06-03", "09:00:00", "2024-05-20 08:00:00"
        )
        very_old = _pred_at(conn, eid, "2020-01-01 00:00:00")
        just_before = _pred_at(conn, eid, "2024-12-11 11:59:59")
        at_cutoff = _pred_at(conn, eid, "2024-12-11 12:00:00")  # exactly 24 months: kept
        just_after = _pred_at(conn, eid, "2024-12-11 12:00:01")
        recent = _pred_at(conn, eid, "2026-12-01 10:00:00")
        conn.execute(
            "INSERT INTO ai_review_log (prediction_id, pc_eid, reason) "
            "VALUES (?, ?, 'r'), (?, ?, 'r')",
            (just_before, eid, recent, eid),
        )

    with connect(db) as conn:
        result = purge_old_predictions(conn, now=NOW, log_dir=logs)

    assert result.cutoff == "2024-12-11 12:00:00"
    assert (result.predictions_deleted, result.reviews_deleted) == (2, 1)
    kept = [r["id"] for r in rows(db, "SELECT id FROM noshow_risk_prediction ORDER BY id")]
    assert kept == [at_cutoff, just_after, recent]
    assert very_old not in kept and just_before not in kept
    assert [r["prediction_id"] for r in rows(db, "SELECT prediction_id FROM ai_review_log")] == [
        recent
    ]
    assert len(rows(db, "SELECT * FROM openemr_postcalendar_events")) == 1  # bookings untouched

    _, records = read_log(logs)
    assert records == [
        {
            "ts": records[0]["ts"],
            "event": "retention_purge",
            "cutoff": "2024-12-11 12:00:00",
            "deleted_count": 2,
        }
    ]

    with connect(db) as conn:  # running again deletes nothing
        assert purge_old_predictions(conn, now=NOW, log_dir=logs).predictions_deleted == 0


def test_rq10_cutoff_is_24_calendar_months():
    assert cutoff_for(datetime(2026, 12, 11, 12, 0, 0)) == "2024-12-11 12:00:00"
    assert cutoff_for(datetime(2028, 2, 29, 0, 0, 0)) == "2026-02-28 00:00:00"  # leap day
