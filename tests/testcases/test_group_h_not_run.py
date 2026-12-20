"""TC-35..TC-39.

TC-35..37 (UI) are still not executable: the web UI described in the A3 report was in the
unpushed commit d558ab1 and is not in this repository.

TC-38/39 were Blocked in A3 because eval/evaluate.py was a placeholder. A4 implements the
evaluation (eval/evaluate.py), so they now run with the definitions from the A3 report's
test table: TC-38 "baseline and AI evaluated on the same split with seed 42" and TC-39
"evaluation reproducibility: run TC-38 twice, identical metrics" (A4 change, see
docs/a4/regression_summary.csv). Both need the trained artifact and data/features.csv and
skip with a reason if those have not been produced.
"""

import json
import math

import pytest

from config.settings import REPO_ROOT
from risk_service.activation_gate import evaluate_activation_gate

NO_UI = "Not run - no UI in this repository (A3 UI commit d558ab1 was never pushed)"
MODEL_DIR = REPO_ROOT / "data" / "models"
EVAL_DIR = REPO_ROOT / "eval" / "results"
FEATURES_CSV = REPO_ROOT / "data" / "features.csv"


@pytest.mark.skip(reason=NO_UI)
def test_tc35_ui():
    pass


@pytest.mark.skip(reason=NO_UI)
def test_tc36_ui():
    pass


@pytest.mark.skip(reason=NO_UI)
def test_tc37_ui():
    pass


needs_artifacts = pytest.mark.skipif(
    not ((MODEL_DIR / "gbm.joblib").exists() and FEATURES_CSV.exists()),
    reason="needs the trained artifact and data/features.csv (README: training commands)",
)


def _evaluate() -> dict:
    from eval.evaluate import evaluate, set_seeds

    set_seeds()
    return evaluate(FEATURES_CSV, MODEL_DIR)


@needs_artifacts
def test_tc38_model_evaluation():
    """RQ-08: the V0 rule and the V2 model are evaluated on the same held-out test split
    (seed 42); the stored manifest matches the artifact and the gate follows the numbers."""
    from eval.evaluate import manifest_from

    report = _evaluate()
    assert report["split"] == "test" and report["seed"] == 42
    rule, gbm = report["v0_rule"], report["v2_gbm"]
    n_rule = rule["tp"] + rule["fp"] + rule["tn"] + rule["fn"]
    n_gbm = sum(gbm["high_as_noshow"][k] for k in ("tp", "fp", "tn", "fn"))
    assert n_rule == n_gbm == report["n_samples"] >= 50
    manifest = manifest_from(report)
    for key in ("roc_auc", "pr_auc", "brier_score"):
        assert math.isfinite(manifest[key]) and 0.0 <= manifest[key] <= 1.0
    stored = json.loads((EVAL_DIR / f"{manifest['model_version']}.json").read_text())
    for key in ("model_version", "roc_auc", "pr_auc", "brier_score", "n_samples"):
        assert stored[key] == manifest[key], key
    decision = evaluate_activation_gate(
        "gbm", manifest["model_version"], MODEL_DIR / "gbm.joblib", EVAL_DIR
    )
    expected = (
        manifest["roc_auc"] >= 0.65
        and manifest["pr_auc"] >= 0.30
        and manifest["brier_score"] <= 0.25
    )
    assert decision.allowed is expected


@needs_artifacts
def test_tc39_model_evaluation():
    """RQ-08: running the TC-38 evaluation twice with seed 42 gives identical metrics."""
    first, second = _evaluate(), _evaluate()
    for report in (first, second):
        report.pop("evaluated_at")
    assert first == second
