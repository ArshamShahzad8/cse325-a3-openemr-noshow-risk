"""Deterministic mock model for tests and the demo. NOT a real prediction."""

from __future__ import annotations

import time

from risk_service.features import FeatureVector


class MockModelError(RuntimeError):
    pass


class MockModel:
    def __init__(
        self,
        score: float = 0.30,
        delay_ms: int = 0,
        fail: bool = False,
        version: str = "mock-0.1",
    ) -> None:
        self.score = score  # may be set out of range on purpose to test the output validator
        self.delay_ms = delay_ms
        self.fail = fail
        self.version = version

    def predict(self, features: FeatureVector) -> float:
        if self.delay_ms:
            time.sleep(self.delay_ms / 1000.0)
        if self.fail:
            raise MockModelError("configured to fail")
        return self.score
