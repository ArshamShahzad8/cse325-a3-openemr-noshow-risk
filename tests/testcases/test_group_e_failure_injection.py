"""Group E - failure injection (TC-20..TC-25)."""

import math
import secrets
import time
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from data_access.db import connect
from risk_service.app import create_app
from scheduler.access import User
from scheduler.admin_service import AdminService
from scheduler.risk_client import HttpRiskClient
from tests.testcases.helpers import (
    DEAD_URL,
    CountingModel,
    book_and_wait,
    read_log,
    req,
    rows,
    seed,
)


def test_tc20_service_down_falls_back_and_booking_saved(cfg, http_client, workflow):
    eid, result = book_and_wait(workflow(http_client(DEAD_URL)), req())
    assert rows(cfg.db_path, "SELECT pc_eid FROM openemr_postcalendar_events") == [{"pc_eid": eid}]
    assert (result.decision.source, result.decision.fallback_used) == ("RULE", True)
    assert result.round_trip_ms < 1500
    [pred] = rows(cfg.db_path, "SELECT score, source FROM noshow_risk_prediction")
    assert pred == {"score": None, "source": "RULE"}


def test_tc21_slow_service_falls_back_within_timeout(cfg, service, http_client, workflow):
    srv = service(CountingModel(score=0.9, delay_ms=1000))
    eid, result = book_and_wait(workflow(http_client(srv.url, timeout_ms=300)), req())
    assert eid > 0
    assert result.decision.source == "RULE"
    assert result.round_trip_ms < 600

    # I9: the service finishes later; its result must be logged as late_discarded, never as
    # a normal AI "score" event that could be read as the answer the scheduler used.
    deadline = time.monotonic() + 5
    mine: list[dict] = []
    while time.monotonic() < deadline and not mine:
        _, svc = read_log(cfg.log_dir, "risk_service.jsonl")
        mine = [r for r in svc if r.get("request_id") == result.request_id]
        time.sleep(0.05)
    assert [r["event"] for r in mine] == ["late_discarded"], mine
    assert mine[0]["error_type"] == "ClientTimeoutExceeded"
    assert mine[0]["latency_ms"] > 300
    assert "score" not in mine[0] and "band" not in mine[0] and "source" not in mine[0]

    # a request answered within the client's budget is still logged as a normal score
    fast = service(CountingModel(score=0.9))
    _, ok = book_and_wait(workflow(http_client(fast.url, timeout_ms=300)), req(start="11:00"))
    assert ok.decision.source == "AI"
    _, svc = read_log(cfg.log_dir, "risk_service.jsonl")
    assert [r["event"] for r in svc if r.get("request_id") == ok.request_id] == ["score"]


@pytest.mark.parametrize(
    ("start", "booked", "date"),
    [
        ("", "2026-04-30 08:00:00", "2026-05-04"),  # missing start time
        ("09:00:00", "not-a-date", "2026-05-04"),  # broken booking timestamp
        ("09:00:00", "2026-04-30 08:00:00", "2026-13-45"),  # impossible date
    ],
    ids=["no-start-time", "bad-pc_time", "bad-event-date"],
)
def test_tc22_partial_input_bypassing_first_check_is_rejected(cfg, start, booked, date):
    """A row written without BookingService validation must be stopped by the service's
    own input check (422), not crash as a model failure, and never reach the model."""
    eid = seed(cfg.db_path, start=start, booked=booked, date=date)
    model = CountingModel(score=0.3)
    resp = TestClient(create_app(cfg, model=model)).post("/score", json={"eid": eid})
    assert resp.status_code == 422
    assert model.calls == 0


