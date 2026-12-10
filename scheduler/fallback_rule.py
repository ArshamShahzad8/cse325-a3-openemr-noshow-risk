"""Deterministic fallback used whenever the AI score is unavailable."""

from __future__ import annotations

LEAD_DAYS_LIMIT = 14


def fallback_band(prior_noshows: int, lead_days: int) -> str:
    """HIGH if the patient has any prior no-show or the booking is > 14 days out, else LOW."""
    if prior_noshows >= 1 or lead_days > LEAD_DAYS_LIMIT:
        return "HIGH"
    return "LOW"
