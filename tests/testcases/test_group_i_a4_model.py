"""Group I - Assignment 4 tests for the trained V2 model (TC-40..TC-44).

Tests that need the real Kaggle-trained artifact (data/models/gbm.joblib, its manifest in
eval/results/ and data/features.csv) skip with a clear reason when those files have not
been produced (python -m training.prepare_data && python -m training.train &&
python -m eval.evaluate). The other checks use small fixtures written by the test itself.
"""

from __future__ import annotations

import math
import time
from dataclasses import replace
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from config.settings import REPO_ROOT
from risk_service.activation_gate import evaluate_activation_gate, manifest_path
from risk_service.app import create_app
from risk_service.features import FeatureVector
from risk_service.models.gbm import ARTIFACT_NAME, GBMModel
from risk_service.validator import InputValidationError, validate_features, validate_score
from tests.testcases.helpers import DEAD_URL, book_and_wait, req, rows, seed

REAL_MODEL_DIR = REPO_ROOT / "data" / "models"
REAL_EVAL_DIR = REPO_ROOT / "eval" / "results"
FEATURES_CSV = REPO_ROOT / "data" / "features.csv"
CASES_CSV = REPO_ROOT / "eval" / "a4_test_cases.csv"
needs_model = pytest.mark.skipif(
    not (REAL_MODEL_DIR / ARTIFACT_NAME).exists(),
    reason="needs data/models/gbm.joblib (run python -m training.train)",
)
needs_features = pytest.mark.skipif(
    not FEATURES_CSV.exists(),
    reason="needs data/features.csv (run python -m training.prepare_data)",
)

BASE = dict(
    lead_days=7.0,
    weekday=2.0,
    hour_of_day=9.0,
    month=5.0,
    same_day_booking=0.0,
    prior_appointments=2.0,
    prior_noshows=1.0,
    prior_noshow_rate=0.5,
    prior_cancellations=0.0,
    days_since_last_appt=30.0,
    last_appt_was_noshow=1.0,
    provider_noshow_rate=0.1,
    provider_appts_same_day=10.0,
    patient_appts_same_day=1.0,
)


def fv(**changes) -> FeatureVector:
    return FeatureVector(**{**BASE, **changes})


class SpyModel:
    """Wraps a model and counts predict() calls."""

    def __init__(self, inner, delay_ms: int = 0) -> None:
        self.inner = inner
        self.version = inner.version
        self.artifact_path = getattr(inner, "artifact_path", None)
        self.delay_ms = delay_ms
        self.calls = 0

    def predict(self, features: FeatureVector) -> float:
        self.calls += 1
        if self.delay_ms:
            time.sleep(self.delay_ms / 1000)
        return self.inner.predict(features)


class FixedProba:
    """Picklable stand-in estimator that returns a fixed predict_proba row (TC-42)."""

    def __init__(self, row: list[float]) -> None:
        self.row = row

    def predict_proba(self, x):
        return np.array([self.row] * len(x))


def gbm_settings(cfg, model_dir: Path, eval_dir: Path):
    return replace(cfg, active_model="gbm", model_dir=str(model_dir), eval_dir=str(eval_dir))


# --------------------------------------------------------------------------- TC-40


@needs_model
def test_tc40_trained_model_boundary_values(cfg):
    """RQ-15 / RQ-12: the trained model at the edges of the valid input range."""
    model = SpyModel(GBMModel(REAL_MODEL_DIR))
    assert model.version.startswith("gbm-a4-")
    lows = fv(
        lead_days=0.0,
        same_day_booking=1.0,
        prior_appointments=0.0,
        prior_noshows=0.0,
        prior_noshow_rate=0.0,
        days_since_last_appt=-1.0,
        last_appt_was_noshow=0.0,
    )
    for features in (
        lows,
        fv(lead_days=730.0),
        fv(prior_appointments=28.0, prior_noshows=28.0, prior_noshow_rate=1.0),
    ):
        score = validate_score(model.predict(validate_features(features)))
        assert 0.0 <= score <= 1.0
    calls = model.calls
    with pytest.raises(InputValidationError):
        validate_features(fv(lead_days=731.0))  # one past the validator maximum
    assert model.calls == calls  # rejected before the model

    # I2 defaults: hour_of_day and the two provider features were constant in training,
    # so the trained model must give the same score whatever they are at serving time.
    ref = model.predict(fv(hour_of_day=0.0))
    for change in (
        {"hour_of_day": 23.0},
        {"provider_noshow_rate": 0.9},
        {"provider_appts_same_day": 40.0},
    ):
        assert model.predict(fv(**change)) == ref, change


