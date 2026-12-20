# Assignment 4 — New tests TC-40 to TC-44 (Q2(c))

File: `tests/testcases/test_group_i_a4_model.py` (19 pytest items for 5 test cases).
Raw output: first run `new_tests_run1_before_fix.txt` (18 passed, 1 failed), retest
`new_tests_run2_after_fix.txt` (19 passed), and the full suite `regression_v2.txt`
(all 19 passed again). Python 3.13.18, pytest 8.3.4, 2026-12-20.

The real model used is `gbm-a4-f1763c3919` (`data/models/gbm.joblib`) with its manifest
`eval/results/gbm-a4-f1763c3919.json`. Fixture artifacts written by the tests are labelled
as such and are not evaluation results.

| Test ID | Type | Req. ID | Input or precondition | Expected result | Actual result | Status |
|---|---|---|---|---|---|---|
| **TC-40** Boundary value (trained model) | AI / boundary | RQ-15, RQ-12 | Real V2 artifact. FeatureVector at the edges: lead 0 + same-day + no history; lead 730 (validator max); 28 of 28 prior no-shows; then lead 731. Also hour 0 vs 23, provider no-show rate 0.1 vs 0.9, provider load 10 vs 40. Through the service (`ACTIVE_MODEL=gbm`, real manifest): stored appointments with lead 0, 730, 731 | Scores finite in [0, 1] for valid edges; lead 731 → `InputValidationError` before the model (call count unchanged); scores identical whatever the three I2-default features are; service: gate PASSED, lead 0/730 → 200 with `gbm-a4-…` version, lead 731 → 422 | As expected: 3 valid edges scored in [0, 1]; lead 731 rejected with 0 extra model calls; identical score for the 3 feature changes; gate `allowed=True`; 200 / 200 / 422 (2 items) | **PASSED** |
| **TC-41** Invalid feature input | Invalid input | RQ-12 | FeatureVector with lead NaN, lead +inf, lead −1, weekday 7, month 0, prior_noshow_rate 1.5, prior_noshows 3 > prior_appointments 2, days_since_last_appt −2; V2 model wrapped in a call counter | `InputValidationError` for each; V2 `predict()` never called | 8 of 8 raised `InputValidationError`; model calls 0 (8 items) | **PASSED** |
| **TC-42** Malformed / out-of-range AI output | Wrong AI output | RQ-14, RQ-11, RQ-09 | GBM adapter loading a fixture artifact whose `predict_proba` returns `[-0.2, 1.2]`, `[0.5, NaN]`, or a single column `[1.0]`; then a full booking through the scheduler with the `1.2` artifact | `/score` 503 `ai_output_invalid` for 1.2 and NaN, 503 `model_unavailable` for the wrong shape; no prediction stored by the service. End to end: `source=RULE`, `fallback_used=True`, `review_reason=ai_output_invalid`, stored score NULL | 503 / `ai_output_invalid`, 503 / `ai_output_invalid`, 503 / `model_unavailable`; 0 prediction rows. End to end: RULE, fallback, `ai_output_invalid`, `[{score: None, source: RULE}]` (4 items) | **PASSED** |
| **TC-43** AI failure / timeout → fallback | AI failure | RQ-06, RQ-07, RQ-11, RQ-08 | (a) real V2 model with a 1,000 ms delay, client timeout 300 ms, booking through the workflow. (b) artifact without evaluation manifest; (c) the same artifact overwritten with non-joblib bytes; (d) service unreachable | (a) booking saved, `source=RULE`, `fallback_used=True`, no review, round trip < 600 ms. (b) gate REJECTED "no evaluation manifest", 503 `model_not_activated`, row `is_active=0`. (c) service still starts, gate rejects, 503. (d) RULE + fallback | **First run: FAILED** at (c): `create_app` raised `KeyError: 110` from `joblib.load` inside `GBMModel.__init__`, so the risk service could not start at all (defect A4-D1). **After the fix:** (a) RULE, fallback, no review, round trip < 600 ms, 1 event row; (b) as expected; (c) gate rejected, 503; (d) RULE + fallback (2 items) | **FAILED → fixed → PASSED** |
| **TC-44** Evaluation reproducibility and leakage | AI / data | RQ-15, RQ-08 | (a) Five hand-made rows for one patient (fixture) through `prepare_data.build_features`: an appointment on the booking day, one after a later booking, same-day bookings at 08:00 and 10:00, and the target's own label flipped. (b) Real `features.csv` and `eval/a4_test_cases.csv`. (c) Retrain with seed 42; gate twice | (a) Outcomes count as history only if the appointment day is strictly before the booking date; same-day count includes only bookings already made; flipping the target's label changes none of its features; hour/provider defaults constant. (b) No patient in two splits; all 30 cases from test patients; no PatientId/AppointmentID/patient_key column. (c) Same version string, bit-identical scores on the 30 cases, identical gate decisions, manifest present | (a) B: 0 prior; C: 1 prior, 1 no-show; same-day counts 1 and 2; features unchanged after label flip; defaults constant. (b) as expected. (c) version `gbm-a4-f1763c3919` reproduced, `np.array_equal` true, decisions equal (3 items) | **PASSED** |

## Defect found by the new tests

| ID | Found by | Description | Fix | Retest |
|---|---|---|---|---|
| A4-D1 | TC-43 (c), first run | A corrupt or foreign `gbm.joblib` made `GBMModel.__init__` raise (`KeyError: 110` from `joblib.load`). `create_app` therefore crashed and the whole risk service (including `/health`) could not start. Bookings would still have fallen back to the rule because the client treats a dead service as unavailable, but the failure was uncontrolled and the gate never got to record the rejection. | `risk_service/models/gbm.py`: loading errors and bundles without a string `version` or a `predict_proba` model are caught; the adapter reports version `gbm-unloadable`, `predict()` raises `ModelNotTrainedError`, and the RQ-08 gate rejects it (no manifest), so `/score` answers 503 and the scheduler uses the rule. | TC-43 PASSED (`new_tests_run2_after_fix.txt`); full suite 125 passed, 3 skipped. The same weakness still exists in the unused `logreg` adapter (not part of V2); noted in `decision.md`. |

No other defect was found. TC-42 confirmed that the A3 output checks (`validate_score`,
D6) already cover the trained adapter; TC-41 confirmed that the A3 input validator runs
before the model.

## Requirement IDs reused

RQ-06 (300 ms), RQ-07 / RQ-11 (non-blocking booking, fallback), RQ-08 (activation gate,
evaluation), RQ-09 (human review of invalid output), RQ-12 (input validation), RQ-14
(output validation), RQ-15 (consistent and robust AI behaviour). No new requirement IDs.
