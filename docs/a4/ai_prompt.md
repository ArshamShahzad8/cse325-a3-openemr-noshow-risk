# Assignment 4 — exact prompt given to the code-generation tool

Tool: Claude Code (Anthropic), running as a cloud session on claude.ai/code. Model:
**Claude Opus 5.5** (model id `claude-opus-5-5`), as reported by the session itself. The
prompt below was pasted by Aarsham on 2026-12-20 14:50 UTC, preceded by the line
"solve this please completely and tell me at the end till what u have done". The four
assignment documents (A1, A2, A3 reports and the A4 brief PDF) were attached to the same
message. The text is reproduced unchanged.

---

solve this please completely
and tell me at the end till what u have done

Claude Code — Assignment 4 Implementation
Ready to use
We need to complete CSE325 Software Construction and Development Assignment 4 for our existing OpenEMR No-Show Risk Assistant project.GitHub repository:
https://github.com/ArshamShahzad8/cse325-a3-openemr-noshow-riskContinue the existing project. Do not rebuild it or introduce unrelated features. Preserve existing module names, architecture, API contracts and requirement IDs RQ-01 to RQ-16.STEP 1 — Preserve Assignment 3Inspect the current repository, Git history, working tree, PROJECT_STATUS.md, existing documentation, tests and model adapters.Verify that the local folder contains our complete submitted Assignment 3 implementation, including the model activation gate, web UI and retention scheduler.Create the Git tag `a3-final` on the verified Assignment 3 commit, before making Assignment 4 changes. If the tag already exists, verify rather than overwrite it.Do not modify V1 prediction behavior. Record any setup repairs required to run it.STEP 2 — Create the evaluation plan before running testsCreate `docs/a4/evaluation_plan.md`.Selected AI module: No-Show Risk Scoring Module.Document the three versions:

* V0: Existing deterministic fallback rule — HIGH if prior_noshows >= 1 or lead_days > 14.
* V1: Original Assignment 3 AI implementation with MockModel and its original default configuration.
* V2: Trained, calibrated HistGradientBoostingClassifier using the existing model adapter.

The weakness is documented in Assignment 3 Section 6.3, Failure Case 6 (RQ-08/I2/I4): missing trained model, incomplete dataset feature mapping and blocked TC-38/39.For binary evaluation, HIGH represents predicted no-show, while LOW and MEDIUM represent predicted attendance. This evaluation mapping must not change the application's existing risk thresholds.Set and record these acceptance criteria before evaluation:

* Overall pass rate at least 70%, and no lower than V0.
* Recall at least 60% for each class.
* No-show precision at least 60%.
* 100% pass/fail consistency across three repeated runs.
* Scoring p95 latency below 300 ms.

Explain these criteria. They are minimum academic evaluation targets, not proof of clinical readiness.STEP 3 — Implement the AI improvementInspect and complete the existing files under `training/` and `eval/`, including `training/prepare_data.py`, `training/train.py` and `eval/evaluate.py` where appropriate.Use the public Kaggle Medical Appointment No Shows dataset (`KaggleV2-May-2016.csv`).If the dataset is missing and cannot be downloaded, stop the training task and tell me exactly where to place it. Do not invent appointment outcomes or replace real data with synthetic results.Requirements:

* Use the existing FeatureVector contract.
* Prevent target leakage and use only information available at prediction time.
* Compute historical attendance features using completed appointments strictly before the current booking's prediction time.
* Document missing provider ID and appointment-hour information, using justified, consistent defaults where necessary.
* Apply the PatientId-grouped split with seed 42 planned in Assignment 3; separate training, validation and final test patients.
* Train and calibrate HistGradientBoostingClassifier using the training and validation data only.
* Generate a compatible model artifact and genuine evaluation manifest for the existing RQ-08 activation gate.
* Do not weaken or bypass the activation gate.
* Preserve input/output validation, existing fallback, privacy protection, risk thresholds, human review and non-blocking booking behavior.
* Keep production activation disabled unless all applicable gates pass. If the model is rejected, record the rejection and actual fallback behavior. Report offline candidate-model performance separately when applicable.

Do not tune the model or acceptance thresholds using the final 30 test cases.STEP 4 — Prepare 30 new evaluation casesCreate `eval/a4_test_cases.csv` with real held-out appointment outcomes that were not used in Assignment 3.Include exactly:

* 15 common cases.
* 10 rare cases, such as cold-start patients, unusually long lead times or sparse history.
* 5 difficult cases, such as conflicting indicators or cases near the traditional rule's lead-time threshold.

Define the categories and select cases reproducibly before inspecting any model predictions. Include both actual attendance classes using fixed stratified sampling, and disclose that the sample is deliberately enriched for testing rather than representative of clinic prevalence.Include case ID, category, de-identified features, expected binary label, source and selection justification.Do not include raw patient identifiers, names, phone numbers or other private information in submitted artifacts.STEP 5 — Regression testing (Q2b)Run the original Assignment 3 test suite on V1 and V2, without silently changing or removing existing tests.Report:

* Individual status of TC-01 to TC-39.
* Passed, failed, skipped and blocked totals for both versions.
* Every changed test status, its cause and action taken.
* Separate pytest item counts from the 39 conceptual test-case counts.

Assignment 3 historically reported 113 pytest items passed and 2 skipped, corresponding to 37 conceptual cases passed and 2 blocked. Treat these as historical results, not as newly measured results.Save actual execution logs for both versions.STEP 6 — Add and run five new tests (Q2c)Add tests numbered:

* TC-40: Boundary value for the trained model.
* TC-41: Invalid feature input.
* TC-42: Malformed or out-of-range AI prediction.
* TC-43: AI failure or timeout triggering the deterministic fallback.
* TC-44: Trained-model evaluation reproducibility and leakage protection.

Reuse appropriate existing requirement IDs. Report input, expected output, actual output, status, defects discovered, fixes and retest outcomes.STEP 7 — Run the three-version comparison (Q3)Create a reproducible Assignment 4 evaluation script using the actual existing prediction paths or service adapters.Run the same 30 cases on:

* V0: Once.
* V1: Three times.
* V2: Three times.

Use identical fixtures, settings, feature availability and measurement boundaries, apart from the intended version/model difference.Produce exactly 210 evaluation rows in `eval/a4_results.csv`.Each row must contain:case_id, category, expected_label, version, run_number, predicted_label, score, risk_band, pass_fail, response_time_ms, fallback_used, model_versionMeasure response times using a monotonic high-resolution timer. Clearly identify the measured code path.Calculate all actual results required by Assignment 4:

* Overall pass count and percentage for every run.
* Pass rate for common, rare and difficult cases.
* Precision and recall for both classes.
* Consistency across three runs.
* Fallback usage.
* Median, p95 and maximum response time.
* External API cost per 1,000 requests, distinguishing local computing cost.
* Where supported, the earlier Assignment 1 predictive metrics, without misrepresenting hard rule flags as calibrated probabilities.

Prepare the two case-by-case 2×2 comparison tables:

* V2 versus V0.
* V2 versus V1.

Select six actual cases for cause analysis: two V2-only successes against V0, two V0-only successes against V2, and two failures of both. If a group has fewer than two cases, explain this and select alternatives according to the assignment instructions.STEP 8 — Record evidence and AI usageCreate an evidence folder `docs/a4/` containing:

* evaluation_plan.md
* ai_prompt.md — this exact prompt.
* ai_raw_output.md or an authentic tool-output export.
* code_changes.diff
* regression_v1.txt
* regression_v2.txt
* regression_summary.csv
* new_tests_results.md
* evaluation_summary.md
* cause_analysis.md
* decision.md

Record the actual Claude Code tool/model version used, accepted or rejected changes and reasons. Do not fabricate tool output, screenshots, logs or measurements.In decision.md, compare the measured results against the pre-established acceptance criteria, explain whether the Assignment 3 hybrid decision still holds and update risk R3 (missing dataset features and training gap).Discuss the limitations of the 30-case sample and the need for further fairness and independent clinical validation.Update the README with reproducible setup, training, testing and evaluation commands.STEP 9 — Final verificationRun the applicable tests and lint checks. Inspect the results CSV for completeness and verify every calculated result against the raw rows.Create an Assignment 4 commit and the `a4-final` Git tag after verification. Do not rewrite Assignment 3 history. Show me the exact push commands for the commits and tags, but let me review the changes before pushing.At the end, provide a summary containing:

1. Files created or changed.
2. Actual V1 and V2 regression results.
3. Actual V0, V1 and V2 evaluation results.
4. All new test results.
5. Any remaining problems.
6. Git commit IDs and tag status.
7. Paths to the evidence files needed for the Word report.

Report only real measured results, even if V2 performs worse than V0 or V1.