@needs_model
def test_tc40b_boundary_through_service_with_gate(cfg):
    """Same boundaries end-to-end: real artifact + real manifest pass the RQ-08 gate."""
    settings = gbm_settings(cfg, REAL_MODEL_DIR, REAL_EVAL_DIR)
    app = create_app(settings)
    assert app.state.gate.allowed, app.state.gate.reason
    client = TestClient(app)
    e0 = seed(cfg.db_path, date="2026-04-30", booked="2026-04-30 08:00:00")  # lead 0
    e730 = seed(cfg.db_path, date="2028-04-29", booked="2026-04-30 08:00:00")  # lead 730
    e731 = seed(cfg.db_path, date="2028-04-30", booked="2026-04-30 08:00:00")  # lead 731
    for eid in (e0, e730):
        resp = client.post("/score", json={"eid": eid})
        assert resp.status_code == 200
        assert 0.0 <= resp.json()["score"] <= 1.0
        assert resp.json()["model_version"].startswith("gbm-a4-")
    assert client.post("/score", json={"eid": e731}).status_code == 422


# --------------------------------------------------------------------------- TC-41


@pytest.mark.parametrize(
    "changes",
    [
        {"lead_days": math.nan},
        {"lead_days": math.inf},
        {"lead_days": -1.0},
        {"weekday": 7.0},
        {"month": 0.0},
        {"prior_noshow_rate": 1.5},
        {"prior_noshows": 3.0, "prior_appointments": 2.0},
        {"days_since_last_appt": -2.0},
    ],
    ids=["nan", "inf", "neg-lead", "weekday-7", "month-0", "rate-1.5", "noshows>appts", "dsl-2"],
)
def test_tc41_invalid_feature_input_rejected_before_model(changes):
    """RQ-12: an invalid FeatureVector never reaches the V2 model."""
    model = SpyModel(GBMModel(REAL_MODEL_DIR))
    with pytest.raises(InputValidationError):
        model.predict(validate_features(fv(**changes)))
    assert model.calls == 0


# --------------------------------------------------------------------------- TC-42


@pytest.mark.parametrize(
    "row, error",
    [
        ([-0.2, 1.2], "ai_output_invalid"),
        ([0.5, math.nan], "ai_output_invalid"),
        ([1.0], "model_unavailable"),  # wrong shape: only one column
    ],
    ids=["above-1", "nan", "wrong-shape"],
)
def test_tc42_malformed_gbm_output_blocked(cfg, tmp_path, row, error):
    """RQ-14 / RQ-11: a GBM artifact that answers out of contract is never used."""
    model_dir = tmp_path / "bad_models"
    model_dir.mkdir()
    joblib.dump({"model": FixedProba(row), "version": "gbm-bad-fixture"}, model_dir / ARTIFACT_NAME)
    model = GBMModel(model_dir)
    eid = seed(cfg.db_path)
    client = TestClient(create_app(cfg, model=model))  # injected: tests the output checks
    resp = client.post("/score", json={"eid": eid})
    assert resp.status_code == 503
    assert resp.json()["detail"]["error"] == error
    assert rows(cfg.db_path, "SELECT COUNT(*) AS n FROM noshow_risk_prediction") == [{"n": 0}]


