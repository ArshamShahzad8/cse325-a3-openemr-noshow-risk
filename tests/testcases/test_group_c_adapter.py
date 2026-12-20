"""Group C - AI adapter / risk client (TC-09..TC-14)."""

import json
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from config.settings import get_settings
from risk_service.app import create_app
from scheduler.risk_client import HttpRiskClient, RiskResult
from tests.testcases.helpers import CountingModel, book_and_wait, req, rows, seed


def test_tc09_result_has_required_fields(cfg, service, http_client):
    srv = service(CountingModel(score=0.33))
    eid = seed(cfg.db_path)
    raw = httpx.post(f"{srv.url}/score", json={"eid": eid}, timeout=5)
    assert raw.status_code == 200
    assert set(raw.json()) == {"score", "band_hint", "model_version", "latency_ms"}

    result = http_client(srv.url).score(eid)
    assert isinstance(result, RiskResult)
    assert result.score == 0.33
    assert result.band_hint == "MEDIUM"
    assert result.model_version == "mock-0.1"
    assert isinstance(result.latency_ms, float) and result.latency_ms >= 0


def _write_logreg_bundle(model_dir: Path) -> None:
    import joblib
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    rng = np.random.default_rng(42)
    x = rng.random((200, 14))
    y = (x[:, 6] > 0.5).astype(int)
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": LogisticRegression().fit(x, y), "version": "logreg-test-fixture"},
        model_dir / "logreg.joblib",
    )


def test_tc10_provider_swap_via_active_model_only(cfg, tmp_path, monkeypatch):
    """Changing only the ACTIVE_MODEL config value swaps the model; no code change.
    (logreg uses a tiny fixture trained on random data - NOT a real model.)

    A4 change (RQ-08 activation gate repair, see docs/a4/regression_summary.csv): a
    non-mock model is served only if EVAL_DIR holds a passing evaluation manifest for its
    version. The A3 version of this test expected the un-evaluated logreg fixture to
    answer 200 and gbm-untrained to become the active row; both are now refused by the
    gate. The fixture manifest below is test data for the gate, not a real evaluation."""
    model_dir = tmp_path / "models"
    eval_dir = tmp_path / "eval"
    _write_logreg_bundle(model_dir)
    monkeypatch.setenv("DB_PATH", cfg.db_path)
    monkeypatch.setenv("LOG_DIR", cfg.log_dir)
    monkeypatch.setenv("MODEL_DIR", str(model_dir))
    monkeypatch.setenv("EVAL_DIR", str(eval_dir))
    eid = seed(cfg.db_path)

    def run(name):
        monkeypatch.setenv("ACTIVE_MODEL", name)
        client = TestClient(create_app(get_settings()))
        version = client.get("/health").json()["model_version"]
        return version, client.post("/score", json={"eid": eid})

    # mock is exempt from the gate (ALLOW_MOCK_MODEL default true)
    version, resp = run("mock")
    assert version == "mock-0.1"
    assert resp.status_code == 200 and 0.0 <= resp.json()["score"] <= 1.0

    # logreg artifact without an evaluation manifest -> rejected, caller falls back
    version, resp = run("logreg")
    assert version == "logreg-test-fixture"
    assert resp.status_code == 503
    assert resp.json()["detail"]["error"] == "model_not_activated"

    # the same artifact with a passing manifest -> served
    eval_dir.mkdir()
    (eval_dir / "logreg-test-fixture.json").write_text(
        json.dumps(
            {
                "model_version": "logreg-test-fixture",
                "roc_auc": 0.70,
                "pr_auc": 0.35,
                "brier_score": 0.15,
                "n_samples": 100,
            }
        )
    )
    version, resp = run("logreg")
    assert resp.status_code == 200 and 0.0 <= resp.json()["score"] <= 1.0

    # gbm without artifact -> rejected and never marked active
    version, resp = run("gbm")
    assert version == "gbm-untrained"
    assert resp.status_code == 503

    active = rows(cfg.db_path, "SELECT version FROM ai_model_version WHERE is_active = 1")
    assert active == [{"version": "logreg-test-fixture"}]
    rejected = rows(cfg.db_path, "SELECT version FROM ai_model_version WHERE is_active = 0")
    assert {"version": "gbm-untrained"} in rejected


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"band_hint": "LOW", "model_version": "x", "latency_ms": 1}),
        httpx.Response(
            200, json={"score": "abc", "band_hint": "LOW", "model_version": "x", "latency_ms": 1}
        ),
        httpx.Response(200, json={"score": 0.3, "band_hint": "LOW", "model_version": "x"}),
        httpx.Response(500, json={"detail": "boom"}),
    ],
    ids=["not-json", "list", "no-score", "score-not-number", "no-latency", "http-500"],
)
def test_tc11_malformed_response_returns_none(cfg, response):
    http = httpx.Client(
        base_url="http://risk.test", transport=httpx.MockTransport(lambda request: response)
    )
    client = HttpRiskClient("http://risk.test", client=http, log_dir=cfg.log_dir)
    assert client.score(1) is None


@pytest.mark.parametrize("score", [0.15, 0.20, 0.25, 0.40, 0.45, 0.50])
def test_tc12_score_within_005_of_threshold_goes_to_review(
    cfg, service, http_client, workflow, score
):
    srv = service(CountingModel(score=score))
    _, result = book_and_wait(workflow(http_client(srv.url)), req())
    assert result.decision.source == "AI"
    assert result.decision.needs_review is True
    reviews = rows(cfg.db_path, "SELECT * FROM ai_review_log")
    assert len(reviews) == 1 and reviews[0]["prediction_id"] == result.prediction_id


@pytest.mark.parametrize("score", [0.0, 0.14, 0.30, 0.51, 1.0])
def test_tc13_score_outside_review_zone_is_accepted(cfg, service, http_client, workflow, score):
    srv = service(CountingModel(score=score))
    _, result = book_and_wait(workflow(http_client(srv.url)), req())
    assert result.decision.source == "AI"
    assert result.decision.needs_review is False
    assert rows(cfg.db_path, "SELECT * FROM ai_review_log") == []


def test_tc14_timeout_300ms(cfg, service, http_client):
    model = CountingModel(score=0.3, delay_ms=1000)
    srv = service(model)
    eid = seed(cfg.db_path)
    client = http_client(srv.url, timeout_ms=300)

    t0 = time.perf_counter()
    assert client.score(eid) is None  # 1000 ms model > 300 ms timeout
    elapsed = time.perf_counter() - t0
    assert 0.25 <= elapsed < 0.6, f"gave up after {elapsed:.3f}s"

    model.delay_ms = 100  # well under the timeout
    assert client.score(eid) is not None
