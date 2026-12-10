"""Human review of AI scores flagged near a threshold (ai_review_log)."""

from __future__ import annotations

import sqlite3

from data_access.repositories import ReviewLogRepository
from scheduler.access import User, require

DECISIONS = frozenset({"CONFIRM", "OVERRIDE_LOW", "OVERRIDE_MEDIUM", "OVERRIDE_HIGH"})


class ReviewService:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.reviews = ReviewLogRepository(conn)

    def record_decision(self, user: User, review_id: int, decision: str) -> None:
        """Save a reviewer's decision. Needs 'review.decide' (clinician or admin)."""
        require(user, "review.decide")
        if decision not in DECISIONS:
            raise ValueError(f"decision must be one of {sorted(DECISIONS)}")
        review = self.reviews.get(review_id)
        if review is None:
            raise LookupError(f"review {review_id} not found")
        if review["decision"] is not None:
            raise ValueError(f"review {review_id} already decided")
        self.reviews.record_decision(review_id, user.user_id, decision)
        self.conn.commit()