def test_tc42b_out_of_range_output_falls_back_and_is_reviewed(
    cfg, tmp_path, service, http_client, workflow
):
    """End-to-end: the scheduler keeps the rule and queues ai_output_invalid for review."""
    model_dir = tmp_path / "bad_models"
    model_dir.mkdir()
    joblib.dump({"model": FixedProba([-0.2, 1.2]), "version": "gbm-bad"}, model_dir / ARTIFACT_NAME)
    srv = service(GBMModel(model_dir))
    _, result = book_and_wait(workflow(http_client(srv.url)), req())
    assert result.decision.source == "RULE"
    assert result.decision.fallback_used is True
    assert result.decision.review_reason == "ai_output_invalid"
    stored = rows(cfg.db_path, "SELECT score, source FROM noshow_risk_prediction")
    assert stored == [{"score": None, "source": "RULE"}]


# --------------------------------------------------------------------------- TC-43


@needs_model
def test_tc43_slow_trained_model_times_out_to_rule(cfg, service, http_client, workflow):
    """RQ-06 / RQ-07 / RQ-11: V2 slower than the 300 ms budget -> rule, booking saved."""
    slow = SpyModel(GBMModel(REAL_MODEL_DIR), delay_ms=1000)
    srv = service(slow)
    start = time.perf_counter()
    eid, result = book_and_wait(workflow(http_client(srv.url, timeout_ms=300)), req())
    assert eid > 0
    assert result.decision.source == "RULE"
    assert result.decision.fallback_used is True
    assert result.decision.needs_review is False  # plain unavailability is not reviewed
    assert result.round_trip_ms < 600
    assert time.perf_counter() - start < 5
    assert rows(cfg.db_path, "SELECT COUNT(*) AS n FROM openemr_postcalendar_events") == [{"n": 1}]


def test_tc43b_rejected_or_broken_model_falls_back(cfg, tmp_path, http_client, workflow):
    """RQ-08 / RQ-11: gate rejection, a corrupt artifact and a dead service all give RULE."""
    # (a) artifact with no evaluation manifest -> gate REJECTED -> 503 model_not_activated
    model_dir, eval_dir = tmp_path / "m", tmp_path / "e"
    model_dir.mkdir()
    joblib.dump(
        {"model": FixedProba([0.1, 0.9]), "version": "gbm-unevaluated"}, model_dir / ARTIFACT_NAME
    )
    app = create_app(gbm_settings(cfg, model_dir, eval_dir))
    assert not app.state.gate.allowed
    assert app.state.gate.reason == "no evaluation manifest"
    eid = seed(cfg.db_path)
    resp = TestClient(app).post("/score", json={"eid": eid})
    assert resp.status_code == 503
    assert resp.json()["detail"]["error"] == "model_not_activated"
    assert rows(cfg.db_path, "SELECT version, is_active FROM ai_model_version") == [
        {"version": "gbm-unevaluated", "is_active": 0}
    ]

    # (b) corrupt artifact: the service must still start, refuse to score, and not activate
    (model_dir / ARTIFACT_NAME).write_bytes(b"not a joblib file")
    app = create_app(gbm_settings(cfg, model_dir, eval_dir))
    assert not app.state.gate.allowed
    assert TestClient(app).post("/score", json={"eid": eid}).status_code == 503

    # (c) service unreachable -> booking saved, rule decides
    _, result = book_and_wait(workflow(http_client(DEAD_URL)), req(start="10:00"))
    assert (result.decision.source, result.decision.fallback_used) == ("RULE", True)


# --------------------------------------------------------------------------- TC-44


def _toy_raw() -> pd.DataFrame:
    """Hand-made rows (test fixture, not evaluation data) for the leakage rules."""
    rows_ = [
        # pid, appt id, scheduled (booking moment), appointment day, no-show
        (1, 11, "2016-05-01T08:00:00Z", "2016-05-01T00:00:00Z", "Yes"),  # A: same-day no-show
        (1, 12, "2016-05-01T09:00:00Z", "2016-05-10T00:00:00Z", "No"),  # B: booked day of A
        (1, 13, "2016-05-02T08:00:00Z", "2016-05-05T00:00:00Z", "Yes"),  # C: booked after A
        (1, 14, "2016-04-20T08:00:00Z", "2016-05-08T00:00:00Z", "Yes"),  # D: after C's booking
        (1, 15, "2016-05-02T10:00:00Z", "2016-05-05T00:00:00Z", "No"),  # E: same day as C
    ]
    return pd.DataFrame(
        rows_, columns=["PatientId", "AppointmentID", "ScheduledDay", "AppointmentDay", "No-show"]
    )


