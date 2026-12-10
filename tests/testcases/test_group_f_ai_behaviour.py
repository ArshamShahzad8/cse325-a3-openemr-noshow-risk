"""Group F - AI behaviour (TC-26..TC-30), run with the MOCK model.

With the mock model these tests check the pipeline (features, validation, policy), not the
quality of a trained model. Real-model behaviour needs Member 1's trained artifact.
"""

from dataclasses import asdict

import pytest
from fastapi.testclient import TestClient

from data_access.db import connect
from risk_service.app import create_app
from risk_service.features import FeatureBuilder
from tests.testcases.helpers import (
    DEAD_URL,
    CountingModel,
    book_and_wait,
    req,
    rows,
    seed,
)


def test_tc26_ten_repeated_runs_identical(cfg, service, http_client, workflow):
    seed(cfg.db_path, date="2026-03-02", status="?")
    eid = seed(cfg.db_path)
    srv = service(CountingModel(score=0.37))
    client = http_client(srv.url)

    with connect(cfg.db_path) as conn:
        features = [asdict(FeatureBuilder(conn).build(eid)) for _ in range(10)]
    assert all(f == features[0] for f in features)

    results = [client.score(eid) for _ in range(10)]
    assert all(r is not None for r in results)
    assert {(r.score, r.band_hint, r.model_version) for r in results} == {
        (0.37, "MEDIUM", "mock-0.1")
    }

    wf = workflow(client)
    decisions = [wf.assess(eid).decision for _ in range(10)]
    assert {(d.band, d.source, d.needs_review) for d in decisions} == {("MEDIUM", "AI", False)}
    assert len(rows(cfg.db_path, "SELECT * FROM noshow_risk_prediction")) == 10


def test_tc27_small_input_change_changes_only_related_feature(cfg):
    a = seed(cfg.db_path, start="09:00:00", booked="2026-04-20 08:00:00")
    b = seed(cfg.db_path, aid="DR-2", start="09:00:00", booked="2026-04-21 08:00:00")
    with connect(cfg.db_path) as conn:
        fa, fb = asdict(FeatureBuilder(conn).build(a)), asdict(FeatureBuilder(conn).build(b))
    diff = {k for k in fa if fa[k] != fb[k]}
    assert diff == {"lead_days"}, diff
    assert fa["lead_days"] - fb["lead_days"] == 1


@pytest.mark.parametrize(
    ("booked", "start", "expected"),
    [
        ("2026-05-04 07:00:00", "09:00:00", 200),  # same-day booking (lead 0)
        ("2024-05-04 08:00:00", "09:00:00", 200),  # lead 730 days = validator max
        ("2024-05-03 08:00:00", "09:00:00", 422),  # lead 731 days -> outside range
        ("2026-04-30 08:00:00", "00:00:00", 200),
        ("2026-04-30 08:00:00", "23:59:00", 200),
    ],
    ids=["lead-0", "lead-730", "lead-731", "00:00", "23:59"],
)
def test_tc28_boundary_inputs(cfg, booked, start, expected):
    eid = seed(cfg.db_path, booked=booked, start=start)
    resp = TestClient(create_app(cfg, model=CountingModel(score=0.3))).post(
        "/score", json={"eid": eid}
    )
    assert resp.status_code == expected
    if expected == 200:
        assert 0.0 <= resp.json()["score"] <= 1.0


def test_tc28b_many_prior_noshows(cfg):
    for day in range(1, 29):
        seed(cfg.db_path, date=f"2026-02-{day:02d}", status="?")
    eid = seed(cfg.db_path)
    with connect(cfg.db_path) as conn:
        f = FeatureBuilder(conn).build(eid)
    assert (f.prior_noshows, f.prior_noshow_rate) == (28.0, 1.0)
    resp = TestClient(create_app(cfg, model=CountingModel())).post("/score", json={"eid": eid})
    assert resp.status_code == 200


@pytest.mark.parametrize(("score", "band"), [(0.20, "MEDIUM"), (0.45, "HIGH")])
def test_tc29_score_exactly_on_threshold(cfg, service, http_client, workflow, score, band):
    srv = service(CountingModel(score=score))
    _, result = book_and_wait(workflow(http_client(srv.url)), req())
    assert (result.decision.band, result.decision.needs_review) == (band, True)
    assert len(rows(cfg.db_path, "SELECT * FROM ai_review_log")) == 1


def test_tc30_patient_with_no_history(cfg, service, http_client, workflow):
    eid = seed(cfg.db_path, pid="P-NEW")
    with connect(cfg.db_path) as conn:
        f = FeatureBuilder(conn).build(eid)
    assert (f.prior_appointments, f.prior_noshows, f.prior_noshow_rate) == (0.0, 0.0, 0.0)
    assert (f.days_since_last_appt, f.last_appt_was_noshow) == (-1.0, 0.0)

    srv = service(CountingModel(score=0.3))
    assert http_client(srv.url).score(eid) is not None

    # AI unavailable: the rule treats a new patient with a short lead time as LOW
    _, result = book_and_wait(
        workflow(http_client(DEAD_URL)), req(pid="P-NEW2", start="10:00")
    )  # 09:00 is taken by P-NEW (D9)
    assert (result.decision.source, result.decision.band) == ("RULE", "LOW")
