"""Train and calibrate the V2 no-show model (Assignment 4).

Input:  data/features.csv from training/prepare_data.py (split column already assigned
        by the PatientId-grouped seed-42 split).
Output: MODEL_DIR/gbm.joblib = {"model": fitted estimator, "version": str, "features": [...],
        "trained_on": {...}} so risk_service/models/gbm.py can load it unchanged.

Only the train and validation patients are used:
  1. HistGradientBoostingClassifier(random_state=42) is fitted on the train split.
  2. Sigmoid (Platt) calibration is fitted on the validation split with the boosted model
     frozen (CalibratedClassifierCV(FrozenEstimator(...), method="sigmoid")).
The test split is not read here. Hyperparameters are the library defaults except
early_stopping=False (so the number of boosting rounds does not depend on an internal
random hold-out); they were not tuned on any split.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.frozen import FrozenEstimator

from config.settings import REPO_ROOT, get_settings
from risk_service.features import FeatureVector
from risk_service.models.gbm import ARTIFACT_NAME

SEED = 42
FEATURES_CSV = REPO_ROOT / "data" / "features.csv"
LABEL = "no_show"
HGB_PARAMS = {"random_state": SEED, "early_stopping": False, "max_iter": 100}


def load_split(path: Path, split: str) -> tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(path)
    part = df[df["split"] == split]
    return part[FeatureVector.names()].to_numpy(dtype=float), part[LABEL].to_numpy(dtype=int)


def data_fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def train(features_csv: Path = FEATURES_CSV):
    x_train, y_train = load_split(features_csv, "train")
    x_val, y_val = load_split(features_csv, "val")
    base = HistGradientBoostingClassifier(**HGB_PARAMS).fit(x_train, y_train)
    calibrated = CalibratedClassifierCV(FrozenEstimator(base), method="sigmoid")
    calibrated.fit(x_val, y_val)
    info = {
        "train_rows": int(len(y_train)),
        "train_noshow_rate": float(y_train.mean()),
        "val_rows": int(len(y_val)),
        "val_noshow_rate": float(y_val.mean()),
    }
    return calibrated, info


def make_version(fingerprint: str) -> str:
    params = json.dumps(HGB_PARAMS, sort_keys=True)
    digest = hashlib.sha256(f"{fingerprint}:{params}:{sklearn.__version__}".encode()).hexdigest()
    return f"gbm-a4-{digest[:10]}"


def main() -> int:
    if not FEATURES_CSV.exists():
        print(f"missing {FEATURES_CSV}; run python -m training.prepare_data first", file=sys.stderr)
        return 1
    model, info = train(FEATURES_CSV)
    fingerprint = data_fingerprint(FEATURES_CSV)
    version = make_version(fingerprint)
    out_dir = Path(get_settings().model_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / ARTIFACT_NAME
    bundle = {
        "model": model,
        "version": version,
        "features": FeatureVector.names(),
        "trained_on": {
            **info,
            "features_sha256": fingerprint,
            "params": HGB_PARAMS,
            "calibration": "sigmoid on validation split (FrozenEstimator)",
            "sklearn": sklearn.__version__,
            "seed": SEED,
        },
    }
    joblib.dump(bundle, out)
    print(f"saved {out} version={version}")
    print(json.dumps(bundle["trained_on"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
