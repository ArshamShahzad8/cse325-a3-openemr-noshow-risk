"""Independent re-check of eval/a4_results.csv against the metrics JSON (stdlib only).

Run: python eval/a4_verify_results.py   (exit 0 = every recomputed value matches)
"""

import csv
import json
import math
import statistics
import sys

rows = list(csv.DictReader(open("eval/a4_results.csv", newline="")))
m = json.load(open("eval/results/a4_comparison_metrics.json"))
cases = {r["case_id"]: r for r in csv.DictReader(open("eval/a4_test_cases.csv", newline=""))}
ok = True


def check(name, cond):
    global ok
    ok &= bool(cond)
    print(("OK   " if cond else "FAIL ") + name)


cols = [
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
check("210 rows", len(rows) == 210)
check("header exactly the 12 required columns", list(rows[0].keys()) == cols)
check(
    "V0 30 rows, V1 90, V2 90",
    [sum(r["version"] == v for r in rows) for v in ("V0", "V1", "V2")] == [30, 90, 90],
)
check(
    "unique (version, run, case)",
    len({(r["version"], r["run_number"], r["case_id"]) for r in rows}) == 210,
)
check("every case appears 7 times", all(sum(r["case_id"] == c for r in rows) == 7 for c in cases))
check(
    "category/expected match the case file",
    all(
        cases[r["case_id"]]["category"] == r["category"]
        and cases[r["case_id"]]["expected_label"] == r["expected_label"]
        for r in rows
    ),
)
check(
    "no empty field except score for V0",
    all(all(r[c] != "" for c in cols if c != "score") for r in rows)
    and all((r["score"] == "") == (r["version"] == "V0") for r in rows),
)
check(
    "predicted label follows band (HIGH<->NO_SHOW)",
    all((r["risk_band"] == "HIGH") == (r["predicted_label"] == "NO_SHOW") for r in rows),
)
check(
    "pass_fail = predicted == expected",
    all((r["pass_fail"] == "PASS") == (r["predicted_label"] == r["expected_label"]) for r in rows),
)
check(
    "V1/V2 band follows score and thresholds 0.20/0.45",
    all(
        r["risk_band"]
        == (
            "HIGH"
            if float(r["score"]) >= 0.45
            else "MEDIUM"
            if float(r["score"]) >= 0.20
            else "LOW"
        )
        for r in rows
        if r["version"] != "V0"
    ),
)
check(
    "V0 band follows the rule",
    all(
        r["risk_band"]
        == (
            "HIGH"
            if float(cases[r["case_id"]]["prior_noshows"]) >= 1
            or float(cases[r["case_id"]]["lead_days"]) > 14
            else "LOW"
        )
        for r in rows
        if r["version"] == "V0"
    ),
)
check(
    "response times finite and > 0",
    all(
        math.isfinite(float(r["response_time_ms"])) and float(r["response_time_ms"]) > 0
        for r in rows
    ),
)
for v, d in m["versions"].items():
    vr = [r for r in rows if r["version"] == v]
    for run, s in d["runs"].items():
        rr = [r for r in vr if r["run_number"] == run]
        p = sum(r["pass_fail"] == "PASS" for r in rr)
        check(
            f"{v} run {run}: pass {p}/{len(rr)} == json {s['pass']}/{s['n']}",
            (p, len(rr)) == (s["pass"], s["n"]),
        )
        for cat, cs in s["by_category"].items():
            cp = sum(r["pass_fail"] == "PASS" for r in rr if r["category"] == cat)
            cn = sum(r["category"] == cat for r in rr)
            check(f"{v} run {run} {cat}: {cp}/{cn}", (cp, cn) == (cs["pass"], cs["n"]))
        for cls, cm in s["classes"].items():
            tp = sum(r["predicted_label"] == cls and r["expected_label"] == cls for r in rr)
            pr = sum(r["predicted_label"] == cls for r in rr)
            ac = sum(r["expected_label"] == cls for r in rr)
            prec = round(100 * tp / pr, 2) if pr else None
            rec = round(100 * tp / ac, 2) if ac else None
            check(
                f"{v} run {run} {cls}: precision {prec} recall {rec}",
                (tp, pr, ac, prec, rec)
                == (cm["tp"], cm["predicted"], cm["actual"], cm["precision_pct"], cm["recall_pct"]),
            )
        fb = sum(r["fallback_used"] == "True" for r in rr)
        check(f"{v} run {run}: fallback {fb}", fb == s["fallback_used"])
    t = sorted(float(r["response_time_ms"]) for r in vr)
    med = statistics.median(t)
    p95 = t[math.ceil(0.95 * len(t)) - 1]
    check(
        f"{v} latency median {med:.4f} p95 {p95:.4f} max {t[-1]:.4f}",
        (round(med, 4), round(p95, 4), round(t[-1], 4))
        == (d["latency_ms"]["median"], d["latency_ms"]["p95_nearest_rank"], d["latency_ms"]["max"]),
    )
    runs = sorted({r["run_number"] for r in vr})
    same = sum(len({r["pass_fail"] for r in vr if r["case_id"] == c}) == 1 for c in cases)
    check(
        f"{v} consistency {same}/30 over {len(runs)} run(s)",
        same == d["consistency"]["cases_same_pass_fail_all_runs"],
    )
r1 = {(r["version"], r["case_id"]): r["pass_fail"] for r in rows if r["run_number"] == "1"}
for a, b in (("V2", "V0"), ("V2", "V1")):
    for sa in ("PASS", "FAIL"):
        for sb in ("PASS", "FAIL"):
            ids = sorted(c for c in cases if r1[(a, c)] == sa and r1[(b, c)] == sb)
            check(
                f"{a} {sa} / {b} {sb}: {len(ids)}",
                ids == m["case_by_case_run1"][f"{a}_vs_{b}"][f"{a}_{sa}__{b}_{sb}"]["case_ids"],
            )
print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
