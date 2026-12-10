"""Validation around the model: inputs are checked before predict(), output after."""

from __future__ import annotations

import math

from risk_service.features import FeatureVector


class InputValidationError(ValueError):
    pass


class OutputValidationError(ValueError):
    pass


# (min, max) inclusive. None = unbounded on that side.
_RANGES: dict[str, tuple[float | None, float | None]] = {
    "lead_days": (0, 730),
    "weekday": (0, 6),
    "hour_of_day": (0, 23),
    "month": (1, 12),
    "same_day_booking": (0, 1),
    "prior_appointments": (0, None),
    "prior_noshows": (0, None),
    "prior_noshow_rate": (0, 1),
    "prior_cancellations": (0, None),
    "days_since_last_appt": (-1, None),
    "last_appt_was_noshow": (0, 1),
    "provider_noshow_rate": (0, 1),
    "provider_appts_same_day": (0, None),
    "patient_appts_same_day": (0, None),
}


def validate_eid(eid: object) -> int:
    if isinstance(eid, bool) or not isinstance(eid, int) or eid <= 0:
        raise InputValidationError("eid must be a positive integer")
    return eid


def validate_features(fv: FeatureVector) -> FeatureVector:
    for name, value in zip(FeatureVector.names(), fv.as_list(), strict=True):
        if not math.isfinite(value):
            raise InputValidationError(f"{name} is not finite")
        lo, hi = _RANGES[name]
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            raise InputValidationError(f"{name}={value} outside [{lo}, {hi}]")
    if fv.prior_noshows > fv.prior_appointments:
        raise InputValidationError("prior_noshows > prior_appointments")
    return fv


def validate_score(score: object) -> float:
    if isinstance(score, bool) or not isinstance(score, int | float):
        raise OutputValidationError("score is not a number")
    s = float(score)
    if not math.isfinite(s) or s < 0.0 or s > 1.0:
        raise OutputValidationError("score outside [0, 1]")
    return s
