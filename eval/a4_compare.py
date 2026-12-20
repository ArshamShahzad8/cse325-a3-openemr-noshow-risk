"""Assignment 4 Q3: run V0, V1 and V2 on the same 30 cases and compute every measure.

    python -m eval.a4_compare            # writes eval/a4_results.csv (210 rows) + metrics
    python -m eval.a4_compare --summary  # recompute metrics from an existing results CSV

Versions (identical fixtures, settings, features and timer boundary; only the version step
differs):
  V0  scheduler.fallback_rule.fallback_band            1 run
  V1  MockModel() with its A3 defaults (0.30, mock-0.1) 3 runs
  V2  GBMModel(MODEL_DIR) loaded through the registry   3 runs
      and the RQ-08 activation gate (load_model_with_gate)

Measured code path for every row (inside one perf_counter_ns() timer):
  FeatureVector(case row) -> validate_features -> version step -> validate_score
  -> policy_engine.band_for(PolicyThresholds()) ; on any model exception, invalid output or
  a model call slower than the client budget (RISK_TIMEOUT_MS, 300 ms) the fallback rule
  answers and fallback_used=True, as the scheduler would do.
HTTP, SQLite and the feature builder are outside the timer (the Kaggle rows have no
OpenEMR database behind them); they are identical for all versions and were measured in A3.

Pass rule (docs/a4/evaluation_plan.md): predicted NO_SHOW <=> band HIGH; LOW/MEDIUM =>
ATTENDED. A row passes when the predicted label equals the real Kaggle outcome.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from config.settings import REPO_ROOT, PolicyThresholds, get_settings
from risk_service.features import FeatureVector
from risk_service.models.mock import MockModel
from risk_service.validator import validate_features, validate_score
from scheduler.fallback_rule import fallback_band
from scheduler.policy_engine import band_for

CASES_CSV = REPO_ROOT / "eval" / "a4_test_cases.csv"
RESULTS_CSV = REPO_ROOT / "eval" / "a4_results.csv"
METRICS_JSON = REPO_ROOT / "eval" / "results" / "a4_comparison_metrics.json"
RUNS = {"V0": 1, "V1": 3, "V2": 3}
COLUMNS = [
    "case_id",
    "category",
    "expected_label",
    "version",
    "run_number",
    "predicted_label",
    "score",
    "risk_band",
    "pass_fail",
    "response_time_ms",
    "fallback_used",
    "model_version",
]
RULE_VERSION = "rule-v0 (prior_noshows>=1 or lead_days>14)"


class ModelTimeoutError(TimeoutError):
    pass


@dataclass
class Scorer:
    version: str
    model: object | None  # None = V0 rule
    model_version: str
    budget_ms: float
    gate_note: str = ""


def label_for(band: str) -> str:
    return "NO_SHOW" if band == "HIGH" else "ATTENDED"


def case_features(row: pd.Series) -> FeatureVector:
    return FeatureVector(**{n: float(row[n]) for n in FeatureVector.names()})


def score_once(scorer: Scorer, fv: FeatureVector, t: PolicyThresholds) -> dict:
    """One timed call through the shared scoring path."""
    start = time.perf_counter_ns()
    score: float | None = None
    fallback = False
    validate_features(fv)
    if scorer.model is None:
        band = fallback_band(int(fv.prior_noshows), int(fv.lead_days))
    else:
        try:
            raw = scorer.model.predict(fv)
            if (time.perf_counter_ns() - start) / 1e6 > scorer.budget_ms:
                raise ModelTimeoutError("model slower than client budget")
            score = validate_score(raw)
            band = band_for(score, t)
        except Exception:  # noqa: BLE001 - any AI failure -> deterministic fallback
            score = None
            fallback = True
            band = fallback_band(int(fv.prior_noshows), int(fv.lead_days))
    elapsed_ms = (time.perf_counter_ns() - start) / 1e6
    return {"score": score, "band": band, "fallback": fallback, "ms": elapsed_ms}


def build_scorers(settings) -> dict[str, Scorer]:
    budget = float(settings.risk_timeout_ms)
    v1 = MockModel()  # A3 default configuration: score 0.30, delay 0, version mock-0.1
    scorers = {
        "V0": Scorer("V0", None, RULE_VERSION, budget),
        "V1": Scorer("V1", v1, v1.version, budget),
    }
    scorers["V2"] = build_v2(settings, budget)
    return scorers


def build_v2(settings, budget: float) -> Scorer:
    """Load V2 exactly as the service does (registry + RQ-08 gate)."""
    from dataclasses import replace

    from risk_service.registry import load_model

    gbm_settings = replace(settings, active_model="gbm")
    try:
        from risk_service.registry import load_model_with_gate
    except ImportError:  # pre-gate tree: cannot happen on a3-final or later
        model = load_model(gbm_settings)
        return Scorer("V2", model, model.version, budget, "no gate in this tree")
    model, gate = load_model_with_gate(gbm_settings)
    note = f"gate_status={gate.gate_status}; allowed={gate.allowed}; reason={gate.reason}"
    if not gate.allowed:
        # production behaviour when the gate rejects: /score answers 503 -> rule fallback
        return Scorer("V2", _Rejected(model.version), model.version, budget, note)
    return Scorer("V2", model, model.version, budget, note)


class _Rejected:
    def __init__(self, version: str) -> None:
        self.version = version

    def predict(self, features: FeatureVector) -> float:
        raise RuntimeError("model rejected by RQ-08 activation gate (503)")


def run(cases: pd.DataFrame, scorers: dict[str, Scorer]) -> list[dict]:
    t = PolicyThresholds()
    rows: list[dict] = []
    for version, n_runs in RUNS.items():
        scorer = scorers[version]
        score_once(scorer, case_features(cases.iloc[0]), t)  # untimed warm-up
        for run_number in range(1, n_runs + 1):
            for _, case in cases.iterrows():
                r = score_once(scorer, case_features(case), t)
                predicted = label_for(r["band"])
                rows.append(
                    {
                        "case_id": case["case_id"],
                        "category": case["category"],
                        "expected_label": case["expected_label"],
                        "version": version,
                        "run_number": run_number,
                        "predicted_label": predicted,
                        "score": "" if r["score"] is None else f"{r['score']:.6f}",
                        "risk_band": r["band"],
                        "pass_fail": "PASS" if predicted == case["expected_label"] else "FAIL",
                        "response_time_ms": f"{r['ms']:.4f}",
                        "fallback_used": str(r["fallback"]),
                        "model_version": scorer.model_version,
                    }
                )
    return rows


# ---------------------------------------------------------------- metrics from the CSV


def _pct(n: int, d: int) -> float | None:
    return round(100.0 * n / d, 2) if d else None


def _p95(values: list[float]) -> float:
    """Nearest-rank p95 (no interpolation), so the value is an actual measured time."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def class_metrics(df: pd.DataFrame) -> dict:
    out = {}
    for cls in ("NO_SHOW", "ATTENDED"):
        tp = int(((df.predicted_label == cls) & (df.expected_label == cls)).sum())
        pred = int((df.predicted_label == cls).sum())
        actual = int((df.expected_label == cls).sum())
        out[cls] = {
            "tp": tp,
            "predicted": pred,
            "actual": actual,
            "precision_pct": _pct(tp, pred),
            "recall_pct": _pct(tp, actual),
        }
    return out


