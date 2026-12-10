"""Admin functions: changing policy settings (risk_policy_settings). Admin role only."""

from __future__ import annotations

import sqlite3

from config.settings import load_policy_thresholds
from data_access.repositories import AdminIncidentRepository
from scheduler.access import User, require

EDITABLE_SETTINGS = frozenset(
    {
        "medium_threshold",
        "high_threshold",
        "review_margin",
        "overbook_min_high",
        "overbook_cap_per_session",
    }
)


class AdminService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def update_policy_setting(self, user: User, key: str, value: float) -> None:
        """Change one policy setting. Needs 'policy.update' (admin). The new set of values
        is validated before commit; an invalid combination is rolled back."""
        require(user, "policy.update")
        if key not in EDITABLE_SETTINGS:
            raise ValueError(f"unknown setting {key!r}")
        self.conn.execute(
            "UPDATE risk_policy_settings SET setting_value = ?, updated_at = datetime('now') "
            "WHERE setting_key = ?",
            (float(value), key),
        )
        try:
            load_policy_thresholds(self.conn)  # raises ValueError if medium >= high, etc.
        except ValueError:
            self.conn.rollback()
            raise
        self.conn.commit()

    def list_open_incidents(self, user: User) -> list[dict]:
        """Open security/privacy incidents (e.g. refused sensitive data). Admin only."""
        require(user, "incident.review")
        return AdminIncidentRepository(self.conn).list_open()
