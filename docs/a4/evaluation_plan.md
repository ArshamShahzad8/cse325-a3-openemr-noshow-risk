# Assignment 4 — Evaluation plan (written before any evaluation run)

_Written 2026-12-20, before the 30-case comparison, the regression runs and before any
V2 prediction on the test split was looked at. The test cases were selected at
2026-12-20 14:56:52 UTC by `python -m eval.select_a4_cases` (no model is loaded by that
script). SHA-256 of `eval/a4_test_cases.csv` at selection time (after a wording fix to the
`source` column only):
`631ca99cbce8c231294a2b9fd9e49b9cb6a12508059eefe6a907af972c4c96dc`._

## 1. Selected AI module

**No-Show Risk Scoring Module** (`risk_service/`: `features.py`, `validator.py`,
`models/*`, `registry.py`, `app.py` `/score`; consumed by `scheduler/risk_client.py`,
`scheduler/policy_engine.py`). Requirements: RQ-01 (score stored), RQ-02 (band logic),
RQ-06 (300 ms), RQ-07 / RQ-11 (non-blocking booking, fallback), RQ-08 (model activation
gate), RQ-12 (input validation), RQ-14 (output validation), RQ-15 (consistent behaviour).

Reason for choosing it: it is the only module whose AI part is still a placeholder.
Assignment 3 ran it only with `MockModel` (constant 0.30), so no predictive result exists.

## 2. Weakness addressed (from Assignment 3)

Assignment 3 report, Section 6.3 Q4(c), **Failure Case 6 (RQ-08 / I2 / I4)**:
"Unevaluated model activation & Kaggle schema gap … Kaggle CSV lacks hour_of_day and
provider_id … better clinic data or feature mapping needed for I2." Related records:
`PROJECT_STATUS.md` I2 (feature mapping), I4 (`gbm`/`logreg` adapters are placeholders),
and TC-38/39 **Blocked** because `eval/evaluate.py` was a placeholder.

## 3. The three versions

| Version | What runs | Where it comes from |
|---|---|---|
| **V0** Traditional | Deterministic fallback rule `scheduler/fallback_rule.py`: **HIGH if prior_noshows >= 1 or lead_days > 14**, else LOW | A1 Q4(a) baseline, used in A3 Q4 |
| **V1** AI (A3) | `MockModel` with its A3 default configuration (`MOCK_SCORE=0.30`, `MOCK_DELAY_MS=0`, version `mock-0.1`) behind the same validation and band policy | tag `a3-final` |
| **V2** AI (A4) | `GBMModel` adapter loading `data/models/gbm.joblib`: `CalibratedClassifierCV(FrozenEstimator(HistGradientBoostingClassifier(random_state=42)), method="sigmoid")`, trained on the train split, calibrated on the validation split | tag `a4-final` |

All three use the **same** FeatureVector (14 fields), the same `validate_features`
input check, the same thresholds (MEDIUM >= 0.20, HIGH >= 0.45 from
`PolicyThresholds`) and the same fallback.

## 4. Pass rule (Q1(c)) — classification module

Binary evaluation mapping (for evaluation only; the application's thresholds and bands do
not change):

* predicted label **NO_SHOW** ⇔ risk band **HIGH**
* predicted label **ATTENDED** ⇔ risk band **LOW** or **MEDIUM**

**One output passes when the predicted label equals the real outcome** recorded in the
Kaggle CSV (`No-show = Yes` → NO_SHOW, `No` → ATTENDED). If the AI path fails and the
fallback rule answers, the fallback's band is what the system would actually show, so it
is the output that is scored (and `fallback_used` is recorded).

MEDIUM counts as "attend" because in the application only HIGH changes anything that
matters for a no-show (reminder priority, overbooking). MEDIUM is a display band with no
action, so treating it as a positive would credit V1/V2 for an action the system never
takes.

## 5. Acceptance criteria for V2 (set before running)

| # | Criterion | Minimum for V2 | Reason for the number |
|---|---|---|---|
| AC-1 | Overall pass rate (run 1) | **≥ 70 %** (21 of 30) **and not lower than V0** | On a 50/50 enriched set, a constant answer scores 50 %. 70 % is a clear margin above that and above typical published accuracy of simple no-show rules; the AI has to at least match the free, explainable rule or it is not worth its complexity. |
| AC-2 | Recall for each class (NO_SHOW and ATTENDED) | **≥ 60 %** each | A model can reach a high pass rate by always predicting one class. 60 % per class forces it to find most no-shows (the reason for the module) without flagging most attenders (which would waste reminder calls / overbook). |
| AC-3 | No-show precision | **≥ 60 %** | HIGH drives reminder priority and overbooking. If fewer than 6 in 10 HIGH flags are real no-shows, overbooking would double-book slots of patients who come. |
| AC-4 | Consistency over 3 runs | **100 %** of the 30 cases have the same pass/fail in runs 1, 2 and 3 | The model and settings are fixed (RQ-15, TC-26). Any change between runs would mean hidden non-determinism. |
| AC-5 | Scoring latency | **p95 < 300 ms** over all V2 scoring calls | The scheduler's client timeout is 300 ms (RQ-06). A slower model would mostly fall back to the rule. |

These are **minimum academic evaluation targets for a 30-case sample**, chosen to make the
comparison decisive. Meeting them would **not** show clinical readiness: 30 cases give a
95 % confidence interval of roughly ±17 percentage points on a 70 % pass rate, the sample
is enriched (50 % no-shows instead of ~20 %), and no fairness, subgroup or prospective
clinical validation is part of this assignment.

