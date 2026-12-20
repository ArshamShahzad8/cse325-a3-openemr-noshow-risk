# Assignment 4 — Raw output of the code-generation tool (Q2(a))

## Tool and version

* **Tool:** Claude Code (Anthropic), cloud session on claude.ai/code, started 2026-12-20
  14:50 UTC. Session link (team members only):
  https://claude.ai/code/session_01MXcv8WathXrs3avC3LG2he
* **Model:** Claude Opus 5.5, model id `claude-opus-5-5`, as reported by the session.
* **Prompt:** `docs/a4/ai_prompt.md` (verbatim).
* Claude Code edits files and runs commands directly instead of answering with a code
  listing, so its "raw output" is (1) the code it wrote, exactly as committed, in
  `docs/a4/code_changes.diff`, and (2) the console output of the commands it ran, saved
  unedited in the files listed below. The full conversation (messages, tool calls and
  their results) is the session transcript at the link above; it can be exported from
  claude.ai if the marker asks for it.

## Unedited command output saved by the tool

| File | Command |
|---|---|
| `docs/a4/pipeline_run.txt` | `python -m training.prepare_data`, `python -m training.train`, `python -m eval.evaluate`, `python -m eval.select_a4_cases` |
| `docs/a4/regression_v1.txt` | full pytest run on a clean `a3-final` checkout |
| `docs/a4/regression_v2_unmodified_suite.txt` | the A3 suite, unmodified, on the committed A4 code |
| `docs/a4/regression_v2.txt` | full pytest run on the final A4 tree, with coverage |
| `docs/a4/new_tests_run1_before_fix.txt`, `new_tests_run2_after_fix.txt` | TC-40..44 before and after fix A4-D1 |
| `docs/a4/a4_compare_run.txt` | `python -m eval.a4_compare` |
| `docs/a4/verification.txt` | `python eval/a4_verify_results.py` (independent recheck) |

## What the tool produced, and what was accepted, edited or rejected

Decisions taken inside the session, with reasons. The team must still review the diff
before pushing (see "Team review" below).

| Item | Outcome | Reason |
|---|---|---|
| `training/prepare_data.py`: Kaggle → FeatureVector through the existing `compute_features`; history only from appointments whose day is before the booking date; same-day count only from earlier bookings; PatientId-grouped 60/20/20 split, seed 42 | Accepted | Uses the existing contract and prevents leakage; checked by TC-44. |
| Neighbourhood as a provider proxy (option listed in A3 issue I2) | **Rejected** | A neighbourhood has hundreds of bookings a day, so its counts would not match the per-provider scale the live service computes; constant defaults were used and documented instead. |
| Constant defaults hour 0 / provider no-show rate 0 / provider load 1 | Accepted | The CSV has no time or provider; constant training features cannot influence a tree model's score (verified by TC-40). |
| `training/train.py`: HGB fitted on train, sigmoid calibration on validation with `FrozenEstimator` | Accepted, **edited from the A3 plan** | The A3 plan said `cv=5` calibration on the training data; calibrating on the separate validation patients follows the A4 instruction to use train + validation only and keeps the test patients untouched. `early_stopping=False` so the number of boosting rounds does not depend on an internal random split. No hyperparameter tuning. |
| `eval/evaluate.py`: ROC-AUC, PR-AUC, Brier, 5-bin calibration, top-20 % recall/precision, band table; V0 reported only as a hard flag | Accepted | Same measures as A1 Q4(a), without treating the rule as a probability. |
| `risk_service/activation_gate.py` + gate in `registry.py` / `app.py` | Accepted as a **repair** | The A3 gate commit `d558ab1` was never pushed. Re-implemented from the rules in the A3 report; thresholds unchanged. |
| Rebuild the A3 web UI, explainer (RQ-04) and retention scheduler from the A3 report | **Rejected** | Outside the AI module chosen for A4; rebuilding them would invent code that was never in the repository. |
| `eval/select_a4_cases.py` (categories, quotas, seed 42) run before any prediction | Accepted | Required by the assignment; selection time and file hash recorded in `evaluation_plan.md`. |
| Lower the HIGH threshold, or pick an operating point on the test cases, to make V2 pass | **Rejected** | Forbidden by the plan; thresholds belong to RQ-02 policy. Recorded as future work in `decision.md`. |
| Unmodified A3 TC-10 and TC-33 failing on V2 | Tests **edited** (documented in the tests and `regression_report.md`) | TC-10: intended effect of the gate repair. TC-33: the assignment requires committing the evaluation CSVs; only those three files were allowlisted. |
| TC-38 / TC-39 skip markers | **Replaced** with the definitions from the A3 report's test table | `eval/evaluate.py` now exists. |
| Fix A4-D1 in `risk_service/models/gbm.py` | Accepted | Found by TC-43; corrupt artifact crashed the service at start-up. |
| Same fix for the `logreg` adapter | Not done | `logreg` is not part of V2; listed as remaining work. |

## Team review (to be completed by the team before pushing)

| Reviewer | Date | Accepted as is / edited / rejected | Notes |
|---|---|---|---|
| Aarsham | | | |
| Raheel | | | |