def summarize(results: pd.DataFrame) -> dict:
    summary: dict = {"rows": int(len(results)), "versions": {}}
    for version, vdf in results.groupby("version", sort=True):
        v: dict = {"model_version": sorted(vdf.model_version.unique().tolist()), "runs": {}}
        for run_number, rdf in vdf.groupby("run_number"):
            passes = int((rdf.pass_fail == "PASS").sum())
            per_cat = {}
            for cat, cdf in rdf.groupby("category"):
                cp = int((cdf.pass_fail == "PASS").sum())
                per_cat[cat] = {"pass": cp, "n": int(len(cdf)), "pct": _pct(cp, len(cdf))}
            cm = rdf.assign(predicted_label=rdf.predicted_label)
            v["runs"][int(run_number)] = {
                "pass": passes,
                "n": int(len(rdf)),
                "pct": _pct(passes, len(rdf)),
                "by_category": per_cat,
                "classes": class_metrics(cm),
                "fallback_used": int((rdf.fallback_used.astype(str) == "True").sum()),
                "bands": {b: int((rdf.risk_band == b).sum()) for b in ("LOW", "MEDIUM", "HIGH")},
            }
        times = vdf.response_time_ms.astype(float).tolist()
        v["latency_ms"] = {
            "n_calls": len(times),
            "median": round(statistics.median(times), 4),
            "p95_nearest_rank": round(_p95(times), 4),
            "max": round(max(times), 4),
        }
        pivot = vdf.pivot(index="case_id", columns="run_number", values="pass_fail")
        same = int((pivot.nunique(axis=1) == 1).sum())
        v["consistency"] = {
            "runs": int(pivot.shape[1]),
            "cases_same_pass_fail_all_runs": same,
            "n_cases": int(pivot.shape[0]),
            "pct": _pct(same, pivot.shape[0]),
        }
        spivot = vdf.pivot(index="case_id", columns="run_number", values="score")
        v["consistency"]["cases_identical_score_all_runs"] = int(
            (spivot.astype(str).nunique(axis=1) == 1).sum()
        )
        v["fallback_used_total"] = int((vdf.fallback_used.astype(str) == "True").sum())
        summary["versions"][version] = v
    summary["case_by_case_run1"] = {
        "V2_vs_V0": two_by_two(results, "V2", "V0"),
        "V2_vs_V1": two_by_two(results, "V2", "V1"),
    }
    return summary


