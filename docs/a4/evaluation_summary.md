# Assignment 4 — Evaluation summary (Q3)

All numbers below come from `eval/a4_results.csv` (210 rows) and
`eval/results/a4_comparison_metrics.json`, produced by `python -m eval.a4_compare` on
2026-12-20 (Python 3.13.18, Linux x86_64 cloud container, scikit-learn 1.6.1), and from
`eval/results/a4_test_split_metrics.json` produced by `python -m eval.evaluate`. They were
re-checked against the raw rows by an independent recomputation
(`docs/a4/verification.txt`).

Versions: **V0** rule `HIGH if prior_noshows >= 1 or lead_days > 14`; **V1** `MockModel()`
A3 defaults (`mock-0.1`, constant 0.30); **V2** `gbm-a4-f1763c3919` (calibrated
HistGradientBoosting, loaded by `GBMModel` through the registry and the RQ-08 gate; gate
status **PASSED**: ROC-AUC 0.7173, PR-AUC 0.3306, Brier 0.1443, n = 22,151).

Pass rule: predicted NO_SHOW ⇔ band HIGH; LOW/MEDIUM ⇒ ATTENDED; pass if equal to the
real outcome. 30 cases: 15 common, 10 rare, 5 difficult; 15 no-shows and 15 attended
(deliberately enriched; real prevalence ≈ 20 %).

## Q3(a) Results table

| Measure | V0 Traditional | V1 AI (A3) | V2 AI (A4) |
|---|---|---|---|
| Pass rate, all cases | 15/30 (50.0 %) | Run 1, 2, 3: 15/30, 15/30, 15/30 (50.0 % each) | Run 1, 2, 3: 15/30, 15/30, 15/30 (50.0 % each) |
| Pass rate common / rare / difficult (run 1) | 7/15 (46.7 %) / 5/10 (50.0 %) / 3/5 (60.0 %) | 8/15 (53.3 %) / 5/10 (50.0 %) / 2/5 (40.0 %) | 8/15 (53.3 %) / 5/10 (50.0 %) / 2/5 (40.0 %) |
| NO_SHOW precision / recall (run 1) | 8/16 = 50.0 % / 8/15 = 53.3 % | no HIGH output: undefined (0/0) / 0/15 = 0.0 % | no HIGH output: undefined (0/0) / 0/15 = 0.0 % |
| ATTENDED precision / recall (run 1) | 7/14 = 50.0 % / 7/15 = 46.7 % | 15/30 = 50.0 % / 15/15 = 100.0 % | 15/30 = 50.0 % / 15/15 = 100.0 % |
| Bands produced (run 1) | LOW 14, HIGH 16 | MEDIUM 30 | LOW 8, MEDIUM 22, HIGH 0 |
| Consistency: same pass/fail in all three runs | Not needed (fixed rule; 1 run) | 30/30 (100 %); identical scores 30/30 | 30/30 (100 %); identical scores 30/30 |
| Cases where the fallback was used | Not applicable | 0 of 90 calls | 0 of 90 calls |
| Response time, median / p95 / max (ms) | 0.0084 / 0.0259 / 0.1159 (30 calls) | 0.0092 / 0.0175 / 0.0329 (90 calls) | 1.3209 / 1.7661 / 2.4652 (90 calls) |
| External API cost per 1,000 requests | $0 (no external API) | $0 (no external API) | $0 (no external API) |
| Local compute per 1,000 requests (estimate) | ≈ 0.008 CPU-s | ≈ 0.009 CPU-s | ≈ 1.32 CPU-s ≈ $0.0000076 |

**Measured code path** (same for all versions, inside one `time.perf_counter_ns()` timer):
`FeatureVector` from the case row → `validate_features` → version step (V0
`fallback_band`; V1/V2 adapter `predict()`) → `validate_score` → `policy_engine.band_for`
with the default thresholds. HTTP, SQLite and the feature builder are outside the timer
(A3 TC-31 measured the full HTTP `/score` path with the mock at p95 13.792 ms). Times are
single-process measurements on one shared cloud container, not benchmarks. p95 is the
nearest-rank value (an actually measured time).

**Cost estimate.** None of the versions calls an external API, so the API cost is $0 per
1,000 requests for all three. Local compute: V2 median 1.3209 ms per call × 1,000 =
1.32 CPU-seconds. At an assumed AWS t3.medium on-demand price of $0.0416 per hour for
2 vCPUs (us-east-1 Linux list price; check the current price on the AWS on-demand
pricing page), one vCPU-second costs 0.0416 / 2 / 3600 = $0.00000578, so 1.32 s ≈
**$0.0000076 per 1,000 requests**. V0 and V1 are about 150 times cheaper but the amount is
negligible for all three; memory for the V2 artifact (loaded once) is the only real
resource difference.

