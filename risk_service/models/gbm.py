"""Calibrated HistGradientBoosting adapter (sigmoid calibration).

training/train.py saves a fitted CalibratedClassifierCV(FrozenEstimator(
HistGradientBoostingClassifier(random_state=42)), method="sigmoid") to MODEL_DIR/gbm.joblib
as {"model", "version", ...}. Without a usable artifact, predict() raises
ModelNotTrainedError and the scheduler falls back to the deterministic rule.

A4 fix (A4-D1, found by TC-43): an unreadable or malformed artifact no longer raises in
__init__ (which stopped the whole risk service from starting). The adapter reports version
"gbm-unloadable"; the RQ-08 gate then rejects it and /score answers 503.
"""

from __future__ import annotations

from pathlib import Path

from risk_service.features import FeatureVector
from risk_service.models.base import ModelNotTrainedError

ARTIFACT_NAME = "gbm.joblib"
UNLOADABLE_VERSION = "gbm-unloadable"


class GBMModel:
    def __init__(self, model_dir: str | Path) -> None:
        self.artifact_path = Path(model_dir) / ARTIFACT_NAME
        self._model = None
        self.version = "gbm-untrained"
        if self.artifact_path.exists():
            import joblib

            try:
                bundle = joblib.load(self.artifact_path)
                model, version = bundle["model"], bundle["version"]
            except Exception:  # noqa: BLE001 - corrupt/foreign file: never crash the service
                self.version = UNLOADABLE_VERSION
                return
            if not isinstance(version, str) or not hasattr(model, "predict_proba"):
                self.version = UNLOADABLE_VERSION
                return
            self._model = model
            self.version = version

    def predict(self, features: FeatureVector) -> float:
        if self._model is None:
            raise ModelNotTrainedError(f"no artifact at {self.artifact_path}")
        return float(self._model.predict_proba([features.as_list()])[0][1])
