"""RiskModel protocol: every model adapter exposes a version string and predict()."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from risk_service.features import FeatureVector


class ModelNotTrainedError(RuntimeError):
    """Raised when a model adapter has no trained artifact to load."""


@runtime_checkable
class RiskModel(Protocol):
    version: str

    def predict(self, features: FeatureVector) -> float:
        """Return the probability of a no-show in [0, 1]."""
        ...
