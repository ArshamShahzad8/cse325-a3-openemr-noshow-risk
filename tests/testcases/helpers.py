"""Shared helpers for the TC-01..TC-39 suite (adapted from the assignment test plan)."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from data_access.db import connect
from data_access.repositories import AppointmentRepository
from risk_service.models.mock import MockModel
from scheduler.booking_service import AppointmentRequest
from scheduler.risk_client import RiskResult

DEAD_URL = "http://127.0.0.1:9"  # nothing listens here


def req(
    start: str = "09:00",
    date: str = "2026-05-04",
    pid: str = "P-1",
    aid: str = "DR-1",
    booked: str = "2026-04-30 08:00:00",
    hometext: str = "",
) -> AppointmentRequest:
    return AppointmentRequest(pid, aid, date, start, booked, pc_hometext=hometext)


def seed(
    db_path: str,
    pid: str = "P-1",
    aid: str = "DR-1",
    date: str = "2026-05-04",
    start: str = "09:00:00",
    booked: str = "2026-04-30 08:00:00",
    status: str = "-",
) -> int:
    """Insert an event row directly (bypasses BookingService validation on purpose)."""
    with connect(db_path) as conn:
        return AppointmentRepository(conn).insert(pid, aid, date, start, booked, status)


def rows(db_path: str, sql: str, params: tuple = ()) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def read_log(log_dir: str, name: str = "scheduler.jsonl") -> tuple[str, list[dict]]:
    path = Path(log_dir) / name
    if not path.exists():
        return "", []
    text = path.read_text(encoding="utf-8")
    return text, [json.loads(line) for line in text.splitlines() if line.strip()]


def ai(score: float, version: str = "mock-0.1") -> RiskResult:
    return RiskResult(score=score, band_hint="n/a", model_version=version, latency_ms=1.0)


class CountingModel(MockModel):
    """Mock model that counts predict() calls (thread-safe)."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.calls = 0
        self._lock = threading.Lock()

    def predict(self, features):
        with self._lock:
            self.calls += 1
        return super().predict(features)


class ScriptedClient:
    """RiskClientInterface stub: returns queued results in order (None = AI unavailable)."""

    def __init__(self, results: list[RiskResult | None]) -> None:
        self.results = list(results)
        self.calls = 0

    def score(self, eid, request_id=None, context=None):
        self.calls += 1
        return self.results.pop(0) if self.results else None


def book_and_wait(workflow, request: AppointmentRequest, timeout: float = 15.0):
    eid, future = workflow.book(request)
    return eid, future.result(timeout=timeout)