### Worked calculations (run 1)

* **Pass rate**, V0: passes = 15 of 30 rows → 15 / 30 × 100 = **50.0 %**.
* **Category pass rate**, V0 difficult: A4-01 PASS, A4-02 FAIL, A4-03 PASS, A4-04 FAIL,
  A4-05 PASS → 3 / 5 = **60.0 %**.
* **NO_SHOW precision**, V0: predicted NO_SHOW (HIGH) = 16 rows, of which 8 are real
  no-shows → 8 / 16 = **50.0 %**. V1 and V2 never output HIGH, so the denominator is 0 and
  precision is undefined (reported as "undefined", not 0 or 100).
* **NO_SHOW recall**, V0: real no-shows = 15, of which 8 were predicted HIGH → 8 / 15 =
  **53.3 %**. V2: 0 / 15 = **0.0 %**.
* **ATTENDED recall**, V2: real attended = 15, all 15 predicted ATTENDED → **100 %**.
* **Consistency**, V2: for each of the 30 case IDs, pass/fail in runs 1, 2, 3 is equal →
  30 / 30 = **100 %** (and the scores are bit-identical).
* **Median latency**, V2: the 90 V2 `response_time_ms` values sorted; the median is the
  mean of the 45th and 46th values = **1.3209 ms**; p95 = value at rank ceil(0.95 × 90) =
  86 = **1.7661 ms**.

## Q3(b) Case-by-case comparison (run 1)

**V2 against V0**

| | V0 passed | V0 failed |
|---|---|---|
| **V2 passed** | 7 (A4-01, 13, 17, 18, 19, 22, 23) | 8 (A4-04, 06, 07, 10, 14, 16, 20, 21) |
| **V2 failed** | 8 (A4-03, 05, 08, 09, 11, 12, 27, 29) | 7 (A4-02, 15, 24, 25, 26, 28, 30) |

**V2 against V1**

| | V1 passed | V1 failed |
|---|---|---|
| **V2 passed** | 15 | 0 |
| **V2 failed** | 0 | 15 |

What the counts show: the equal totals (15 / 30) hide a complete swap against V0. V2 fixes
8 cases that V0 got wrong, all of them **attended** patients that the rule flagged HIGH
(long lead time or a past no-show), and breaks 8 cases that V0 got right, all of them
**no-shows** that the rule caught. Against V1 there is no difference at all: because V2's
highest score on these 30 cases is 0.361, below the HIGH threshold 0.45, V2 behaves like
V1's constant MEDIUM for the binary pass rule — it predicts "attend" for everyone, so it
passes exactly the 15 attended cases.

## Predictive metrics on the whole held-out test split (A1 Q4(a) measures)

22,151 appointments of 12,460 test patients (no-show prevalence 19.9 %), from
`eval/results/a4_test_split_metrics.json`. These use real prevalence, unlike the 30 cases.

| Measure | V0 rule (hard flag) | V1 mock (constant 0.30) | V2 calibrated GBM |
|---|---|---|---|
| ROC-AUC | 0.601 (single operating point of a 0/1 flag) | 0.500 | **0.717** |
| PR-AUC | n/a (not a ranking) | 0.199 (= prevalence) | **0.331** |
| Brier score | n/a (no probability) | 0.170 | **0.144** |
| Recall / precision when the top 20 % are contacted (4,430 calls) | 0.310 / 0.309 (ties broken by row order, as in A1) | 0.191 / 0.191 (all tied) | **0.344 / 0.343** |
| Share flagged HIGH | 33.1 % | 0 % | 0.9 % |
| No-show recall / precision at HIGH | 49.4 % / 29.7 % | 0 % / undefined | 1.8 % / 40.3 % |
| Calibration (5 bins, mean predicted → observed) | n/a | n/a | 0.035→0.029, 0.093→0.091, 0.239→0.240, 0.283→0.294, 0.350→0.344 |

A1's targets: ROC-AUC at least 0.02 above the rule (0.717 vs 0.601: **met**); top-20 %
recall above the rule (0.344 vs 0.310: **met**); Brier not worse than the current version
(0.144 vs mock 0.170: **met**). A1 reported 0.741 for its GBM; A4's 0.717 is lower because
A4 removes features the FeatureVector contract does not have (age, SMS, neighbourhood,
chronic conditions) and fixes A1's history leakage (A1 counted earlier no-shows by
appointment date, including outcomes not yet known at booking time).

So V2 **ranks** patients better than V0 on 22,151 real appointments and is well
calibrated, but a calibrated probability rarely reaches 0.45 when only 20 % of patients
miss appointments, so under the application's fixed HIGH threshold it almost never says
"no-show" (0.9 % of appointments, 0 of the 30 cases).
