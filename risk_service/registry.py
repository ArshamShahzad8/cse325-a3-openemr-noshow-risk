"""Model registry: picks the active model from the ACTIVE_MODEL config value."""

from __future__ import annotations

from config.settings import Settings
from risk_service.activation_gate import GateDecision, evaluate_activation_gate
from risk_service.models.base import RiskModel
from risk_service.models.gbm import GBMModel
from risk_service.models.logreg import LogRegModel
from risk_service.models.mock import MockModel

AVAILABLE = ("mock", "gbm", "logreg")


def load_model(settings: Settings) -> RiskModel:
    name = settings.active_model.lower()
    if name == "mock":
        model: RiskModel = MockModel(
            score=settings.mock_score,
            delay_ms=settings.mock_delay_ms,
            fail=settings.mock_fail,
        )
    elif name == "gbm":
        model = GBMModel(settings.model_dir)
    elif name == "logreg":
        model = LogRegModel(settings.model_dir)
    else:
        raise ValueError(f"Unknown ACTIVE_MODEL {settings.active_model!r}; use one of {AVAILABLE}")
    assert isinstance(model, RiskModel)
    return model


def load_model_with_gate(settings: Settings) -> tuple[RiskModel, GateDecision]:
    """Load the configured model and run the RQ-08 activation gate on it (A4 repair)."""
    model = load_model(settings)
    decision = evaluate_activation_gate(
        model_type=settings.active_model,
        model_version=model.version,
        artifact_path=getattr(model, "artifact_path", None),
        eval_dir=settings.eval_dir,
        allow_mock=settings.allow_mock_model,
    )
    return model, decision
