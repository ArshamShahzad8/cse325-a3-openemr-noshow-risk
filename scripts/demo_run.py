"""One full booking: save -> score -> policy -> store -> print.

Starts the real FastAPI risk service on a local port, calls it through HttpRiskClient
(300 ms timeout), and prints what was stored. Uses a fresh SQLite DB (data/demo.db).

Examples:
  python -m scripts.demo_run                      # mock model, score 0.30
  python -m scripts.demo_run --mock-score 0.62    # HIGH band
  python -m scripts.demo_run --mock-delay-ms 800  # service too slow -> RULE fallback
  python -m scripts.demo_run --no-service         # service down -> RULE fallback

The default model is the MOCK model: its score is a configured constant, not a prediction.
"""

from __future__ import annotations

import argparse
import json
import secrets
import time
from dataclasses import replace
from pathlib import Path

from config.settings import REPO_ROOT, get_settings
from data_access.db import connect, init_db
from data_access.repositories import AppointmentRepository
from risk_service.app import create_app
from risk_service.server import BackgroundServer
from scheduler.booking_service import AppointmentRequest
from scheduler.risk_client import HttpRiskClient
from scheduler.workflow import BookingWorkflow

PATIENT = "P-1001"  # opaque synthetic id, no names
PROVIDER = "DR-07"


def seed_history(db_path: str) -> None:
    with connect(db_path) as conn:
        init_db(conn)
        repo = AppointmentRepository(conn)
        repo.insert(PATIENT, PROVIDER, "2026-01-12", "09:00:00", "2026-01-02 10:00:00", "@")
        repo.insert(PATIENT, PROVIDER, "2026-02-03", "10:30:00", "2026-01-20 11:00:00", "?")
        repo.insert(PATIENT, PROVIDER, "2026-02-24", "15:00:00", "2026-02-20 09:15:00", "x")
        repo.insert("P-2002", PROVIDER, "2026-02-24", "09:00:00", "2026-02-10 08:00:00", ">")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=str(REPO_ROOT / "data" / "demo.db"))
    parser.add_argument("--mock-score", type=float, default=None)
    parser.add_argument("--mock-delay-ms", type=int, default=None)
    parser.add_argument("--no-service", action="store_true")
    args = parser.parse_args()

    db = Path(args.db)
    if db.exists():
        db.unlink()
    settings = get_settings()
    settings = replace(
        settings,
        db_path=str(db),
        mock_score=settings.mock_score if args.mock_score is None else args.mock_score,
        mock_delay_ms=settings.mock_delay_ms if args.mock_delay_ms is None else args.mock_delay_ms,
        # one random key per demo run so the API key check is exercised; never printed
        risk_api_key=settings.risk_api_key or secrets.token_urlsafe(24),
    )
    seed_history(settings.db_path)

    server = None
    if args.no_service:
        url = "http://127.0.0.1:9"  # nothing listens here
    else:
        server = BackgroundServer(create_app(settings)).start()
        url = server.url

    client = HttpRiskClient(
        url,
        timeout_ms=settings.risk_timeout_ms,
        log_dir=settings.log_dir,
        api_key=settings.risk_api_key,
    )
    workflow = BookingWorkflow(
        settings.db_path, client, settings.log_dir, ai_enabled=settings.ai_enabled
    )
    req = AppointmentRequest(
        pc_pid=PATIENT,
        pc_aid=PROVIDER,
        pc_eventDate="2026-03-20",
        pc_startTime="10:00",
        pc_time="2026-03-02 09:00:00",
        pc_hometext="follow-up visit",  # free text: stored, stripped before the AI call
    )
    try:
        t0 = time.perf_counter()
        eid, future = workflow.book(req)
        booking_ms = (time.perf_counter() - t0) * 1000.0
        print(f"[1] booking saved: eid={eid}  (book() returned in {booking_ms:.1f} ms)")
        result = future.result(timeout=10)
    finally:
        workflow.shutdown()
        client.close()
        if server:
            server.stop()

    if result is None:
        print("[2] assessment failed (see logs/scheduler.jsonl); booking is unaffected")
        return 1
    d = result.decision
    print(f"[2] risk service url={url} active_model={settings.active_model}")
    print(f"[3] decision: {json.dumps(d.__dict__)}")
    print(
        f"[4] stored prediction_id={result.prediction_id} round_trip_ms={result.round_trip_ms} "
        f"review_logged={result.review_logged} "
        f"overbooking_suggestion_id={result.overbooking_suggestion_id}"
    )
    with connect(settings.db_path) as conn:
        row = conn.execute(
            "SELECT pc_eid, score, band, source, model_version, fallback_used, needs_review "
            "FROM noshow_risk_prediction WHERE id = ?",
            (result.prediction_id,),
        ).fetchone()
    print(f"[5] noshow_risk_prediction row: {dict(row)}")
    print(f"[6] log file: {Path(settings.log_dir) / 'scheduler.jsonl'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