def two_by_two(results: pd.DataFrame, a: str, b: str) -> dict:
    r1 = results[results.run_number == 1]
    pa = r1[r1.version == a].set_index("case_id").pass_fail
    pb = r1[r1.version == b].set_index("case_id").pass_fail
    pb = pb.reindex(pa.index)
    cells = {}
    for sa in ("PASS", "FAIL"):
        for sb in ("PASS", "FAIL"):
            ids = sorted(pa[(pa == sa) & (pb == sb)].index.tolist())
            cells[f"{a}_{sa}__{b}_{sb}"] = {"count": len(ids), "case_ids": ids}
    return cells


def write_rows(rows: list[dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--summary", action="store_true", help="only recompute metrics")
    args = parser.parse_args(argv)
    if not args.summary:
        if not CASES_CSV.exists():
            print(f"missing {CASES_CSV}; run python -m eval.select_a4_cases", file=sys.stderr)
            return 1
        cases = pd.read_csv(CASES_CSV)
        settings = get_settings()
        scorers = build_scorers(settings)
        rows = run(cases, scorers)
        write_rows(rows, RESULTS_CSV)
        meta = {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "timer": "time.perf_counter_ns",
            "client_budget_ms": settings.risk_timeout_ms,
            "v2_gate": scorers["V2"].gate_note,
        }
    else:
        meta = {}
    results = pd.read_csv(RESULTS_CSV, dtype={"score": str})
    summary = summarize(results)
    if meta:
        summary["environment"] = meta
    elif METRICS_JSON.exists():
        summary["environment"] = json.loads(METRICS_JSON.read_text()).get("environment", {})
    METRICS_JSON.parent.mkdir(parents=True, exist_ok=True)
    METRICS_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"{summary['rows']} rows -> {RESULTS_CSV}")
    for version, v in summary["versions"].items():
        runs = ", ".join(f"run {k}: {r['pass']}/{r['n']}" for k, r in v["runs"].items())
        print(f"{version}: {runs}; latency {v['latency_ms']}")
    print(f"metrics -> {METRICS_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
