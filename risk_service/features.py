"""Feature Builder (C1): appointment history -> FeatureVector.

Only appointment-history facts are used. No names, phones, addresses or free text.
History is taken strictly BEFORE the target appointment's date to avoid label leakage.
"""

from __future__ import annotations

import sqlite3
from dataclasses import astuple, dataclass, fields
from datetime import date, datetime

from data_access.repositories import CANCELLED, NO_SHOW, Appointment, AppointmentRepository


class AppointmentNotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class FeatureVector:
    lead_days: float  # days between booking (pc_time) and appointment date
    weekday: float  # 0 = Monday ... 6 = Sunday
    hour_of_day: float  # start hour 0-23
    month: float  # 1-12
    same_day_booking: float  # 1 if lead_days == 0
    prior_appointments: float  # patient's past appointments (any status)
    prior_noshows: float  # patient's past '?' statuses
    prior_noshow_rate: float  # prior_noshows / prior_appointments, 0 if none
    prior_cancellations: float  # patient's past 'x' statuses
    days_since_last_appt: float  # -1 if no prior appointment
    last_appt_was_noshow: float  # 1 if most recent past appointment was a no-show
    provider_noshow_rate: float  # provider's past no-show rate, 0 if none
    provider_appts_same_day: float  # provider load on the appointment date
    patient_appts_same_day: float  # patient's appointments on the same date

    @classmethod
    def names(cls) -> list[str]:
        return [f.name for f in fields(cls)]

    def as_list(self) -> list[float]:
        return [float(v) for v in astuple(self)]


N_FEATURES = len(FeatureVector.names())  # 14


def _parse_date(value: str) -> date:
    return date.fromisoformat(value[:10])


def compute_features(
    target: Appointment,
    patient_history: list[Appointment],
    provider_history: list[Appointment],
    provider_appts_same_day: int,
    patient_appts_same_day: int,
) -> FeatureVector:
    """Pure function so training/prepare_data.py can reuse the same logic."""
    event_date = _parse_date(target.pc_eventDate)
    booked_on = _parse_date(target.pc_time)
    lead_days = max((event_date - booked_on).days, 0)
    hour = datetime.strptime(target.pc_startTime[:5], "%H:%M").hour

    past = [a for a in patient_history if _parse_date(a.pc_eventDate) < event_date]
    n_prior = len(past)
    n_noshow = sum(a.pc_apptstatus == NO_SHOW for a in past)
    n_cancel = sum(a.pc_apptstatus == CANCELLED for a in past)
    if past:
        last = max(past, key=lambda a: (a.pc_eventDate, a.pc_startTime))
        days_since_last = (event_date - _parse_date(last.pc_eventDate)).days
        last_noshow = 1.0 if last.pc_apptstatus == NO_SHOW else 0.0
    else:
        days_since_last = -1
        last_noshow = 0.0

    prov_past = [a for a in provider_history if _parse_date(a.pc_eventDate) < event_date]
    prov_rate = (
        sum(a.pc_apptstatus == NO_SHOW for a in prov_past) / len(prov_past) if prov_past else 0.0
    )

    return FeatureVector(
        lead_days=float(lead_days),
        weekday=float(event_date.weekday()),
        hour_of_day=float(hour),
        month=float(event_date.month),
        same_day_booking=1.0 if lead_days == 0 else 0.0,
        prior_appointments=float(n_prior),
        prior_noshows=float(n_noshow),
        prior_noshow_rate=(n_noshow / n_prior) if n_prior else 0.0,
        prior_cancellations=float(n_cancel),
        days_since_last_appt=float(days_since_last),
        last_appt_was_noshow=last_noshow,
        provider_noshow_rate=float(prov_rate),
        provider_appts_same_day=float(provider_appts_same_day),
        patient_appts_same_day=float(patient_appts_same_day),
    )


class FeatureBuilder:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.appts = AppointmentRepository(conn)

    def build(self, eid: int) -> FeatureVector:
        target = self.appts.get(eid)
        if target is None:
            raise AppointmentNotFoundError(eid)
        return compute_features(
            target,
            self.appts.patient_history_before(target.pc_pid, target.pc_eventDate),
            self.appts.provider_history_before(target.pc_aid, target.pc_eventDate),
            self.appts.count_provider_on_date(target.pc_aid, target.pc_eventDate),
            self.appts.count_patient_on_date(target.pc_pid, target.pc_eventDate),
        )
