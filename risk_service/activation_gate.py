"""RQ-08 model activation gate: an unevaluated or weak model must never become active.

Assignment 4 repair. The A3 report (Section 3, "RQ-08 Model Activation Gate") describes
this gate, but the commit that contained it (d558ab1) was never pushed to the shared
repository, so `a3-final` (755483f) has no gate. This module implements the rules exactly
as the A3 report states them:

  * the mock model is exempt only while ALLOW_MOCK_MODEL is true (default, as in A3);
  * any other model is REJECTED if its artifact is missing, if EVAL_DIR has no evaluation
    manifest named <model_version>.json, if the manifest's model_version differs, if a
    metric is missing or not finite, or if it misses a threshold:
    ROC-AUC >= 0.65, PR-AUC >= 0.30, Brier <= 0.25, n_samples >= 50.

A rejected model is recorded with is_active = 0, never replaces the active model, and
/score answers 503 so the scheduler uses the deterministic rule.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

PASSED = "PASSED"
REJECTED = "REJECTED"
EXEMPT_MOCK = "EXEMPT_MOCK"


class ActivationGateError(RuntimeError):
    """Raised by /score when the configured model was rejected by the gate."""


@dataclass(frozen=True)
class GateThresholds:
    min_roc_auc: float = 0.65
    min_pr_auc: float = 0.30
    max_brier_score: float = 0.25
    min_eval_samples: int = 50


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    gate_status: str
    reason: str
    model_type: str
    model_version: str
    metrics_path: str | None = None


def manifest_path(eval_dir: str | Path, model_version: str) -> Path:
    return Path(eval_dir) / f"{model_version}.json"


def _reject(model_type: str, version: str, reason: str, path: Path | None = None) -> GateDecision:
    return GateDecision(False, REJECTED, reason, model_type, version, str(path) if path else None)


def _number(manifest: dict, key: str) -> float | None:
    value = manifest.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def evaluate_activation_gate(
    model_type: str,
    model_version: str,
    artifact_path: str | Path | None,
    eval_dir: str | Path,
    thresholds: GateThresholds | None = None,
    allow_mock: bool = True,
) -> GateDecision:
    t = thresholds or GateThresholds()
    model_type = model_type.lower()
    if model_type == "mock":
        if allow_mock:
            return GateDecision(True, EXEMPT_MOCK, "mock model allowed", model_type, model_version)
        return _reject(model_type, model_version, "mock model not allowed (ALLOW_MOCK_MODEL)")
    if artifact_path is None or not Path(artifact_path).exists():
        return _reject(model_type, model_version, "no trained artifact")
    path = manifest_path(eval_dir, model_version)
    if not path.exists():
        return _reject(model_type, model_version, "no evaluation manifest", path)
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _reject(model_type, model_version, "evaluation manifest unreadable", path)
    if not isinstance(manifest, dict) or manifest.get("model_version") != model_version:
        return _reject(model_type, model_version, "manifest model_version mismatch", path)
    roc, pr, brier = (_number(manifest, k) for k in ("roc_auc", "pr_auc", "brier_score"))
    n = _number(manifest, "n_samples")
    if roc is None or pr is None or brier is None or n is None:
        return _reject(model_type, model_version, "manifest metric missing or not finite", path)
    failures = []
    if n < t.min_eval_samples:
        failures.append(f"n_samples {int(n)} < {t.min_eval_samples}")
    if roc < t.min_roc_auc:
        failures.append(f"roc_auc {roc:.4f} < {t.min_roc_auc}")
    if pr < t.min_pr_auc:
        failures.append(f"pr_auc {pr:.4f} < {t.min_pr_auc}")
    if brier > t.max_brier_score:
        failures.append(f"brier_score {brier:.4f} > {t.max_brier_score}")
    if failures:
        return _reject(model_type, model_version, "; ".join(failures), path)
    reason = f"roc_auc {roc:.4f}, pr_auc {pr:.4f}, brier {brier:.4f}, n {int(n)}"
    return GateDecision(True, PASSED, reason, model_type, model_version, str(path))
