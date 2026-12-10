"""Client used by the scheduler to call the AI risk service.

Every payload passes through scheduler.privacy_filter before it is sent. Only the eid
leaves the scheduler, and the masking event is logged with field names only.

Contract: score() NEVER raises. On timeout (default 300 ms), connection error, non-200
response, malformed body or out-of-range score it returns None, and the caller uses the
deterministic fallback rule.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

import httpx

from config.json_logger import log_event
from scheduler.privacy_filter import sanitize_payload

DEFAULT_TIMEOUT_MS = 300
VALID_BANDS = frozenset({"LOW", "MEDIUM", "HIGH"})


@dataclass(frozen=True)
class RiskResult:
    score: float
    band_hint: str
    model_version: str
    latency_ms: float  # service-side latency reported by the service


class RiskClientInterface(Protocol):
    def score(
        self,
        eid: int,
        request_id: str | None = None,
        context: Mapping[str, object] | None = None,
    ) -> RiskResult | None: ...


class HttpRiskClient:
    def __init__(
        self,
        base_url: str,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        client: httpx.Client | None = None,
        log_dir: str | None = None,
        api_key: str | None = None,
    ) -> None:
        if log_dir is None:
            from config.settings import get_settings

            log_dir = get_settings().log_dir
        self.log_dir = log_dir
        self.timeout_s = timeout_ms / 1000.0
        self._api_key = api_key
        self._client = client or httpx.Client(base_url=base_url, timeout=self.timeout_s)

    def score(
        self,
        eid: int,
        request_id: str | None = None,
        context: Mapping[str, object] | None = None,
    ) -> RiskResult | None:
        """context: optional extra fields (e.g. the saved event row); they are filtered out."""
        filtered = sanitize_payload({**(context or {}), "eid": eid})
        if filtered.masked_fields:
            log_event(
                self.log_dir,
                "scheduler.jsonl",
                event="privacy_mask",
                request_id=request_id,
                eid=eid if isinstance(eid, int) and not isinstance(eid, bool) else None,
                masked_fields=filtered.masked_fields,
            )
        if "eid" not in filtered.payload:
            return None  # nothing safe to send -> caller uses the fallback rule
        headers = {"X-Request-ID": request_id} if request_id else {}
        if self._api_key:
            headers["X-API-Key"] = self._api_key
        try:
            resp = self._client.post(
                "/score", json=filtered.payload, headers=headers, timeout=self.timeout_s
            )
            if resp.status_code != 200:
                return None
            body = resp.json()
            score = float(body["score"])
            if not math.isfinite(score) or not 0.0 <= score <= 1.0:
                return None
            if body["band_hint"] not in VALID_BANDS:
                return None  # out-of-contract output, e.g. "PURPLE" -> use the rule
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
