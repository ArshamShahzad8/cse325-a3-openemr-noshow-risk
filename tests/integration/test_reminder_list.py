"""RQ-03: reminder call list ordered by band (HIGH first, RULE HIGH included), then by
appointment date and start time. Exact expected order."""

from data_access.db import connect, init_db
from data_access.repositories import CANCELLED, AppointmentRepository, PredictionRepository
from scheduler.reminder_list import build_reminder_list


def _appt(conn, date, start, status="-"):
    return AppointmentRepository(conn).insert(
        "P-1", "DR-1", date, start, "2026-04-20 08:00:00", status
    )


def _pred(conn, eid, band, source):
    PredictionRepository(conn).insert(
        request_id=f"r-{eid}-{band}",
        pc_eid=eid,
        score=None if source == "RULE" else {"LOW": 0.1, "MEDIUM": 0.3, "HIGH": 0.6}[band],
        band=band,
        source=source,
        model_version=None if source == "RULE" else "mock-0.1",
        latency_ms=1.0,
        fallback_used=source == "RULE",
        needs_review=False,
        reminder_priority="PRIORITY" if band == "HIGH" else "STANDARD",
    )


def test_rq03_reminder_list_exact_order(tmp_path):
    db = str(tmp_path / "r.db")
    with connect(db) as conn:
        init_db(conn)
        e1 = _appt(conn, "2026-05-05", "09:00:00")
        _pred(conn, e1, "HIGH", "AI")
        e2 = _appt(conn, "2026-05-04", "14:00:00")
        _pred(conn, e2, "HIGH", "RULE")  # RULE HIGH is included
        e3 = _appt(conn, "2026-05-04", "10:00:00")
        _pred(conn, e3, "MEDIUM", "AI")
        e4 = _appt(conn, "2026-05-04", "08:00:00")
        _pred(conn, e4, "LOW", "AI")
        e5 = _appt(conn, "2026-05-04", "09:00:00")
        _pred(conn, e5, "HIGH", "AI")
        e6 = _appt(conn, "2026-05-04", "09:30:00")
        _pred(conn, e6, "LOW", "AI")
        _pred(conn, e6, "HIGH", "RULE")  # latest prediction wins -> HIGH
        e7 = _appt(conn, "2026-05-04", "11:00:00", status=CANCELLED)
        _pred(conn, e7, "HIGH", "AI")  # cancelled -> not called
        e8 = _appt(conn, "2026-05-06", "09:00:00")
        _pred(conn, e8, "HIGH", "AI")  # outside the date range
        e9 = _appt(conn, "2026-05-04", "12:00:00")  # never scored -> last
        e10 = _appt(conn, "2026-05-04", "08:30:00")
        _pred(conn, e10, "HIGH", "AI")
        _pred(conn, e10, "MEDIUM", "AI")  # latest -> MEDIUM
        e11 = _appt(conn, "2026-05-04", "09:00:00")
        _pred(conn, e11, "HIGH", "RULE")  # same slot as e5 -> eid breaks the tie
        conn.commit()

        result = build_reminder_list(conn, "2026-05-04", "2026-05-05")

    assert [(r["pc_eid"], r["band"], r["source"]) for r in result] == [
        (e5, "HIGH", "AI"),
        (e11, "HIGH", "RULE"),
        (e6, "HIGH", "RULE"),
        (e2, "HIGH", "RULE"),
        (e1, "HIGH", "AI"),
        (e10, "MEDIUM", "AI"),
        (e3, "MEDIUM", "AI"),
        (e4, "LOW", "AI"),
        (e9, None, None),
    ]
    assert e7 not in [r["pc_eid"] for r in result] and e8 not in [r["pc_eid"] for r in result]
    assert [r["reminder_priority"] for r in result[:5]] == ["PRIORITY"] * 5
    # no contact details or free text in the list: the caller looks those up in OpenEMR
    assert set(result[0]) == {
        "pc_eid",
        "pc_pid",
        "pc_aid",
        "pc_eventDate",
        "pc_startTime",
        "band",
        "source",
        "reminder_priority",
    }