def test_tc23_rule_violating_output_blocked(cfg, service, http_client, workflow):
    """Invalid model output is never used: the rule decides (fallback kept) AND the case is
    flagged for human review with review_reason 'ai_output_invalid' (A3 decision; differs
    from A1 F4). Ordinary unavailability (service down) is NOT flagged."""
    # (a) model returns 1.7 -> service refuses, scheduler falls back, 1.7 is never stored
    srv = service(CountingModel(score=1.7))
    _, result = book_and_wait(workflow(http_client(srv.url)), req())
    assert result.decision.source == "RULE"
    assert result.decision.fallback_used is True
    assert result.decision.needs_review is True
    assert result.decision.review_reason == "ai_output_invalid"
    assert all(
        r["score"] is None for r in rows(cfg.db_path, "SELECT score FROM noshow_risk_prediction")
    )
    _, svc = read_log(cfg.log_dir, "risk_service.jsonl")
    assert any(r.get("error_type") == "OutputValidationError" for r in svc)

    # (b) NaN from the model is refused too
    eid = seed(cfg.db_path, start="11:00:00")
    nan_app = TestClient(create_app(cfg, model=CountingModel(score=math.nan)))
    assert nan_app.post("/score", json={"eid": eid}).status_code == 503

    # (c) a (compromised/buggy) service answering out-of-contract is rejected by the client,
    #     and the booking that got such an answer is flagged for review
    bad_bodies = [
        {"score": 1.7, "band_hint": "HIGH", "model_version": "x", "latency_ms": 1},
        {"score": -0.1, "band_hint": "LOW", "model_version": "x", "latency_ms": 1},
        {"score": 0.5, "band_hint": "PURPLE", "model_version": "x", "latency_ms": 1},
    ]
    for i, body in enumerate(bad_bodies):
        transport = httpx.MockTransport(lambda request, b=body: httpx.Response(200, json=b))
        client = HttpRiskClient(
            "http://risk.test",
            client=httpx.Client(base_url="http://risk.test", transport=transport),
            log_dir=cfg.log_dir,
        )
        assert client.score(1) is None, body
        _, flagged = book_and_wait(workflow(client), req(start=f"{12 + i}:00"))
        assert (flagged.decision.source, flagged.decision.needs_review) == ("RULE", True), body
        assert flagged.decision.review_reason == "ai_output_invalid", body

    # (d) contrast: the service simply being down is a fallback WITHOUT review
    _, down = book_and_wait(workflow(http_client(DEAD_URL)), req(start="16:00"))
    assert (down.decision.source, down.decision.needs_review) == ("RULE", False)

    reviews = rows(cfg.db_path, "SELECT reason FROM ai_review_log")
    assert [r["reason"] for r in reviews] == ["ai_output_invalid"] * 4
    flagged_rows = rows(cfg.db_path, "SELECT * FROM noshow_risk_prediction WHERE needs_review = 1")
    assert len(flagged_rows) == 4 and all(r["source"] == "RULE" for r in flagged_rows)


def test_tc24_sensitive_field_rejected_and_not_logged(cfg, service, http_client):
    """Sensitive fields sent straight to the service are refused (not silently accepted),
    their values never logged; the scheduler client strips them before sending."""
    eid = seed(cfg.db_path)
    model = CountingModel(score=0.3)
    app = TestClient(create_app(cfg, model=model))
    payload = {"eid": eid, "fname": "Jane", "phone_cell": "0300-1234567", "DOB": "1990-04-01"}
    resp = app.post("/score", json=payload)
    assert resp.status_code == 422
    assert model.calls == 0
    assert "Jane" not in resp.text and "0300-1234567" not in resp.text  # not echoed back
    for name in ("scheduler.jsonl", "risk_service.jsonl"):
        text, _ = read_log(cfg.log_dir, name)
        assert "Jane" not in text and "0300-1234567" not in text and "1990-04-01" not in text

    # I10 / A1 F6: the refused attempt is logged (field names only) and flagged for an admin
    _, svc_records = read_log(cfg.log_dir, "risk_service.jsonl")
    refused = [r for r in svc_records if r["event"] == "sensitive_data_refused"]
    assert len(refused) == 1, svc_records
    assert refused[0]["masked_fields"] == ["DOB", "fname", "phone_cell"]
    incidents = rows(cfg.db_path, "SELECT * FROM admin_incident")
    assert len(incidents) == 1
    assert incidents[0]["kind"] == "sensitive_data_refused"
    assert incidents[0]["field_names"] == "DOB,fname,phone_cell"
    assert incidents[0]["status"] == "OPEN"
    assert "Jane" not in str(incidents[0])
    with connect(cfg.db_path) as conn:
        admin = AdminService(conn)
        open_ids = [i["id"] for i in admin.list_open_incidents(User("a-1", "admin"))]
        assert open_ids == [incidents[0]["id"]]
        with pytest.raises(PermissionError):
            admin.list_open_incidents(User("c-1", "clinician"))
    # an invalid eid alone is ordinary bad input, not a sensitive-data incident
    assert app.post("/score", json={"eid": "x"}).status_code == 422
    assert len(rows(cfg.db_path, "SELECT * FROM admin_incident")) == 1

    srv = service(CountingModel(score=0.3))
    result = http_client(srv.url).score(eid, context=payload)
    assert result is not None  # client sent only the eid, so the service accepted it


def test_tc25_wrong_api_key_rejected(cfg, service, http_client, workflow):
    key, wrong = secrets.token_hex(16), secrets.token_hex(16)
    settings = replace(cfg, risk_api_key=key)
    srv = service(CountingModel(score=0.3), settings=settings)
    eid = seed(cfg.db_path)

    assert httpx.post(f"{srv.url}/score", json={"eid": eid}, timeout=5).status_code == 401
    bad = httpx.post(f"{srv.url}/score", json={"eid": eid}, headers={"X-API-Key": wrong}, timeout=5)
    assert bad.status_code == 401
    good = httpx.post(f"{srv.url}/score", json={"eid": eid}, headers={"X-API-Key": key}, timeout=5)
    assert good.status_code == 200

    assert http_client(srv.url, api_key=wrong).score(eid) is None
    assert http_client(srv.url, api_key=key).score(eid) is not None
    _, result = book_and_wait(workflow(http_client(srv.url, api_key=wrong)), req(start="10:00"))
    assert result.decision.source == "RULE"
    for name in ("scheduler.jsonl", "risk_service.jsonl"):
        text, _ = read_log(cfg.log_dir, name)
        assert key not in text and wrong not in text