Separately from these criteria, the **RQ-08 activation gate**
(`risk_service/activation_gate.py`) decides whether the artifact may become
the active production model. Its thresholds (ROC-AUC ≥ 0.65, PR-AUC ≥ 0.30, Brier ≤ 0.25,
at least 50 evaluation samples) are **not changed** in Assignment 4. Its input is the
evaluation manifest computed by `eval/evaluate.py` on the **whole held-out test split**
(about 22,000 appointments), not on the 30 cases.

Production activation requires **both** the RQ-08 gate and AC-1..AC-5. If either fails,
the system keeps the rule (V0) as the decision maker, which is the A3 hybrid.

## 6. Test set (Q1(b))

`eval/a4_test_cases.csv`, 30 real appointments selected by `eval/select_a4_cases.py`.

* **Source:** Kaggle "Medical Appointment No Shows" (`KaggleV2-May-2016.csv`, 110,527 rows),
  downloaded from kaggle.com on 2026-12-20, SHA-256
  `9132d3e7d0246617df9041d3764f20ad6f08e7b0d9f0997fa254fc5e52eda27d`.
* **Correct answer:** the real recorded outcome (`No-show` column). No label is invented.
* **Pool:** only patients of the held-out **test** split (PatientId-grouped, seed 42). They
  are not used for training or calibration. A3 used no Kaggle rows, so none were used in A3.
* **Categories** (defined from prediction-time features only, first match wins):

| Category | Sub-category | Definition | Share of test rows | Cases (attended / no-show) |
|---|---|---|---|---|
| difficult | D-threshold | lead_days 13–16 (within 2 days of the rule's `> 14` boundary) | 6.4 % | 1 / 2 |
| difficult | D-conflict | prior_noshows ≥ 1 but most recent appointment attended | 2.8 % | 1 / 1 |
| rare | R-long-lead | lead_days ≥ 60 | 2.1 % | 2 / 2 |
| rare | R-multi-noshow | prior_noshows ≥ 2 | 2.0 % | 1 / 2 |
| rare | R-dense-history | prior_appointments ≥ 5 | 3.6 % | 2 / 1 |
| common | C-typical | everything else | ~83 % | 8 / 7 |

Cold-start patients (no prior appointment before the booking date) are **72 %** of the
test rows in this dataset because it covers only six weeks of appointments, so they are
*common* here and appear mainly in C-typical.

* **Sampling:** fixed quotas per (sub-category, outcome), `DataFrame.sample(random_state=42)`
  in a fixed order, at most one case per patient.
* **Enrichment disclosure:** 15 of 30 cases (50 %) are no-shows, against about 20 % in the
  dataset. The set is enriched for testing, so its pass rates and precision are **not**
  estimates of performance at clinic prevalence (precision in particular would be lower at
  20 % prevalence).
* **Privacy:** the file holds only the 14 de-identified features, the label, the category
  and a row reference into the public CSV. No PatientId, AppointmentID, age, gender,
  neighbourhood or other personal data.

## 7. How the comparison is run (Q3)

`python -m eval.a4_compare` (Assignment 4 script):

* V0 once, V1 three times, V2 three times, on the same 30 rows → **210 rows** in
  `eval/a4_results.csv`.
* **Measured code path (identical for all versions):** `FeatureVector` from the case row →
  `risk_service.validator.validate_features` → version step → `validate_score` →
  `scheduler.policy_engine.band_for` with the default `PolicyThresholds`. The version step
  is `fallback_rule.fallback_band` for V0 and the model adapter's `predict()` for V1/V2
  (V1: `MockModel()` defaults; V2: `GBMModel(MODEL_DIR)` as loaded by the registry). If the
  model raises, returns an invalid output, or takes longer than the 300 ms client budget,
  the fallback rule answers and `fallback_used=True` (same semantics as the scheduler).
* HTTP, SQLite and the feature builder are **not** inside the timer, because the Kaggle
  rows have no OpenEMR database behind them. Their cost was measured in A3 (TC-31) and is
  the same for all versions.
* Timer: `time.perf_counter_ns()` (monotonic, high resolution), one call per row, after one
  untimed warm-up call per version.
* Same machine, same process, same settings; only the version differs.

Metrics: pass count/% for every run; pass rate per category; precision and recall for both
classes; consistency over runs; fallback count; median, p95 and max response time;
external API cost per 1,000 requests (none: all local) and an estimate of local compute;
and, on the whole test split (`eval/evaluate.py`), the A1 predictive metrics (ROC-AUC,
PR-AUC, Brier, band recall at 0.20/0.45). V0 is a hard HIGH/LOW flag, so it gets only
sensitivity, specificity, PPV and a single-operating-point AUC; no Brier score or
calibration is reported for it.

## 8. Regression and new tests (Q2(b), Q2(c))

* The A3 suite (TC-01..39 plus the requirement tests) is run unchanged on `a3-final` (V1)
  and on the A4 tree (V2); logs are saved in `docs/a4/regression_v1.txt` and
  `regression_v2.txt`; per-TC status in `regression_summary.csv`.
* New tests TC-40..TC-44 in `tests/testcases/test_group_i_a4_model.py`.

## 9. Rules we hold ourselves to

* No tuning of the model, the thresholds or these criteria after looking at the 30 cases.
* Hyperparameters are library defaults (plus `early_stopping=False`), fixed before training.
* All reported numbers come from files produced by the scripts above.

## Amendment log

* 2026-12-20, after this plan was written and before any evaluation run: the A3 commit
  holding the RQ-08 gate (`d558ab1`) turned out never to have been pushed, so `a3-final`
  is `755483f`, which has no gate. The gate was re-implemented in A4 from the A3 report's
  rules (same thresholds) as a documented repair. Section 5 originally said the gate came
  "from `a3-final`"; that wording was corrected. No criterion, threshold, case or
  measurement rule was changed.
