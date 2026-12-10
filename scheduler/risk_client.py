"""Client used by the scheduler to call the AI risk service.

Every payload passes through scheduler.privacy_filter before it is sent. Only the eid
leaves the scheduler, and the masking event is logged with field names only.

Contract: score() NEVER raises. On timeout (default 300 ms), connection error, non-200
response, malformed body or out-of-range score it returns None, and the caller uses the
deterministic fallback rule. score_detailed() returns the same result plus WHY it failed,
so invalid model output ("ai_output_invalid") can be sent to human review while ordinary
unavailability (timeout, service down) is not.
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

# failure reasons reported by score_detailed()
AI_OUTPUT_INVALID = "ai_output_invalid"  # score not a number / outside [0,1] / unknown band
TIMEOUT = "timeout"
UNAVAILABLE = "unavailable"  # connection refused, 5xx other than invalid output, 404...
UNAUTHORIZED = "unauthorized"  # 401
MALFORMED_RESPONSE = "malformed_response"  # not JSON / missing contract fields
NOT_SENT = "not_sent"  # nothing safe to send after the privacy filter


@dataclass(frozen=True)
class RiskResult:
    score: float
    band_hint: str
    model_version: str
    latency_ms: float  # service-side latency reported by the service


@dataclass(frozen=True)
class ScoreOutcome:
    result: RiskResult | None
    failure: str | None = None  # one of the reasons above when result is None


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
        return self.score_detailed(eid, request_id=request_id, context=context).result

    def score_detailed(
        self,
        eid: int,
        request_id: str | None = None,
        context: Mapping[str, object] | None = None,
    ) -> ScoreOutcome:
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
            return ScoreOutcome(None, NOT_SENT)  # nothing safe to send -> fallback rule
        headers = {"X-Request-ID": request_id} if request_id else {}
        # I9: tell the service how long we will wait, so a result it produces after we have
        # given up is logged as late_discarded rather than as an AI answer.
        headers["X-Client-Timeout-Ms"] = str(round(self.timeout_s * 1000))
        if self._api_key:
            headers["X-API-Key"] = self._api_key
        try:
            resp = self._client.post(
                "/score", json=filtered.payload, headers=headers, timeout=self.timeout_s
            )
        except httpx.TimeoutException:
            return ScoreOutcome(None, TIMEOUT)
        except httpx.HTTPError:
            return ScoreOutcome(None, UNAVAILABLE)
        if resp.status_code == 401:
            return ScoreOutcome(None, UNAUTHORIZED)
        if resp.status_code != 200:
            return ScoreOutcome(None, _error_code(resp) or UNAVAILABLE)
        try:
            body = resp.json()
            raw_score, band = body["score"], body["band_hint"]
            model_version, latency_ms = str(body["model_version"]), float(body["latency_ms"])
        except (ValueError, KeyError, TypeError):
            return ScoreOutcome(None, MALFORMED_RESPONSE)
        if isinstance(raw_score, bool) or not isinstance(raw_score, int | float):
            return ScoreOutcome(None, AI_OUTPUT_INVALID)  # e.g. "abc"
        score = float(raw_score)
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            return ScoreOutcome(None, AI_OUTPUT_INVALID)  # e.g. 1.7
        if band not in VALID_BANDS:
            return ScoreOutcome(None, AI_OUTPUT_INVALID)  # e.g. "PURPLE"
        return ScoreOutcome(RiskResult(score, band, model_version, latency_ms))

    def close(self) -> None:
        self._client.close()


def _error_code(resp: httpx.Response) -> str | None:
    """The service's machine-readable error code, e.g. 503 {"detail": {"error": ...}}."""
    try:
        detail = resp.json().get("detail")
    except (ValueError, AttributeError):
        return None
    if isinstance(detail, dict) and detail.get("error") == AI_OUTPUT_INVALID:
        return AI_OUTPUT_INVALID
    return None
