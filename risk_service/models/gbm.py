"""Calibrated HistGradientBoosting adapter (sigmoid calibration). PLACEHOLDER.

training/train.py (Member 1) will save a fitted CalibratedClassifierCV(
HistGradientBoostingClassifier(...), method="sigmoid") to MODEL_DIR/gbm.joblib.
Until that artifact exists, predict() raises ModelNotTrainedError and the scheduler
falls back to the deterministic rule.
"""

from __future__ import annotations

from pathlib import Path

from risk_service.features import FeatureVector
from risk_service.models.base import ModelNotTrainedError

ARTIFACT_NAME = "gbm.joblib"


class GBMModel:
    def __init__(self, model_dir: str | Path) -> None:
        self.artifact_path = Path(model_dir) / ARTIFACT_NAME
        self._model = None
        self.version = "gbm-untrained"
        if self.artifact_path.exists():
            import joblib

            bundle = joblib.load(self.artifact_path)
            self._model = bundle["model"]
            self.version = bundle["version"]

    def predict(self, features: FeatureVector) -> float:
        if self._model is None:
            raise ModelNotTrainedError(f"no artifact at {self.artifact_path}")
        return float(self._model.predict_proba([features.as_list()])[0][1])
