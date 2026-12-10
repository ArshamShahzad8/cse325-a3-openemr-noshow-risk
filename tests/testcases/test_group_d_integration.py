"""Group D - integration (TC-15..TC-19)."""

import re
import time

import pytest

from config.json_logger import ALLOWED_FIELDS, log_event
from tests.testcases.helpers import (
    CountingModel,
    book_and_wait,
    read_log,
    req,
    rows,
    seed,
)

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def test_tc15_booking_saved_before_scoring(cfg, service, http_client, workflow):
    """The appointment is committed and visible before the AI answers."""
    srv = service(CountingModel(score=0.3, delay_ms=500))
    wf = workflow(http_client(srv.url, timeout_ms=2000))
    t0 = time.perf_counter()
    eid, future = wf.book(req())
    book_ms = (time.perf_counter() - t0) * 1000
    assert book_ms < 300
    assert rows(cfg.db_path, "SELECT pc_eid FROM openemr_postcalendar_events") == [{"pc_eid": eid}]
    assert rows(cfg.db_path, "SELECT * FROM noshow_risk_prediction") == []  # AI still busy
    result = future.result(timeout=10)
    assert result.decision.source == "AI"


def test_tc16_stored_metadata(cfg, service, http_client, workflow):
    srv = service(CountingModel(score=0.62))
    eid, result = book_and_wait(workflow(http_client(srv.url)), req())
    [row] = rows(cfg.db_path, "SELECT * FROM noshow_risk_prediction")
    assert UUID.match(row["request_id"])
    assert row["pc_eid"] == eid
    assert (row["score"], row["band"], row["source"]) == (0.62, "HIGH", "AI")
    assert row["model_version"] == "mock-0.1"
    assert row["latency_ms"] > 0
    assert (row["fallback_used"], row["needs_review"]) == (0, 0)
    assert row["reminder_priority"] == "PRIORITY"
    assert row["created_at"]
    assert rows(cfg.db_path, "SELECT version FROM ai_model_version WHERE is_active = 1") == [
        {"version": "mock-0.1"}
    ]
    # the same request_id links the DB row, the scheduler log and the service log
    _, sched = read_log(cfg.log_dir)
    _, svc = read_log(cfg.log_dir, "risk_service.jsonl")
    assert row["request_id"] in {r.get("request_id") for r in sched if r["event"] == "assessment"}
    assert row["request_id"] in {r.get("request_id") for r in svc if r["event"] == "score"}


def test_tc17_safe_logs(cfg, service, http_client, workflow):
    secret = "Jane Doe 0300-1234567 DOB 1990-04-01"
    srv = service(CountingModel(score=0.3))
    wf = workflow(http_client(srv.url))
    book_and_wait(wf, req(pid="P-777", hometext=secret))
    for name in ("scheduler.jsonl", "risk_service.jsonl"):
        text, records = read_log(cfg.log_dir, name)
        assert records, f"{name} is empty"
        assert all(set(r) <= ALLOWED_FIELDS | {"ts"} for r in records)
        assert secret not in text and "Jane" not in text
        assert "P-777" not in text  # patient id is not logged either
    with pytest.raises(ValueError):
        log_event(cfg.log_dir, "scheduler.jsonl", event="x", fname="Jane")


def test_tc18_review_decision_saved(cfg, service, http_client, workflow):
    from scheduler.access import User
    from scheduler.review_service import ReviewService

    srv = service(CountingModel(score=0.22))  # inside the review zone of 0.20
    book_and_wait(workflow(http_client(srv.url)), req())
    [review] = rows(cfg.db_path, "SELECT * FROM ai_review_log")
    assert review["decision"] is None

    from data_access.db import connect

    with connect(cfg.db_path) as conn:
        ReviewService(conn).record_decision(User("u-7", "clinician"), review["id"], "CONFIRM")
    [saved] = rows(cfg.db_path, "SELECT * FROM ai_review_log")
    assert (saved["decision"], saved["reviewer_id"]) == ("CONFIRM", "u-7")
    assert saved["reviewed_at"]


def test_tc19_existing_rows_unchanged(cfg, service, http_client, workflow):
    for i, status in enumerate(["@", "?", "x"]):
        seed(cfg.db_path, pid=f"P-{i}", date="2026-04-0" + str(i + 1), status=status)
    srv = service(CountingModel(score=0.3))
    wf = workflow(http_client(srv.url))
    eid1, _ = book_and_wait(wf, req(start="09:00"))
    events_before = rows(cfg.db_path, "SELECT * FROM openemr_postcalendar_events")
    preds_before = rows(cfg.db_path, "SELECT * FROM noshow_risk_prediction")

    book_and_wait(wf, req(start="10:00", pid="P-2"))
    wf.assess(eid1)  # re-score an existing appointment

    events_after = rows(cfg.db_path, "SELECT * FROM openemr_postcalendar_events")
    preds_after = rows(cfg.db_path, "SELECT * FROM noshow_risk_prediction")
    assert events_after[: len(events_before)] == events_before
    assert len(events_after) == len(events_before) + 1
    assert preds_after[: len(preds_before)] == preds_before  # appended, never overwritten
    assert len(preds_after) == len(preds_before) + 2
