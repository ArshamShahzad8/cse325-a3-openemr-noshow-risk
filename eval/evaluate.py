"""Evaluate the trained V2 model on the held-out TEST split and write its manifest.

    python -m eval.evaluate

Fixed seed 42 for every random step. Reads data/features.csv (from
training/prepare_data.py) and MODEL_DIR/gbm.joblib (from training/train.py). Only the
test-split patients are scored here; they were not used for training or calibration.

Writes:
  EVAL_DIR/<model_version>.json  the evaluation manifest read by the RQ-08 activation gate
  eval/results/a4_test_split_metrics.json  the same numbers plus the V0 rule and V1 mock
                                           on the same rows, for the report

Metrics (A1 Q4(a)): ROC-AUC, PR-AUC (average precision), Brier score, a 5-bin
calibration table, recall and precision when the top 20% riskiest appointments are
contacted (A1 "outreach budget"), and band distribution / no-show recall per band at the
policy thresholds 0.20 / 0.45. The V0 rule is a hard HIGH/LOW flag, not a probability, so it is
reported only as sensitivity, specificity, PPV, NPV and a single-operating-point AUC
((sensitivity + specificity) / 2); no Brier score or calibration is computed for it.
"""

from __future__ import annotations

import json
import random
import sys
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from config.settings import REPO_ROOT, PolicyThresholds, get_settings
from risk_service.features import FeatureVector
from risk_service.models.gbm import ARTIFACT_NAME
from scheduler.fallback_rule import fallback_band

SEED = 42
FEATURES_CSV = REPO_ROOT / "data" / "features.csv"
RESULTS_DIR = REPO_ROOT / "eval" / "results"
SPLIT = "test"


def set_seeds(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)


def calibration_table(y: np.ndarray, p: np.ndarray, bins: int = 5) -> list[dict]:
    order = np.argsort(p, kind="stable")
    rows = []
    for chunk in np.array_split(order, bins):
        rows.append(
            {
                "n": int(len(chunk)),
                "mean_predicted": float(p[chunk].mean()),
                "observed_noshow_rate": float(y[chunk].mean()),
            }
        )
    return rows


def band_table(y: np.ndarray, p: np.ndarray, t: PolicyThresholds) -> dict:
    bands = np.where(p >= t.high, "HIGH", np.where(p >= t.medium, "MEDIUM", "LOW"))
    total_pos = int(y.sum())
    out: dict = {}
    for b in ("LOW", "MEDIUM", "HIGH"):
        m = bands == b
        out[b] = {
            "n": int(m.sum()),
            "share": float(m.mean()),
            "observed_noshow_rate": float(y[m].mean()) if m.any() else None,
            "noshows_captured": int(y[m].sum()),
        }
    high = bands == "HIGH"
    medium_or_high = bands != "LOW"
    out["recall_noshow_at_high"] = float(y[high].sum() / total_pos)
    out["recall_noshow_at_medium_or_high"] = float(y[medium_or_high].sum() / total_pos)
    out["precision_noshow_at_high"] = float(y[high].mean()) if high.any() else None
    return out


def binary_flag_metrics(y: np.ndarray, flag: np.ndarray) -> dict:
    tp = int(((flag == 1) & (y == 1)).sum())
    fp = int(((flag == 1) & (y == 0)).sum())
    tn = int(((flag == 0) & (y == 0)).sum())
    fn = int(((flag == 0) & (y == 1)).sum())
    sens = tp / (tp + fn) if tp + fn else None
    spec = tn / (tn + fp) if tn + fp else None
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "flag_rate": float(flag.mean()),
        "sensitivity": sens,
        "specificity": spec,
        "ppv": tp / (tp + fp) if tp + fp else None,
        "npv": tn / (tn + fn) if tn + fn else None,
        "accuracy": (tp + tn) / len(y),
        "single_point_auc": (sens + spec) / 2 if sens is not None and spec is not None else None,
    }


def top_budget(y: np.ndarray, s: np.ndarray, share: float = 0.20) -> dict:
    """A1 metric: contact the top 20% by score (ties broken by row order, as in A1)."""
    budget = int(share * len(y))
    order = np.argsort(-s, kind="stable")[:budget]
    caught = int(y[order].sum())
    return {
        "budget": budget,
        "recall": caught / int(y.sum()),
        "precision": caught / budget,
    }


