"""Policy engine: deterministic business rules on top of a score. No AI code here.

- band: LOW < medium (0.20) <= MEDIUM < high (0.45) <= HIGH
- review: score within review_margin (0.05) of either threshold, boundaries inclusive
- reminder priority: every HIGH band (AI or RULE) gets PRIORITY reminders
- overbooking: suggest only when >= overbook_min_high (2) AI-sourced HIGH appointments are
  in one session, capped at overbook_cap_per_session (1) suggestion per session.
  RULE (fallback) HIGH bands do NOT count: the rule is coarse and overbooking is the
  riskiest action the system can suggest.
"""

from __future__ import annotations

from dataclasses import dataclass

from config.settings import PolicyThresholds
from scheduler.fallback_rule import fallback_band
from scheduler.risk_client import AI_OUTPUT_INVALID, RiskResult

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
    reminder_priority: str  # "PRIORITY" for any HIGH band, else "STANDARD"
    counts_for_overbooking: bool  # True only for AI-sourced HIGH


def reminder_priority_for(band: str) -> str:
    return "PRIORITY" if band == "HIGH" else "STANDARD"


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
    failure: str | None = None,
) -> PolicyDecision:
    if result is None:
        band = fallback_band(prior_noshows, lead_days)
        # Invalid model output signals a model fault: keep the fallback, but put the case in
        # the review queue. Plain unavailability (timeout, down, AI off) is not reviewed.
        invalid = failure == AI_OUTPUT_INVALID
        return PolicyDecision(
            band=band,
            source="RULE",
            score=None,
            model_version=None,
            needs_review=invalid,
            review_reason=AI_OUTPUT_INVALID if invalid else None,
            fallback_used=True,
            reminder_priority=reminder_priority_for(band),
            counts_for_overbooking=False,
        )
    reason = review_reason(result.score, t)
    band = band_for(result.score, t)
    return PolicyDecision(
        band=band,
        source="AI",
        score=result.score,
        model_version=result.model_version,
        needs_review=reason is not None,
        review_reason=reason,
        fallback_used=False,
        reminder_priority=reminder_priority_for(band),
        counts_for_overbooking=band == "HIGH",
    )


def should_suggest_overbooking(
    ai_high_count_in_session: int, existing_suggestions: int, t: PolicyThresholds
) -> bool:
    """ai_high_count_in_session must count AI-sourced HIGH only (see module docstring)."""
    return (
        ai_high_count_in_session >= t.overbook_min_high
        and existing_suggestions < t.overbook_cap_per_session
    )


def session_part(start_time: str) -> str:
    return "AM" if start_time < "12:00:00" else "PM"
