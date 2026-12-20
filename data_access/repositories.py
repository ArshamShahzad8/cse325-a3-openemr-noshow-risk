"""Repositories: the only place SQL is written. Plain functions over a sqlite3 connection."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

NO_SHOW = "?"
CANCELLED = "x"


@dataclass(frozen=True)
class Appointment:
    pc_eid: int
    pc_pid: str
    pc_aid: str
    pc_eventDate: str  # noqa: N815 - keep OpenEMR column names
    pc_startTime: str  # noqa: N815
    pc_time: str
    pc_apptstatus: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Appointment:
        return cls(**{k: row[k] for k in row.keys()})


_APPT_COLS = "pc_eid, pc_pid, pc_aid, pc_eventDate, pc_startTime, pc_time, pc_apptstatus"


class AppointmentRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def insert(
        self,
        pc_pid: str,
        pc_aid: str,
        event_date: str,
        start_time: str,
        created_at: str,
        status: str = "-",
        hometext: str = "",
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO openemr_postcalendar_events "
            "(pc_pid, pc_aid, pc_eventDate, pc_startTime, pc_time, pc_apptstatus, pc_hometext) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (pc_pid, pc_aid, event_date, start_time, created_at, status, hometext),
        )
        return int(cur.lastrowid)

    def get(self, pc_eid: int) -> Appointment | None:
        row = self.conn.execute(
            f"SELECT {_APPT_COLS} FROM openemr_postcalendar_events WHERE pc_eid = ?", (pc_eid,)
        ).fetchone()
        return Appointment.from_row(row) if row else None

    def get_event_row(self, pc_eid: int) -> dict | None:
        """Full event row as OpenEMR would hand it to a post-save hook (includes free text)."""
        row = self.conn.execute(
            "SELECT * FROM openemr_postcalendar_events WHERE pc_eid = ?", (pc_eid,)
        ).fetchone()
        return dict(row) if row else None

    def slot_taken(self, pc_aid: str, event_date: str, start_time: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM openemr_postcalendar_events WHERE pc_aid = ? AND pc_eventDate = ? "
            "AND pc_startTime = ? AND pc_apptstatus != ?",
            (pc_aid, event_date, start_time, CANCELLED),
        ).fetchone()
        return row is not None

    def patient_history_before(self, pc_pid: str, before_date: str) -> list[Appointment]:
        """Patient's appointments strictly before a date (no leakage of same/future days)."""
        rows = self.conn.execute(
            f"SELECT {_APPT_COLS} FROM openemr_postcalendar_events "
            "WHERE pc_pid = ? AND pc_eventDate < ? ORDER BY pc_eventDate, pc_startTime",
            (pc_pid, before_date),
        ).fetchall()
        return [Appointment.from_row(r) for r in rows]

    def provider_history_before(self, pc_aid: str, before_date: str) -> list[Appointment]:
        rows = self.conn.execute(
            f"SELECT {_APPT_COLS} FROM openemr_postcalendar_events "
            "WHERE pc_aid = ? AND pc_eventDate < ?",
            (pc_aid, before_date),
        ).fetchall()
        return [Appointment.from_row(r) for r in rows]

    def count_provider_on_date(self, pc_aid: str, event_date: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) FROM openemr_postcalendar_events "
            "WHERE pc_aid = ? AND pc_eventDate = ? AND pc_apptstatus != ?",
            (pc_aid, event_date, CANCELLED),
        ).fetchone()
        return int(row[0])

    def count_patient_on_date(self, pc_pid: str, event_date: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) FROM openemr_postcalendar_events "
            "WHERE pc_pid = ? AND pc_eventDate = ? AND pc_apptstatus != ?",
            (pc_pid, event_date, CANCELLED),
        ).fetchone()
        return int(row[0])

    def count_prior_noshows(self, pc_pid: str, before_date: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) FROM openemr_postcalendar_events "
            "WHERE pc_pid = ? AND pc_eventDate < ? AND pc_apptstatus = ?",
            (pc_pid, before_date, NO_SHOW),
        ).fetchone()
        return int(row[0])


class PredictionRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def insert(
        self,
        request_id: str,
        pc_eid: int,
        score: float | None,
        band: str,
        source: str,
        model_version: str | None,
        latency_ms: float | None,
        fallback_used: bool,
        needs_review: bool,
        reminder_priority: str = "STANDARD",
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO noshow_risk_prediction (request_id, pc_eid, score, band, source, "
            "model_version, latency_ms, fallback_used, needs_review, reminder_priority) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                request_id,
                pc_eid,
                score,
                band,
                source,
                model_version,
                latency_ms,
                int(fallback_used),
                int(needs_review),
                reminder_priority,
            ),
        )
        return int(cur.lastrowid)

    def count_ai_high_in_session(self, pc_aid: str, session_date: str, session_part: str) -> int:
        """Appointments in a session whose LATEST prediction is an AI-sourced HIGH.

        RULE (fallback) HIGH predictions are deliberately excluded: they drive reminder
        priority only, never overbooking. Cancelled appointments are excluded.
        """
        time_cond = (
            "e.pc_startTime < '12:00:00'"
            if session_part == "AM"
            else ("e.pc_startTime >= '12:00:00'")
        )
        row = self.conn.execute(
            "SELECT COUNT(*) FROM openemr_postcalendar_events e "
            "JOIN noshow_risk_prediction p ON p.pc_eid = e.pc_eid "
            "WHERE e.pc_aid = ? AND e.pc_eventDate = ? AND e.pc_apptstatus != ? "
            f"AND {time_cond} "
            "AND p.id = (SELECT MAX(id) FROM noshow_risk_prediction WHERE pc_eid = e.pc_eid) "
            "AND p.band = 'HIGH' AND p.source = 'AI'",
            (pc_aid, session_date, CANCELLED),
        ).fetchone()
        return int(row[0])


class ReviewLogRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def insert(self, prediction_id: int, pc_eid: int, reason: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO ai_review_log (prediction_id, pc_eid, reason) VALUES (?, ?, ?)",
            (prediction_id, pc_eid, reason),
        )
        return int(cur.lastrowid)

    def get(self, review_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM ai_review_log WHERE id = ?", (review_id,)).fetchone()
        return dict(row) if row else None

    def record_decision(self, review_id: int, reviewer_id: str, decision: str) -> None:
        self.conn.execute(
            "UPDATE ai_review_log SET decision = ?, reviewer_id = ?, reviewed_at = datetime('now') "
            "WHERE id = ? AND decision IS NULL",
            (decision, reviewer_id, review_id),
        )


class OverbookingRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def count_for_session(self, pc_aid: str, session_date: str, session_part: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) FROM overbooking_suggestion "
            "WHERE pc_aid = ? AND session_date = ? AND session_part = ?",
            (pc_aid, session_date, session_part),
        ).fetchone()
        return int(row[0])

    def insert_if_absent(
        self, pc_aid: str, session_date: str, session_part: str, high_count: int
    ) -> int | None:
        """Insert a suggestion; returns None if the session already has one (UNIQUE cap)."""
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO overbooking_suggestion "
            "(pc_aid, session_date, session_part, high_count) VALUES (?, ?, ?, ?)",
            (pc_aid, session_date, session_part, high_count),
        )
        return int(cur.lastrowid) if cur.rowcount == 1 else None


class PolicySettingsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get_all(self) -> dict[str, float]:
        rows = self.conn.execute(
            "SELECT setting_key, setting_value FROM risk_policy_settings"
        ).fetchall()
        return {r["setting_key"]: float(r["setting_value"]) for r in rows}


class ModelVersionRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def set_active(self, version: str, model_type: str, artifact_path: str | None = None) -> None:
        self.conn.execute("UPDATE ai_model_version SET is_active = 0")
        self.conn.execute(
            "INSERT INTO ai_model_version (version, model_type, artifact_path, is_active) "
            "VALUES (?, ?, ?, 1) ON CONFLICT(version) DO UPDATE SET is_active = 1",
            (version, model_type, artifact_path),
        )

    def record_rejected(
        self,
        version: str,
        model_type: str,
        artifact_path: str | None = None,
        metrics_path: str | None = None,
    ) -> None:
        """RQ-08: register a model the gate refused, without touching the active model."""
        self.conn.execute(
            "INSERT INTO ai_model_version (version, model_type, artifact_path, metrics_path, "
            "is_active) VALUES (?, ?, ?, ?, 0) ON CONFLICT(version) DO UPDATE SET "
            "is_active = 0, metrics_path = excluded.metrics_path",
            (version, model_type, artifact_path, metrics_path),
        )


class AdminIncidentRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def insert(self, kind: str, request_id: str | None, field_names: list[str]) -> int:
        cur = self.conn.execute(
            "INSERT INTO admin_incident (kind, request_id, field_names) VALUES (?, ?, ?)",
            (kind, request_id, ",".join(field_names)),
        )
        return int(cur.lastrowid)

    def list_open(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM admin_incident WHERE status = 'OPEN' ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]