def test_tc44_leakage_rules_in_prepare_data(tmp_path):
    """RQ-15 / RQ-08: history = outcomes known at booking time only; label never used."""
    from training import prepare_data as pdp

    csv = tmp_path / "toy.csv"
    _toy_raw().to_csv(csv, index=False)
    raw, _ = pdp.drop_invalid(pdp.load_raw(csv))
    feats = pdp.build_features(raw).set_index("source_row")
    # B was booked on A's day: A's outcome was not known yet -> no history
    assert feats.loc[1, "prior_appointments"] == 0 and feats.loc[1, "prior_noshows"] == 0
    # C was booked the day after A: A (no-show) counts; D (on 05-08) and E do not
    assert feats.loc[2, "prior_appointments"] == 1 and feats.loc[2, "prior_noshows"] == 1
    assert feats.loc[2, "last_appt_was_noshow"] == 1
    # same-day count only includes bookings already made: C (08:00) sees 1, E (10:00) sees 2
    assert feats.loc[2, "patient_appts_same_day"] == 1
    assert feats.loc[4, "patient_appts_same_day"] == 2
    # flipping the target's own label must not change its features
    flipped = _toy_raw()
    flipped.loc[2, "No-show"] = "No"
    flipped.to_csv(csv, index=False)
    raw2, _ = pdp.drop_invalid(pdp.load_raw(csv))
    feats2 = pdp.build_features(raw2).set_index("source_row")
    cols = FeatureVector.names()
    assert feats.loc[2, cols].equals(feats2.loc[2, cols])
    # I2 defaults are constant
    assert set(feats["hour_of_day"]) == {0.0}
    assert set(feats["provider_noshow_rate"]) == {0.0}
    assert set(feats["provider_appts_same_day"]) == {1.0}


@needs_features
def test_tc44b_grouped_split_and_test_cases_held_out():
    """Seed-42 PatientId split: no patient in two splits; all 30 cases from test patients."""
    feats = pd.read_csv(FEATURES_CSV)
    assert (feats.groupby("patient_key")["split"].nunique() == 1).all()
    cases = pd.read_csv(CASES_CSV)
    assert len(cases) == 30
    rows_ = cases["source"].str.extract(r"CSV data row (\d+)")[0].astype(int)
    split = feats.set_index("source_row").loc[rows_, "split"]
    assert set(split) == {"test"}
    assert not {"patient_key", "PatientId", "AppointmentID"} & set(cases.columns)


@needs_features
@needs_model
def test_tc44c_training_and_evaluation_reproducible(tmp_path):
    """Retraining with seed 42 gives the same version and identical scores; the stored
    manifest matches the artifact and the gate decision is reproducible."""
    from training import train as tr

    model, _ = tr.train(FEATURES_CSV)
    stored = joblib.load(REAL_MODEL_DIR / ARTIFACT_NAME)
    version = tr.make_version(tr.data_fingerprint(FEATURES_CSV))
    assert version == stored["version"]
    cases = pd.read_csv(CASES_CSV)[FeatureVector.names()].to_numpy(dtype=float)
    assert np.array_equal(
        model.predict_proba(cases)[:, 1], stored["model"].predict_proba(cases)[:, 1]
    )
    decisions = [
        evaluate_activation_gate("gbm", version, REAL_MODEL_DIR / ARTIFACT_NAME, REAL_EVAL_DIR)
        for _ in range(2)
    ]
    assert decisions[0] == decisions[1]
    assert manifest_path(REAL_EVAL_DIR, version).exists()
