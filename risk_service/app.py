"""AI no-show risk service (FastAPI).

POST /score {"eid": int} -> {"score", "band_hint", "model_version", "latency_ms"}
GET  /health             -> {"status", "model_version"}

Run: uvicorn risk_service.app:create_app --factory --port 8000
"""

from __future__ import annotations

import math
import secrets
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictInt

from config.json_logger import log_event, safe_field_name
from config.settings import Settings, get_settings, load_policy_thresholds
from data_access.db import connect, init_db
from data_access.repositories import AdminIncidentRepository, ModelVersionRepository
from risk_service.activation_gate import ActivationGateError
from risk_service.features import AppointmentNotFoundError, FeatureBuilder
from risk_service.models.base import RiskModel
from risk_service.registry import load_model_with_gate
from risk_service.validator import (
    InputValidationError,
    OutputValidationError,
    validate_eid,
    validate_features,
    validate_score,
)


class ScoreRequest(BaseModel):
    # Only the eid is accepted. Any extra field (name, phone, DOB, free text...) is
    # refused with 422 instead of being silently ignored (data minimisation, TC-24).
    model_config = ConfigDict(extra="forbid")

    eid: StrictInt


class ScoreResponse(BaseModel):
    score: float
    band_hint: str
    model_version: str
    latency_ms: float


