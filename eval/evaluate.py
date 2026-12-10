"""PLACEHOLDER (Member 1 - Raheel): evaluate trained models on the held-out split.

Fixed seed 42 for every random step. Planned metrics: ROC-AUC, PR-AUC, Brier score,
calibration curve, and band distribution / recall per band at the policy thresholds
(0.20 / 0.45). Results go to eval/results/*.json; only numbers written there may be
quoted in PROJECT_STATUS.md or the report.
"""

from __future__ import annotations

import random
import sys

import numpy as np

SEED = 42


def set_seeds(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)


def main() -> int:
    set_seeds()
    print("evaluate.py is a placeholder - not implemented yet", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
