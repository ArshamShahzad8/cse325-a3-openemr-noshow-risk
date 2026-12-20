"""Group G - non-functional (TC-31..TC-34)."""

import json
import math
import re
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from config.settings import REPO_ROOT
from data_access.db import connect
from tests.testcases.helpers import (
    CountingModel,
    read_log,
    req,
    rows,
    seed,
)

PERF_DIR = REPO_ROOT / "logs" / "perf"  # gitignored


def _write_perf(name: str, data: dict) -> None:
    PERF_DIR.mkdir(parents=True, exist_ok=True)
    (PERF_DIR / name).write_text(json.dumps(data, indent=2), encoding="utf-8")


def test_tc31_latency_p95_of_100_requests(cfg, service, http_client):
    srv = service(CountingModel(score=0.3))
    eid = seed(cfg.db_path)
    client = http_client(srv.url, timeout_ms=300)
    assert client.score(eid) is not None  # warm-up, not measured

    latencies, failures = [], 0
    for _ in range(100):
        t0 = time.perf_counter()
        if client.score(eid) is None:
            failures += 1
        latencies.append((time.perf_counter() - t0) * 1000)
    ordered = sorted(latencies)
    p95 = ordered[math.ceil(0.95 * len(ordered)) - 1]  # nearest-rank
    result = {
        "requests": 100,
        "failures": failures,
        "p50_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(p95, 3),
        "max_ms": round(ordered[-1], 3),
        "note": "client round trip, mock model, local uvicorn, single run",
    }
    _write_perf("tc31_latency.json", result)
    print("TC-31", result)
    assert failures == 0
    assert p95 < 300, result


def test_tc32_twenty_concurrent_requests(cfg, service, http_client, workflow):
    srv = service(CountingModel(score=0.7))
    client = http_client(srv.url, timeout_ms=300)

    # (a) 20 concurrent /score calls
    eids = [
        seed(cfg.db_path, pid=f"P-{i}", aid="DR-X", start=f"{8 + i // 4:02d}:{(i % 4) * 15:02d}:00")
        for i in range(20)
    ]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(client.score, eids))
    score_wall_ms = (time.perf_counter() - t0) * 1000
    assert all(r is not None for r in results), sum(r is None for r in results)

    # (b) 20 concurrent bookings into the same AM session
    wf = workflow(client)
    requests = [req(pid=f"Q-{i}", aid="DR-Y", start=f"09:{i * 2:02d}") for i in range(20)]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=20) as pool:
        booked = list(pool.map(wf.book, requests))
    book_wall_ms = (time.perf_counter() - t0) * 1000
    outcomes = [future.result(timeout=30) for _, future in booked]
    _write_perf(
        "tc32_concurrency.json",
        {
            "score_calls": 20,
            "score_wall_ms": round(score_wall_ms, 3),
            "bookings": 20,
            "book_wall_ms": round(book_wall_ms, 3),
            "ai_sourced": sum(o is not None and o.decision.source == "AI" for o in outcomes),
        },
    )
    assert all(o is not None for o in outcomes)
    assert len({eid for eid, _ in booked}) == 20
    assert all(o.decision.source == "AI" for o in outcomes)
    preds = rows(cfg.db_path, "SELECT * FROM noshow_risk_prediction")
    assert len(preds) == 20
    assert len(rows(cfg.db_path, "SELECT * FROM overbooking_suggestion")) == 1
    _, records = read_log(cfg.log_dir)
    assert not [r for r in records if r["event"] == "assessment_error"]


# Patterns are split so this file does not match itself.
SECRET_PATTERNS = {
    "aws_access_key": re.compile("AKIA" + "[0-9A-Z]{16}"),
    "sk_style_key": re.compile("sk-" + "[A-Za-z0-9]{32,}"),
    "github_token": re.compile("gh" + "p_[A-Za-z0-9]{36}"),
    "private_key": re.compile("-----BEGIN " + "[A-Z ]*PRIVATE KEY-----"),
    "assigned_secret": re.compile(
        r"(?i)\b(api[_-]?key|secret|password|passwd|token)\b\s*[:=]\s*['\"][^'\"\s]{12,}['\"]"
    ),
}


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    ).stdout


def _scan(text: str) -> list[str]:
    return [name for name, pattern in SECRET_PATTERNS.items() if pattern.search(text)]


def test_tc33_secret_scan_repo_and_history():
    findings = {}
    for path in _git("ls-files").splitlines():
        p = REPO_ROOT / path
        if p.suffix in {".py", ".md", ".txt", ".toml", ".sql", ".example", ".gitignore", ""}:
            hits = _scan(p.read_text(encoding="utf-8", errors="replace"))
            if hits:
                findings[path] = hits
    history_hits = _scan(_git("log", "-p", "--all", "--no-color"))
    assert findings == {}, findings
    assert history_hits == [], history_hits

    ever_tracked = set(_git("log", "--all", "--name-only", "--pretty=format:").split())
    assert ".env" not in ever_tracked
    # A4 change (docs/a4/regression_summary.csv): Assignment 4 must submit its de-identified
    # evaluation CSVs. Only these exact files are allowed; data/ CSVs (the Kaggle file and
    # features.csv), every other CSV, model artifacts and databases are still refused.
    a4_evaluation_csvs = {
        "eval/a4_test_cases.csv",
        "eval/a4_results.csv",
        "docs/a4/regression_summary.csv",
    }
    tracked_data = [f for f in ever_tracked if f.endswith((".joblib", ".csv", ".db"))]
    assert not [f for f in tracked_data if f not in a4_evaluation_csvs]
    for line in Path(REPO_ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            assert line.strip().endswith("="), f".env.example has a value: {line.split('=')[0]}"


def test_tc34_access_control_on_review_and_admin(cfg, service, http_client, workflow):
    from config.settings import load_policy_thresholds
    from scheduler.access import User
    from scheduler.admin_service import AdminService
    from scheduler.review_service import ReviewService
    from tests.testcases.helpers import book_and_wait

    srv = service(CountingModel(score=0.22))
    book_and_wait(workflow(http_client(srv.url)), req())
    [review] = rows(cfg.db_path, "SELECT * FROM ai_review_log")

    with connect(cfg.db_path) as conn:
        reviews, admin = ReviewService(conn), AdminService(conn)
        for role in ("receptionist", "unknown", ""):
            with pytest.raises(PermissionError):
                reviews.record_decision(User("u-1", role), review["id"], "CONFIRM")
        with pytest.raises(ValueError):
            reviews.record_decision(User("u-2", "clinician"), review["id"], "DELETE_EVERYTHING")
        for role in ("receptionist", "clinician"):
            with pytest.raises(PermissionError):
                admin.update_policy_setting(User("u-3", role), "high_threshold", 0.9)
        with pytest.raises(ValueError):  # admin, but medium >= high is refused
            admin.update_policy_setting(User("u-4", "admin"), "high_threshold", 0.10)
        admin.update_policy_setting(User("u-4", "admin"), "high_threshold", 0.50)
        assert load_policy_thresholds(conn).high == 0.50

    [after] = rows(cfg.db_path, "SELECT * FROM ai_review_log")
    assert after["decision"] is None  # every denied attempt left the row unchanged
