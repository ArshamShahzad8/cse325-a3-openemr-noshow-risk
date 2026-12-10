"""RQ-03: reminder call list.

Order: band HIGH first (AI and RULE HIGH alike: a rule HIGH counts for reminders, only not
for overbooking), then MEDIUM, then LOW, then appointments not scored yet. Inside a band:
appointment date, then start time, then eid (stable tie-break).

Only each appointment's LATEST prediction counts. Cancelled appointments are left out.
The list carries ids only, no names, phones or free text; staff look up contact details
in OpenEMR when they make the call.
"""

from __future__ import annotations

import sqlite3

from data_access.repositories import CANCELLED

_BAND_RANK = "CASE p.band WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 WHEN 'LOW' THEN 2 ELSE 3 END"


def build_reminder_list(conn: sqlite3.Connection, date_from: str, date_to: str) -> list[dict]:
    """Appointments with pc_eventDate in [date_from, date_to] (ISO dates), in call order."""
    rows = conn.execute(
        "SELECT e.pc_eid, e.pc_pid, e.pc_aid, e.pc_eventDate, e.pc_startTime, "
        "p.band, p.source, COALESCE(p.reminder_priority, 'STANDARD') AS reminder_priority "
        "FROM openemr_postcalendar_events e "
        "LEFT JOIN noshow_risk_prediction p ON p.id = ("
        "  SELECT MAX(id) FROM noshow_risk_prediction WHERE pc_eid = e.pc_eid) "
        "WHERE e.pc_eventDate BETWEEN ? AND ? AND e.pc_apptstatus != ? "
        f"ORDER BY {_BAND_RANK}, e.pc_eventDate, e.pc_startTime, e.pc_eid",
        (date_from, date_to, CANCELLED),
    ).fetchall()
    return [dict(r) for r in rows]
