"""Simulates OpenEMR's AppointmentService validate() / insert(). No AI code here.

Booking is complete once insert() commits. Risk scoring is triggered afterwards by
scheduler/workflow.py and can never block or fail a booking.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from data_access.repositories import AppointmentRepository


@dataclass(frozen=True)
class AppointmentRequest:
    pc_pid: str
    pc_aid: str
    pc_eventDate: str  # noqa: N815 - YYYY-MM-DD
    pc_startTime: str  # noqa: N815 - HH:MM or HH:MM:SS
    pc_time: str | None = None  # booking timestamp; defaults to now
    pc_hometext: str = ""  # free-text comment; stored, never sent to the AI


class BookingValidationError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


class BookingService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.appts = AppointmentRepository(conn)

    def validate(self, req: AppointmentRequest) -> list[str]:
        errors: list[str] = []
        if not req.pc_pid.strip():
            errors.append("pc_pid is required")
        if not req.pc_aid.strip():
            errors.append("pc_aid is required")
        try:
            event_date = date.fromisoformat(req.pc_eventDate)
        except ValueError:
            errors.append("pc_eventDate must be YYYY-MM-DD")
            event_date = None
        start = _normalise_time(req.pc_startTime)
        if start is None:
            errors.append("pc_startTime must be HH:MM or HH:MM:SS")
        booked = _booking_time(req)
        if booked is None:
            errors.append("pc_time must be YYYY-MM-DD HH:MM:SS")
        if event_date and booked and event_date < booked.date():
            errors.append("pc_eventDate is before the booking date")
        if not errors and self.appts.slot_taken(req.pc_aid, req.pc_eventDate, start):
            errors.append("provider already has an appointment in this slot")
        return errors

    def insert(self, req: AppointmentRequest) -> int:
        errors = self.validate(req)
        if errors:
            raise BookingValidationError(errors)
        eid = self.appts.insert(
            pc_pid=req.pc_pid,
            pc_aid=req.pc_aid,
            event_date=req.pc_eventDate,
            start_time=_normalise_time(req.pc_startTime),
            created_at=_booking_time(req).strftime("%Y-%m-%d %H:%M:%S"),
            hometext=req.pc_hometext,
        )
        self.conn.commit()
        return eid


def _normalise_time(value: str) -> str | None:
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(value, fmt).strftime("%H:%M:%S")
        except ValueError:
            continue
    return None


def _booking_time(req: AppointmentRequest) -> datetime | None:
    if req.pc_time is None:
        return datetime.now().replace(microsecond=0)
    try:
        return datetime.strptime(req.pc_time, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
