"""RQ-08 activation gate rules (A4 repair, see risk_service/activation_gate.py)."""

import json

import pytest

from risk_service.activation_gate import PASSED, REJECTED, evaluate_activation_gate


@pytest.mark.parametrize(
    "manifest, reason_part",
    [
        ({"roc_auc": 0.64, "pr_auc": 0.40, "brier_score": 0.10, "n_samples": 500}, "roc_auc"),
        ({"roc_auc": 0.80, "pr_auc": 0.29, "brier_score": 0.10, "n_samples": 500}, "pr_auc"),
        ({"roc_auc": 0.80, "pr_auc": 0.40, "brier_score": 0.26, "n_samples": 500}, "brier"),
        ({"roc_auc": 0.80, "pr_auc": 0.40, "brier_score": 0.10, "n_samples": 49}, "n_samples"),
        ({"roc_auc": "0.9", "pr_auc": 0.40, "brier_score": 0.10, "n_samples": 500}, "missing"),
        ({"roc_auc": 0.65, "pr_auc": 0.30, "brier_score": 0.25, "n_samples": 50}, None),
    ],
    ids=["roc", "pr", "brier", "samples", "not-number", "exact-limits"],
)
def test_rq08_gate_thresholds(tmp_path, manifest, reason_part):
    """RQ-08: the gate applies the A3 thresholds to the evaluation manifest (limits
    inclusive), and refuses a missing or mismatched manifest. (A4 requirement test.)"""
    artifact = tmp_path / "gbm.joblib"
    artifact.write_bytes(b"x")
    (tmp_path / "gbm-v.json").write_text(json.dumps({"model_version": "gbm-v", **manifest}))
    decision = evaluate_activation_gate("gbm", "gbm-v", artifact, tmp_path)
    if reason_part is None:
        assert decision.gate_status == PASSED and decision.allowed
    else:
        assert decision.gate_status == REJECTED and not decision.allowed
        assert reason_part in decision.reason
    assert not evaluate_activation_gate("gbm", "gbm-other", artifact, tmp_path).allowed
    (tmp_path / "gbm-w.json").write_text(json.dumps({"model_version": "gbm-v", **manifest}))
    mismatch = evaluate_activation_gate("gbm", "gbm-w", artifact, tmp_path)
    assert mismatch.reason == "manifest model_version mismatch"
