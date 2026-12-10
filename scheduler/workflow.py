"""Booking workflow: save first, then score -> policy -> store, off the booking path.

book() returns as soon as the appointment is committed. The risk assessment runs in a
background thread with its own DB connection; any error there is logged and swallowed,
so the booking can never wait for or fail because of the AI.
"""

from __future__ import annotations

import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date

from config.json_logger import log_event
from config.settings import load_policy_thresholds
from data_access.db import connect
from data_access.repositories import (
    AppointmentRepository,
    OverbookingRepository,
    PredictionRepository,
    ReviewLogRepository,
)
from scheduler.booking_service import AppointmentRequest, BookingService
from scheduler.policy_engine import PolicyDecision, decide, session_part, should_suggest_overbooking
from scheduler.risk_client import RiskClientInterface


@dataclass(frozen=True)
class AssessmentResult:
    request_id: str
    eid: int
    decision: PolicyDecision
    prediction_id: int
    round_trip_ms: float
    review_logged: bool
    overbooking_suggestion_id: int | None


class BookingWorkflow:
    def __init__(
        self,
        db_path: str,
        risk_client: RiskClientInterface,
        log_dir: str,
        ai_enabled: bool = True,
    ) -> None:
        self.db_path = db_path
        self.risk_client = risk_client
        self.log_dir = log_dir
        self.ai_enabled = ai_enabled  # AI_ENABLED feature flag; False -> rule only
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="risk")

    def book(self, req: AppointmentRequest) -> tuple[int, Future[AssessmentResult | None]]:
        """Save the appointment (may raise BookingValidationError), then queue scoring."""
        with connect(self.db_path) as conn:
            eid = BookingService(conn).insert(req)
        future = self._executor.submit(self._assess_safely, eid)
        return eid, future

    def _assess_safely(self, eid: int) -> AssessmentResult | None:
        try:
            return self.assess(eid)
        except Exception as exc:  # never propagate to the booking caller
            log_event(
                self.log_dir,
                "scheduler.jsonl",
                event="assessment_error",
                eid=eid,
                error_type=type(exc).__name__,
            )
            return None

    def assess(self, eid: int) -> AssessmentResult:
        request_id = str(uuid.uuid4())
        with connect(self.db_path) as conn:
            # The hook receives the whole saved event (incl. free text); the risk client's
            # privacy filter strips everything except eid before anything is sent.
            context = AppointmentRepository(conn).get_event_row(eid) or {}
        start = time.perf_counter()
        result, failure = None, None
        if self.ai_enabled:  # AI switched off: the AI is never called, the rule decides
            detailed = getattr(self.risk_client, "score_detailed", None)
            if detailed is not None:
                outcome = detailed(eid, request_id=request_id, context=context)
                result, failure = outcome.result, outcome.failure
            else:  # plain RiskClientInterface (e.g. test stubs): no failure reason
                result = self.risk_client.score(eid, request_id=request_id, context=context)
        round_trip_ms = round((time.perf_counter() - start) * 1000.0, 3)

        with connect(self.db_path) as conn:
            appts = AppointmentRepository(conn)
            appt = appts.get(eid)
            thresholds = load_policy_thresholds(conn)
            lead_days = (
                date.fromisoformat(appt.pc_eventDate) - date.fromisoformat(appt.pc_time[:10])
            ).days
            prior_noshows = appts.count_prior_noshows(appt.pc_pid, appt.pc_eventDate)
            decision = decide(result, prior_noshows, lead_days, thresholds, failure=failure)

            prediction_id = PredictionRepository(conn).insert(
                request_id=request_id,
                pc_eid=eid,
                score=decision.score,
                band=decision.band,
                source=decision.source,
                model_version=decision.model_version,
                latency_ms=round_trip_ms,
                fallback_used=decision.fallback_used,
                needs_review=decision.needs_review,
                reminder_priority=decision.reminder_priority,
            )
            if decision.needs_review:
                ReviewLogRepository(conn).insert(prediction_id, eid, decision.review_reason)

            suggestion_id = None
            part = session_part(appt.pc_startTime)
            # Only AI-sourced HIGH counts toward overbooking; RULE HIGH affects reminders only.
            high_count = PredictionRepository(conn).count_ai_high_in_session(
                appt.pc_aid, appt.pc_eventDate, part
            )
            overbook = OverbookingRepository(conn)
            existing = overbook.count_for_session(appt.pc_aid, appt.pc_eventDate, part)
            if should_suggest_overbooking(high_count, existing, thresholds):
                suggestion_id = overbook.insert_if_absent(
                    appt.pc_aid, appt.pc_eventDate, part, high_count
                )

        log_event(
            self.log_dir,
            "scheduler.jsonl",
            event="assessment",
            request_id=request_id,
            eid=eid,
            score=decision.score,
            band=decision.band,
            source=decision.source,
            model_version=decision.model_version,
            latency_ms=round_trip_ms,
            fallback_used=decision.fallback_used,
        )
        return AssessmentResult(
            request_id=request_id,
            eid=eid,
            decision=decision,
            prediction_id=prediction_id,
            round_trip_ms=round_trip_ms,
            review_logged=decision.needs_review,
            overbooking_suggestion_id=suggestion_id,
        )

    def shutdown(self) -> None:
        self._executor.shutdown(wait=True)
