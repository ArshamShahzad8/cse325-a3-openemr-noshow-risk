import pytest

from config.settings import PolicyThresholds
from scheduler.policy_engine import band_for, decide, review_reason, should_suggest_overbooking
from scheduler.risk_client import RiskResult

T = PolicyThresholds()


@pytest.mark.parametrize(
    ("score", "band", "review"),
    [
        (0.00, "LOW", False),
        (0.14, "LOW", False),
        (0.15, "LOW", True),  # exactly 0.05 below medium: inclusive boundary
        (0.20, "MEDIUM", True),
        (0.30, "MEDIUM", False),
        (0.40, "MEDIUM", True),
        (0.45, "HIGH", True),
        (0.50, "HIGH", True),
        (0.51, "HIGH", False),
        (1.00, "HIGH", False),
    ],
)
def test_band_and_review_boundaries(score, band, review):
    assert band_for(score, T) == band
    assert (review_reason(score, T) is not None) is review


def test_fallback_and_overbooking_rules():
    rule = decide(None, prior_noshows=0, lead_days=15, t=T)
    assert (rule.band, rule.source, rule.fallback_used) == ("HIGH", "RULE", True)
    assert decide(None, prior_noshows=0, lead_days=14, t=T).band == "LOW"
    ai = decide(RiskResult(0.3, "MEDIUM", "mock-0.1", 1.0), 5, 100, T)
    assert (ai.band, ai.source) == ("MEDIUM", "AI")
    assert should_suggest_overbooking(2, 0, T) is True
    assert should_suggest_overbooking(1, 0, T) is False
    assert should_suggest_overbooking(3, 1, T) is False  # cap 1 per session


def test_rule_high_counts_for_reminders_but_not_overbooking():
    from data_access.db import init_db, open_connection
    from data_access.repositories import AppointmentRepository, PredictionRepository

    rule_high = decide(None, prior_noshows=1, lead_days=0, t=T)
    ai_high = decide(RiskResult(0.70, "HIGH", "mock-0.1", 1.0), 0, 0, T)
    assert (rule_high.band, rule_high.reminder_priority) == ("HIGH", "PRIORITY")
    assert rule_high.counts_for_overbooking is False
    assert (ai_high.reminder_priority, ai_high.counts_for_overbooking) == ("PRIORITY", True)

    conn = open_connection(":memory:")
    init_db(conn)
    appts, preds = AppointmentRepository(conn), PredictionRepository(conn)

    def add(start: str, d) -> None:
        eid = appts.insert("P-9", "DR-9", "2026-06-01", start, "2026-05-01 08:00:00")
        preds.insert(
            "r",
            eid,
            d.score,
            d.band,
            d.source,
            d.model_version,
            1.0,
            d.fallback_used,
            d.needs_review,
            d.reminder_priority,
        )

    add("09:00:00", rule_high)
    add("09:15:00", rule_high)
    add("09:30:00", ai_high)
    # 3 HIGH in the AM session, but only 1 is AI-sourced -> no overbooking suggestion
    assert preds.count_ai_high_in_session("DR-9", "2026-06-01", "AM") == 1
    assert should_suggest_overbooking(1, 0, T) is False
    add("09:45:00", ai_high)
    assert preds.count_ai_high_in_session("DR-9", "2026-06-01", "AM") == 2
    assert should_suggest_overbooking(2, 0, T) is True
