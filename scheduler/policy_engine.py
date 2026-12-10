"""Policy engine: deterministic business rules on top of a score. No AI code here.

- band: LOW < medium (0.20) <= MEDIUM < high (0.45) <= HIGH
- review: score within review_margin (0.05) of either threshold, boundaries inclusive
- overbooking: suggest only when >= overbook_min_high (2) HIGH appointments are in one
  session, capped at overbook_cap_per_session (1) suggestion per session
"""

from __future__ import annotations

from dataclasses import dataclass

from config.settings import PolicyThresholds
from scheduler.fallback_rule import fallback_band
from scheduler.risk_client import RiskResult

# 0.20 - 0.15 == 0.05000000000000002 in IEEE floats; without a tolerance a score exactly
# 0.05 below a threshold would not be flagged.
_EPS = 1e-9


@dataclass(frozen=True)
class PolicyDecision:
    band: str
    source: str  # "AI" or "RULE"
    score: float | None
    model_version: str | None
    needs_review: bool
    review_reason: str | None
    fallback_used: bool


def band_for(score: float, t: PolicyThresholds) -> str:
    if score >= t.high:
        return "HIGH"
    if score >= t.medium:
        return "MEDIUM"
    return "LOW"


def review_reason(score: float, t: PolicyThresholds) -> str | None:
    for name, threshold in (("medium", t.medium), ("high", t.high)):
        if abs(score - threshold) <= t.review_margin + _EPS:
            return f"score within {t.review_margin} of {name} threshold {threshold}"
    return None


def decide(
    result: RiskResult | None,
    prior_noshows: int,
    lead_days: int,
    t: PolicyThresholds,
) -> PolicyDecision:
    if result is None:
        return PolicyDecision(
            band=fallback_band(prior_noshows, lead_days),
            source="RULE",
            score=None,
            model_version=None,
            needs_review=False,
            review_reason=None,
            fallback_used=True,
        )
    reason = review_reason(result.score, t)
    return PolicyDecision(
        band=band_for(result.score, t),
        source="AI",
        score=result.score,
        model_version=result.model_version,
        needs_review=reason is not None,
        review_reason=reason,
        fallback_used=False,
    )


def should_suggest_overbooking(
    high_count_in_session: int, existing_suggestions: int, t: PolicyThresholds
) -> bool:
    return (
        high_count_in_session >= t.overbook_min_high
        and existing_suggestions < t.overbook_cap_per_session
    )


def session_part(start_time: str) -> str:
    return "AM" if start_time < "12:00:00" else "PM"
