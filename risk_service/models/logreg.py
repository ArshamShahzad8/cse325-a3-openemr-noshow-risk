"""Logistic regression adapter (baseline). PLACEHOLDER.

training/train.py will save a fitted Pipeline(StandardScaler, LogisticRegression) to
MODEL_DIR/logreg.joblib. Until then predict() raises ModelNotTrainedError.
"""

from __future__ import annotations

from pathlib import Path

from risk_service.features import FeatureVector
from risk_service.models.base import ModelNotTrainedError

ARTIFACT_NAME = "logreg.joblib"


class LogRegModel:
    def __init__(self, model_dir: str | Path) -> None:
        self.artifact_path = Path(model_dir) / ARTIFACT_NAME
        self._model = None
        self.version = "logreg-untrained"
        if self.artifact_path.exists():
            import joblib

            bundle = joblib.load(self.artifact_path)
            self._model = bundle["model"]
            self.version = bundle["version"]

    def predict(self, features: FeatureVector) -> float:
        if self._model is None:
            raise ModelNotTrainedError(f"no artifact at {self.artifact_path}")
        return float(self._model.predict_proba([features.as_list()])[0][1])