def create_app(settings: Settings | None = None, model: RiskModel | None = None) -> FastAPI:
    settings = settings or get_settings()
    # An injected model (tests, demo) is the caller's explicit choice and is not gated.
    # A model loaded from configuration must pass the RQ-08 activation gate (A4 repair).
    gate = None
    if model is None:
        model, gate = load_model_with_gate(settings)
    app = FastAPI(title="OpenEMR No-Show Risk Service", version="0.1.0")
    app.state.settings = settings
    app.state.model = model
    app.state.gate = gate
    activated = gate is None or gate.allowed

    with connect(settings.db_path) as conn:
        init_db(conn)
        repo = ModelVersionRepository(conn)
        artifact = getattr(model, "artifact_path", None)
        artifact_str = str(artifact) if artifact is not None else None
        if activated:
            repo.set_active(model.version, settings.active_model, artifact_str)
        else:
            repo.record_rejected(
                model.version, settings.active_model, artifact_str, gate.metrics_path
            )
    if not activated:
        log_event(
            settings.log_dir,
            "risk_service.jsonl",
            event="activation_gate_blocked",
            model_version=model.version,
            error_type="ActivationGateError",
        )

    @app.middleware("http")
    async def require_api_key(request: Request, call_next):
        # Checked before the body is read. The key is compared in constant time and is
        # never logged. /health stays open for monitoring.
        if settings.risk_api_key and request.url.path == "/score":
            supplied = request.headers.get("X-API-Key", "")
            if not secrets.compare_digest(supplied.encode(), settings.risk_api_key.encode()):
                log_event(
                    settings.log_dir,
                    "risk_service.jsonl",
                    event="auth_failed",
                    request_id=request.headers.get("X-Request-ID"),
                    error_type="InvalidApiKey",
                )
                return JSONResponse(status_code=401, content={"detail": "unauthorized"})
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default 422 body echoes the rejected values ("input"). Return field
        # names and error types only, so names/phones/DOB are never sent back.
        fields = [
            {"field": ".".join(str(p) for p in err.get("loc", ())[1:]), "error": err.get("type")}
            for err in exc.errors()
        ]
        # I10 / A1 F6: extra fields (names, phone, DOB, free text...) were sent to the AI.
        # Refuse, log the field NAMES (never values) and open an incident for an admin.
        refused = sorted(
            safe_field_name(err["loc"][-1])
            for err in exc.errors()
            if err.get("type") == "extra_forbidden" and err.get("loc")
        )
        if refused:
            request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
            log_event(
                settings.log_dir,
                "risk_service.jsonl",
                event="sensitive_data_refused",
                request_id=request_id,
                masked_fields=refused,
            )
            with connect(settings.db_path) as conn:
                AdminIncidentRepository(conn).insert("sensitive_data_refused", request_id, refused)
        return JSONResponse(status_code=422, content={"detail": "invalid input", "fields": fields})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "model_version": app.state.model.version}

    @app.post("/score", response_model=ScoreResponse)
    def score(body: ScoreRequest, request: Request) -> ScoreResponse:
        start = time.perf_counter()
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        m: RiskModel = app.state.model
        try:
            eid = validate_eid(body.eid)
            with connect(settings.db_path) as conn:
                try:
                    raw_features = FeatureBuilder(conn).build(eid)
                except ValueError as exc:  # stored row is malformed (bypassed booking checks)
                    raise InputValidationError("stored appointment data is malformed") from exc
                features = validate_features(raw_features)
                thresholds = load_policy_thresholds(conn)
            if not activated:
                raise ActivationGateError("model rejected by the RQ-08 activation gate")
            value = validate_score(m.predict(features))
        except InputValidationError as exc:
            _log_error(settings, request_id, body.eid, m.version, exc)
            raise HTTPException(status_code=422, detail="invalid input") from exc
        except AppointmentNotFoundError as exc:
            _log_error(settings, request_id, body.eid, m.version, exc)
            raise HTTPException(status_code=404, detail="appointment not found") from exc
        except ActivationGateError as exc:  # RQ-08: model not activated -> caller uses rule
            _log_error(settings, request_id, body.eid, m.version, exc)
            raise HTTPException(
                status_code=503,
                detail={"error": "model_not_activated", "message": "model not activated"},
            ) from exc
        except OutputValidationError as exc:  # model answered, but out of contract
            _log_error(settings, request_id, body.eid, m.version, exc)
            raise HTTPException(
                status_code=503,
                detail={"error": "ai_output_invalid", "message": "model output failed validation"},
            ) from exc
        except Exception as exc:  # model crashed / not trained / other failure
            _log_error(settings, request_id, body.eid, m.version, exc)
            raise HTTPException(
                status_code=503,
                detail={"error": "model_unavailable", "message": "model unavailable"},
            ) from exc

        if value >= thresholds.high:
            band_hint = "HIGH"
        elif value >= thresholds.medium:
            band_hint = "MEDIUM"
        else:
            band_hint = "LOW"
        latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
        budget_ms = _client_budget_ms(request)
        if budget_ms is not None and latency_ms > budget_ms:
            # I9: the client has already timed out and used its fallback rule. Log the late
            # result without score/band/source so it cannot be read as the AI's answer.
            log_event(
                settings.log_dir,
                "risk_service.jsonl",
                event="late_discarded",
                request_id=request_id,
                eid=eid,
                model_version=m.version,
                latency_ms=latency_ms,
                error_type="ClientTimeoutExceeded",
            )
            return ScoreResponse(
                score=value, band_hint=band_hint, model_version=m.version, latency_ms=latency_ms
            )
        log_event(
            settings.log_dir,
            "risk_service.jsonl",
            event="score",
            request_id=request_id,
            eid=eid,
            score=value,
            band=band_hint,
            source="AI",
            model_version=m.version,
            latency_ms=latency_ms,
            fallback_used=False,
        )
        return ScoreResponse(
            score=value, band_hint=band_hint, model_version=m.version, latency_ms=latency_ms
        )

    return app


def _log_error(settings: Settings, request_id: str, eid: int, version: str, exc: Exception) -> None:
    log_event(
        settings.log_dir,
        "risk_service.jsonl",
        event="score_error",
        request_id=request_id,
        eid=eid,
        model_version=version,
        error_type=type(exc).__name__,
    )


def _client_budget_ms(request: Request) -> float | None:
    """The client's timeout from X-Client-Timeout-Ms, or None if absent/invalid."""
    raw = request.headers.get("X-Client-Timeout-Ms")
    try:
        value = float(raw) if raw is not None else None
    except ValueError:
        return None
    return value if value is not None and math.isfinite(value) and value > 0 else None
