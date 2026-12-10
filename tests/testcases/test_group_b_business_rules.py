"""Group B - business rules (TC-06..TC-08)."""

import pytest

from config.settings import PolicyThresholds, get_settings, load_policy_thresholds
from data_access.db import connect
from data_access.repositories import OverbookingRepository
from scheduler.policy_engine import decide
from tests.testcases.helpers import ScriptedClient, ai, book_and_wait, read_log, req, rows, seed

T = PolicyThresholds()


@pytest.mark.parametrize(
    ("score", "band", "priority"),
    [
        (0.0, "LOW", "STANDARD"),
        (0.199, "LOW", "STANDARD"),
        (0.20, "MEDIUM", "STANDARD"),
        (0.449, "MEDIUM", "STANDARD"),
        (0.45, "HIGH", "PRIORITY"),
        (1.0, "HIGH", "PRIORITY"),
    ],
)
def test_tc06_band_and_reminder_priority_from_score(score, band, priority):
    d = decide(ai(score), prior_noshows=0, lead_days=0, t=T)
    assert (d.band, d.source, d.reminder_priority) == (band, "AI", priority)


@pytest.mark.parametrize(
    ("prior_noshows", "lead_days", "band"),
    [(0, 0, "LOW"), (0, 14, "LOW"), (0, 15, "HIGH"), (1, 0, "HIGH"), (3, 30, "HIGH")],
)
def test_tc06b_fallback_rule(prior_noshows, lead_days, band):
    d = decide(None, prior_noshows=prior_noshows, lead_days=lead_days, t=T)
    assert (d.band, d.source, d.fallback_used) == (band, "RULE", True)
    assert d.reminder_priority == ("PRIORITY" if band == "HIGH" else "STANDARD")


def test_tc07_rule_breaking_output_blocked(cfg, workflow):
    """Overbooking can never be suggested against the rules:
    RULE HIGH does not count, fewer than 2 AI HIGH never suggests, cap is 1 per session
    (also enforced by the DB if the policy check is bypassed), bad thresholds are refused."""
    seed(cfg.db_path, pid="P-9", date="2026-03-02", start="09:00:00", status="?")  # prior no-show
    client = ScriptedClient([None, None, ai(0.70), ai(0.80), ai(0.90)])
    wf = workflow(client)
    results = [
        book_and_wait(wf, req(pid="P-9", start=f"09:{m:02d}"))[1] for m in (0, 10, 20, 30, 40)
    ]
    assert [r.decision.source for r in results] == ["RULE", "RULE", "AI", "AI", "AI"]
    assert all(r.decision.band == "HIGH" for r in results)
    suggested = [r.overbooking_suggestion_id is not None for r in results]
    assert suggested == [False, False, False, True, False]
    assert len(rows(cfg.db_path, "SELECT * FROM overbooking_suggestion")) == 1

    with connect(cfg.db_path) as conn:  # bypass the policy check: DB still enforces cap 1
        assert OverbookingRepository(conn).insert_if_absent("DR-1", "2026-05-04", "AM", 9) is None
        conn.execute(
            "UPDATE risk_policy_settings SET setting_value = 0.6 WHERE setting_key = ?",
            ("medium_threshold",),
        )
        with pytest.raises(ValueError):
            load_policy_thresholds(conn)  # medium 0.6 > high 0.45 refused


def test_tc08_ai_flag_off_uses_rule_without_calling_ai(cfg, workflow, monkeypatch):
    """With the AI feature flag OFF, bookings still work, the AI is never called and the
    deterministic rule decides."""
    monkeypatch.delenv("AI_ENABLED", raising=False)
    assert get_settings().ai_enabled is True  # default ON
    monkeypatch.setenv("AI_ENABLED", "false")
    assert get_settings().ai_enabled is False

    client = ScriptedClient([ai(0.90)])
    wf = workflow(client, ai_enabled=False)
    eid, result = book_and_wait(wf, req())
    assert client.calls == 0
    assert result.decision.source == "RULE"
    assert result.decision.band == "LOW"  # no history, lead 4 days
    assert rows(cfg.db_path, "SELECT pc_eid FROM openemr_postcalendar_events") == [{"pc_eid": eid}]
    _, records = read_log(cfg.log_dir)
    assert [r["source"] for r in records if r["event"] == "assessment"] == ["RULE"]
