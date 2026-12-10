"""Client used by the scheduler to call the AI risk service.

Contract: score() NEVER raises. On timeout (default 300 ms), connection error, non-200
response, malformed body or out-of-range score it returns None, and the caller uses the
deterministic fallback rule.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol

import httpx

DEFAULT_TIMEOUT_MS = 300


@dataclass(frozen=True)
class RiskResult:
    score: float
    band_hint: str
    model_version: str
    latency_ms: float  # service-side latency reported by the service


class RiskClientInterface(Protocol):
    def score(self, eid: int, request_id: str | None = None) -> RiskResult | None: ...


class HttpRiskClient:
    def __init__(
        self,
        base_url: str,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        client: httpx.Client | None = None,
    ) -> None:
        self.timeout_s = timeout_ms / 1000.0
        self._client = client or httpx.Client(base_url=base_url, timeout=self.timeout_s)

    def score(self, eid: int, request_id: str | None = None) -> RiskResult | None:
        headers = {"X-Request-ID": request_id} if request_id else {}
        try:
            resp = self._client.post(
                "/score", json={"eid": eid}, headers=headers, timeout=self.timeout_s
            )
            if resp.status_code != 200:
                return None
            body = resp.json()
            score = float(body["score"])
            if not math.isfinite(score) or not 0.0 <= score <= 1.0:
                return None
            return RiskResult(
                score=score,
                band_hint=str(body["band_hint"]),
                model_version=str(body["model_version"]),
                latency_ms=float(body["latency_ms"]),
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None

    def close(self) -> None:
        self._client.close()
