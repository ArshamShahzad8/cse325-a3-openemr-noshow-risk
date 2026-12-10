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
