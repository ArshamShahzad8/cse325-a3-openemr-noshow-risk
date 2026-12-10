"""End-to-end: booking -> real FastAPI service over HTTP -> policy -> SQLite."""

import json
import time
from dataclasses import replace

import pytest

from config.settings import get_settings
from risk_service.app import create_app
from risk_service.models.mock import MockModel
from risk_service.server import BackgroundServer
from scheduler.booking_service import AppointmentRequest
from scheduler.risk_client import HttpRiskClient
from scheduler.workflow import BookingWorkflow

SECRET_TEXT = "call Jane Doe on 0300-1234567 re results"
FORBIDDEN_LOG_KEYS = {"name", "fname", "lname", "phone", "api_key", "pc_pid"}


def _req(start: str) -> AppointmentRequest:
    return AppointmentRequest(
        "P-1", "DR-1", "2026-05-04", start, "2026-04-30 08:00:00", pc_hometext=SECRET_TEXT
    )


@pytest.mark.parametrize(
    ("model", "expected_source", "expected_band"),
    [
        (MockModel(score=0.62), "AI", "HIGH"),
        (MockModel(fail=True), "RULE", "LOW"),  # 503 -> fallback, lead 4 days, no no-shows
        (MockModel(score=0.30, delay_ms=1000), "RULE", "LOW"),  # slower than 300 ms timeout
    ],
)
def test_booking_is_saved_and_scored_or_falls_back(tmp_path, model, expected_source, expected_band):
    settings = replace(get_settings(), db_path=str(tmp_path / "t.db"), log_dir=str(tmp_path))
    server = BackgroundServer(create_app(settings, model=model)).start()
    client = HttpRiskClient(server.url, timeout_ms=300, log_dir=settings.log_dir)
    wf = BookingWorkflow(settings.db_path, client, settings.log_dir)
    try:
        t0 = time.perf_counter()
        eid, future = wf.book(_req("09:00"))
        book_ms = (time.perf_counter() - t0) * 1000
        result = future.result(timeout=10)
        eid2, future2 = wf.book(_req("10:00"))
        result2 = future2.result(timeout=10)
    finally:
        wf.shutdown()
        client.close()
        server.stop()

    assert eid > 0 and eid2 > eid
    assert book_ms < 300, "booking must not wait for the AI"
    assert result.decision.source == expected_source
    assert result.decision.band == expected_band
    if expected_source == "RULE":
        assert result.round_trip_ms < 900  # 300 ms timeout honoured (1000 ms model)
    # second HIGH in the same AM session -> exactly one overbooking suggestion
    assert (result2.overbooking_suggestion_id is not None) is (expected_band == "HIGH")

    log_text = (tmp_path / "scheduler.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in log_text.splitlines()]
    assert all(not (FORBIDDEN_LOG_KEYS & r.keys()) for r in records)
    assert SECRET_TEXT not in log_text  # free text stored in the DB never reaches the logs
    masks = [r for r in records if r["event"] == "privacy_mask"]
    assert masks and all("pc_hometext" in r["masked_fields"] for r in masks)
    assessments = [r for r in records if r["event"] == "assessment"]
    assert assessments[0]["fallback_used"] is (expected_source == "RULE")
