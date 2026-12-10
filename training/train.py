"""PLACEHOLDER (Member 1 - Raheel): train models and save artifacts to MODEL_DIR.

Plan:
  - logreg: Pipeline(StandardScaler(), LogisticRegression(max_iter=1000)) -> logreg.joblib
  - gbm:    CalibratedClassifierCV(HistGradientBoostingClassifier(random_state=42),
                                   method="sigmoid", cv=5) -> gbm.joblib
  - Each artifact is a dict {"model": fitted_estimator, "version": "<type>-<date>-<hash>"}
    so risk_service/models/*.py can load it.
  - Split by PatientId (grouped) so one patient's appointments are not in train and test.
"""

from __future__ import annotations

import sys

SEED = 42


def main() -> int:
    print("train.py is a placeholder - not implemented yet", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
