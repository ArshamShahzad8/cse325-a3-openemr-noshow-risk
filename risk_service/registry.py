"""Model registry: picks the active model from the ACTIVE_MODEL config value."""

from __future__ import annotations

from config.settings import Settings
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