def probability_metrics(y: np.ndarray, p: np.ndarray, t: PolicyThresholds) -> dict:
    constant = bool(np.all(p == p[0]))
    return {
        "roc_auc": float(roc_auc_score(y, p)),
        "pr_auc": float(average_precision_score(y, p)),
        "brier_score": float(brier_score_loss(y, p)),
        "top20": top_budget(y, p),
        "constant_score": constant,
        "bands": band_table(y, p, t),
        "high_as_noshow": binary_flag_metrics(y, (p >= t.high).astype(int)),
        "calibration": [] if constant else calibration_table(y, p),
    }


def load_bundle(model_dir: Path) -> dict:
    path = model_dir / ARTIFACT_NAME
    if not path.exists():
        raise FileNotFoundError(f"{path} missing; run python -m training.train first")
    return joblib.load(path)


def evaluate(features_csv: Path, model_dir: Path) -> dict:
    df = pd.read_csv(features_csv)
    test = df[df["split"] == SPLIT]
    x = test[FeatureVector.names()].to_numpy(dtype=float)
    y = test["no_show"].to_numpy(dtype=int)
    bundle = load_bundle(model_dir)
    p = bundle["model"].predict_proba(x)[:, 1]
    t = PolicyThresholds()
    rule = np.array(
        [
            fallback_band(int(a), int(b)) == "HIGH"
            for a, b in zip(test["prior_noshows"], test["lead_days"], strict=True)
        ],
        dtype=int,
    )
    mock = np.full(len(y), 0.30)
    return {
        "model_version": bundle["version"],
        "model_type": "gbm",
        "split": SPLIT,
        "n_samples": int(len(y)),
        "n_patients": int(test["patient_key"].nunique()),
        "prevalence": float(y.mean()),
        "evaluated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "seed": SEED,
        "thresholds": {"medium": t.medium, "high": t.high},
        "trained_on": bundle.get("trained_on", {}),
        "v2_gbm": probability_metrics(y, p, t),
        "v0_rule": {
            "note": "hard HIGH/LOW flag, not a probability: no Brier or calibration. "
            "single_point_auc equals ROC-AUC computed on the 0/1 flag (as A1 did).",
            **binary_flag_metrics(y, rule),
            "top20_row_order_ties": top_budget(y, rule.astype(float)),
        },
        "v1_mock": {
            "note": "MockModel default constant 0.30 for every row (A3 V1)",
            **probability_metrics(y, mock, t),
        },
    }


def manifest_from(report: dict) -> dict:
    """The fields the RQ-08 activation gate reads (see risk_service/activation_gate.py)."""
    g = report["v2_gbm"]
    return {
        "model_version": report["model_version"],
        "model_type": report["model_type"],
        "roc_auc": g["roc_auc"],
        "pr_auc": g["pr_auc"],
        "brier_score": g["brier_score"],
        "n_samples": report["n_samples"],
        "split": report["split"],
        "evaluated_at": report["evaluated_at"],
        "source": "eval/evaluate.py on the PatientId-grouped held-out test split (seed 42)",
    }


def main() -> int:
    set_seeds()
    if not FEATURES_CSV.exists():
        print(f"missing {FEATURES_CSV}; run python -m training.prepare_data", file=sys.stderr)
        return 1
    settings = get_settings()
    report = evaluate(FEATURES_CSV, Path(settings.model_dir))
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "a4_test_split_metrics.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    eval_dir = Path(settings.eval_dir)
    eval_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = eval_dir / f"{report['model_version']}.json"
    manifest_path.write_text(json.dumps(manifest_from(report), indent=2), encoding="utf-8")
    g = report["v2_gbm"]
    print(f"model {report['model_version']} on {report['n_samples']} test rows")
    print(f"ROC-AUC {g['roc_auc']:.4f}  PR-AUC {g['pr_auc']:.4f}  Brier {g['brier_score']:.4f}")
    print(f"manifest -> {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
