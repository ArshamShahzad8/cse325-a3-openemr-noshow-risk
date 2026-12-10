"""Group A - input validation (TC-01..TC-05)."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from data_access.db import connect
from data_access.repositories import AppointmentRepository
from risk_service.app import create_app
from scheduler.booking_service import BookingService, BookingValidationError
from tests.testcases.helpers import CountingModel, req, rows, seed


def test_tc01_valid_booking_accepted_and_stored(cfg):
    """A valid booking passes validate() and is stored with a normalised start time."""
    r = req(start="9:05")
    with connect(cfg.db_path) as conn:
        svc = BookingService(conn)
        assert svc.validate(r) == []
        eid = svc.insert(r)
        row = AppointmentRepository(conn).get(eid)
    assert eid > 0
    assert (row.pc_pid, row.pc_aid, row.pc_eventDate) == ("P-1", "DR-1", "2026-05-04")
    assert row.pc_startTime == "09:05:00"
    assert row.pc_apptstatus == "-"


@pytest.mark.parametrize("field", ["pc_pid", "pc_aid"])
def test_tc02_missing_required_field_rejected(cfg, field):
    """Blank patient or provider id is rejected and nothing is inserted."""
    r = replace(req(), **{field: "   "})
    with connect(cfg.db_path) as conn:
        with pytest.raises(BookingValidationError) as err:
            BookingService(conn).insert(r)
    assert f"{field} is required" in err.value.errors
    assert rows(cfg.db_path, "SELECT * FROM openemr_postcalendar_events") == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("pc_eventDate", "2026-02-30"),  # impossible date
        ("pc_eventDate", "04/05/2026"),  # wrong format
        ("pc_startTime", "25:00"),
        ("pc_startTime", "9am"),
        ("pc_time", "yesterday"),
        ("pc_eventDate", "2026-04-01"),  # before the booking date
    ],
)
def test_tc03_invalid_format_rejected(cfg, field, value):
    """Malformed dates/times and appointments in the past are rejected, nothing stored."""
    with connect(cfg.db_path) as conn:
        errors = BookingService(conn).validate(replace(req(), **{field: value}))
    assert errors, f"{field}={value!r} should be rejected"
    assert rows(cfg.db_path, "SELECT * FROM openemr_postcalendar_events") == []


def test_tc04_double_booking_rejected(cfg):
    """Same provider + date + slot is rejected; other provider or a cancelled slot is fine."""
    with connect(cfg.db_path) as conn:
        svc = BookingService(conn)
        svc.insert(req(start="09:00"))
        assert "provider already has an appointment in this slot" in svc.validate(
            req(start="09:00:00", pid="P-2")
        )
        assert svc.validate(req(start="09:00", aid="DR-2")) == []
    seed(cfg.db_path, aid="DR-3", start="10:00:00", status="x")  # cancelled
    with connect(cfg.db_path) as conn:
        assert BookingService(conn).validate(req(start="10:00", aid="DR-3")) == []


@pytest.mark.parametrize(
    "payload",
    [{"eid": 0}, {"eid": -1}, {"eid": "1"}, {"eid": 1.5}, {"eid": True}, {}, {"eid": None}],
)
def test_tc05_score_api_rejects_invalid_eid(cfg, payload):
    """POST /score rejects malformed eids with 422 before the model is called."""
    model = CountingModel()
    client = TestClient(create_app(cfg, model=model))
    resp = client.post("/score", json=payload)
    assert resp.status_code == 422
    assert "score" not in resp.json()
    assert model.calls == 0


def test_tc05b_score_api_unknown_eid_is_404(cfg):
    model = CountingModel()
    client = TestClient(create_app(cfg, model=model))
    assert client.post("/score", json={"eid": 999_999}).status_code == 404
    assert model.calls == 0
