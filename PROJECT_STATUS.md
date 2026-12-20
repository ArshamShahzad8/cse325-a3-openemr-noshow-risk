# PROJECT_STATUS — OpenEMR No-Show Risk Assistant

_Last updated: 2026-12-20 (Assignment 4: Kaggle training, RQ-08 gate repair, V0/V1/V2 evaluation). Update this file at the end of every task and commit it._

## Assignment 4 summary (2026-12-20)

* `a3-final` = `755483f` (last A3 commit in the shared repository). The A3 report's commit
  `d558ab1` (RQ-04 explainer, RQ-08 gate, web UI, retention scheduler) was never pushed and
  is **not** in this repository; its UI/explainer/scheduler were not rebuilt.
* A4 work (with Claude Code, model Claude Opus 5.5): `training/prepare_data.py`,
  `training/train.py`, `eval/evaluate.py` implemented; RQ-08 activation gate added as a
  documented repair (`risk_service/activation_gate.py`); V2 = `gbm-a4-f1763c3919`
  (gate PASSED: ROC-AUC 0.7173, PR-AUC 0.3306, Brier 0.1443 on 22,151 test rows).
* 30 new cases, 210 result rows: V0, V1 and V2 all 15/30 (50 %); V2 never reaches HIGH,
  so no-show recall is 0 %. V2 fails acceptance criteria AC-1..AC-3, passes AC-4/AC-5.
  Decision: hybrid kept; V2 not activated (`AI_ENABLED=false` in production).
* Tests: V1 98 passed / 5 skipped; V2 125 passed / 3 skipped (TC-10 changed by the gate,
  TC-33 allowlists the 3 A4 evaluation CSVs, TC-38/39 unblocked, TC-40..44 added, 1 defect
  A4-D1 found and fixed). See `docs/a4/regression_report.md`.
* Evidence: `docs/a4/` (start with `evaluation_summary.md` and `decision.md`).

## 1. Project summary

This is a Python simulation of OpenEMR's appointment scheduling plus an AI service that
scores each new appointment's no-show risk. The scheduler saves a booking first. It then
calls the FastAPI risk service in the background with a 300 ms timeout and maps the score
to LOW, MEDIUM or HIGH. Only the eid is sent; a privacy filter strips everything else.
Scores near a threshold are flagged for review. Any HIGH band raises reminder priority,
and an overbooking slot is suggested when a session has 2 or more AI-sourced HIGH
appointments. If the AI fails or is switched off (`AI_ENABLED`), a deterministic rule is
used, so a booking never waits for or fails because of the AI. `/score` can require an
API key. Review decisions and policy changes are role-checked.

## 2. Who owns what

| Member | Area | Files |
|---|---|---|
| Member 1 — Raheel | Data, ML, evaluation | `training/`, `eval/`, `risk_service/models/gbm.py`, `risk_service/models/logreg.py`, Kaggle mapping in `risk_service/features.py` |
| Member 2 — Aarsham | Service, RiskClient, policy engine, tests | `risk_service/app.py`, `validator.py`, `registry.py`, `scheduler/`, `data_access/`, `config/`, `tests/` |

## 3. Done

| Date | Who | What | Files | Commit |
|---|---|---|---|---|
| 2026-12-11 | Aarsham (with Claude Code) | Pinned requirements, .env.example, .gitignore, ruff/pytest config | `requirements.txt`, `.env.example`, `.gitignore`, `pyproject.toml` | `d3a9975` |
| 2026-12-11 | Aarsham (with Claude Code) | SQLite schema (OpenEMR table names), repositories, settings, whitelisted JSON logger | `data_access/*`, `config/*` | `2091f58` |
| 2026-12-11 | Aarsham (with Claude Code) | Risk service: 14-field feature builder, validator, RiskModel protocol, mock/gbm/logreg adapters, registry, FastAPI `/score` + `/health` | `risk_service/*` | `1a28c12` |
| 2026-12-11 | Aarsham (with Claude Code) | Scheduler: booking validate/insert, HttpRiskClient (300 ms, None on failure), fallback rule, policy engine, post-save background workflow | `scheduler/*` | `bd62afa` |
| 2026-12-11 | Aarsham (with Claude Code) | Demo script, uvicorn background-server helper, training/eval placeholders, unit + integration tests | `scripts/demo_run.py`, `risk_service/server.py`, `training/*`, `eval/*`, `tests/*` | `2368758` |
| 2026-12-11 | Aarsham (with Claude Code) | README, AI log, this status file | `README.md`, `docs/ai-log.md`, `PROJECT_STATUS.md` | `bb8c0e9` |
| 2026-12-11 | Aarsham (with Claude Code) | Policy: RULE HIGH raises reminder priority but does not count toward overbooking (AI HIGH only). New `reminder_priority` column. Unit test added. | `scheduler/policy_engine.py`, `scheduler/workflow.py`, `data_access/repositories.py`, `data_access/schema.sql`, `tests/unit/test_policy_engine.py` | `e95ba66` |
| 2026-12-11 | Aarsham (with Claude Code) | Privacy filter: only `eid` is sent to the risk service, and a `privacy_mask` event is logged with field names only. `pc_hometext` column added. Unit + integration tests added. | `scheduler/privacy_filter.py`, `scheduler/risk_client.py`, `config/json_logger.py`, `data_access/*`, `scheduler/booking_service.py`, `scheduler/workflow.py`, `scripts/demo_run.py`, `tests/unit/test_privacy_filter.py`, `tests/integration/test_booking_flow.py` | `ccace14` |
| 2026-12-11 | Aarsham (with Claude Code) | §8 filled with the A1/A2 comparison; I2 assigned to Raheel | `PROJECT_STATUS.md` | `5c37366` |
| 2026-12-11 | Aarsham (with Claude Code) | README: tested on Python 3.13.5, privacy filter documented | `README.md` | `d87030d` |
| 2026-12-11 | Aarsham (with Claude Code) | Test/coverage/lint results recorded, AI log entry 2 | `PROJECT_STATUS.md`, `docs/ai-log.md`, `README.md` | `e429f56` |
| 2026-12-11 | Aarsham (with Claude Code) | Deleted stale `data/openemr_sim.db`, recreated it with the new schema, closed I6 | `PROJECT_STATUS.md` (DB is gitignored) | `397380c` |
| 2026-12-11 | Aarsham (with Claude Code) | TC-01..TC-39 suite (groups A–G, UI not run, eval blocked); first run 10 failed / 85 passed / 5 skipped | `tests/testcases/*`, `docs/test_runs/run1_initial.txt` | `861f582` |
| 2026-12-11 | Aarsham (with Claude Code) | Fixes D2–D10 (one commit each; see §5) | see §5 | `fb0e979`, `761e69c`, `997654c`, `3c50045`, `5de848a`, `74d353e`, `1f5943b`, `55a52f6`, `aa84189` |
| 2026-12-11 | Aarsham (with Claude Code) | Final run 95 passed / 5 skipped; test summary, status, README, AI log | `docs/test_summary.md`, `docs/test_runs/run3_final.txt`, `PROJECT_STATUS.md`, `README.md`, `docs/ai-log.md` | `b9d7b67` |
| 2026-12-11 | Aarsham (with Claude Code) | Test plan: TC-01..39 mapped to RQ-01..11; new RQ-12..16; coverage gaps listed | `docs/test_plan.md` | `e62ab25` |
| 2026-12-11 | Aarsham (with Claude Code) | Failure injection report TC-20..25 from a fresh demo + pytest re-run (8 passed); found I9, I10 | `docs/failure_injection.md` | `af55528` |
| 2026-12-11 | Aarsham (with Claude Code) | I10 fix: refused sensitive-data request logged (`sensitive_data_refused`, names only) + `admin_incident` for admin review | `risk_service/app.py`, `data_access/schema.sql`, `data_access/repositories.py`, `scheduler/admin_service.py`, `scheduler/access.py`, `config/json_logger.py`, `scheduler/privacy_filter.py`, TC-24 | `417e0ee` |
| 2026-12-11 | Aarsham (with Claude Code) | Invalid AI output: fallback kept + `needs_review`, `review_reason=ai_output_invalid` | `risk_service/app.py`, `scheduler/risk_client.py`, `scheduler/policy_engine.py`, `scheduler/workflow.py`, TC-23 | `c6bfd49` |
| 2026-12-11 | Aarsham (with Claude Code) | I9 fix: late service result logged as `late_discarded` (client sends `X-Client-Timeout-Ms`) | `risk_service/app.py`, `scheduler/risk_client.py`, TC-21 | `963a3d9` |
| 2026-12-11 | Aarsham (with Claude Code) | RQ-03: reminder call list (band, then date/time) | `scheduler/reminder_list.py`, `tests/integration/test_reminder_list.py` | `c1dcd0b` |
| 2026-12-11 | Aarsham (with Claude Code) | RQ-10: 24-month retention job for predictions | `scheduler/retention.py`, `scripts/retention_job.py`, `config/json_logger.py`, `tests/integration/test_retention.py` | `30949b3` |
| 2026-12-11 | Aarsham (with Claude Code) | Full run 98 passed / 5 skipped, 96% coverage; test plan + failure injection run 2 | `docs/test_runs/run4_task5.txt`, `docs/test_plan.md`, `docs/failure_injection.md` | `e729860`, `e8b69b9` |

## 4. In progress / next steps (ordered)

0. **Raheel (blocks report):** once `gbm.joblib` exists, re-run **TC-26, TC-27, TC-28** on
   the real GBM (`ACTIVE_MODEL=gbm`) and define their GBM thresholds (see the table in
   `docs/test_plan.md`). Group F has only run on the mock model so far.
1. **Raheel:** download `KaggleV2-May-2016.csv` into `data/`. Implement
   `training/prepare_data.py` by mapping the CSV to the events table and reusing
   `risk_service.features.compute_features`.
2. **Raheel:** implement `training/train.py` for logreg and calibrated HGB (sigmoid), with
   a split grouped by PatientId and seed 42. Save `{"model", "version"}` joblib bundles to
   `data/models/`.
3. **Raheel:** implement `eval/evaluate.py`: ROC-AUC, PR-AUC, Brier score, calibration, and
   recall per band at 0.20 and 0.45. Write the results to `eval/results/*.json`.
4. **Aarsham:** add unit tests for `validator.py` and for leakage in `features.py`
   (same-day and future appointments excluded). `booking_service.validate()` is now
   covered by TC-01..04.
5. **Aarsham:** add an integration test that runs with `ACTIVE_MODEL=gbm` once an
   artifact exists.
6. **Both:** compare the §8 rows still marked _to fill_ with the A1–A2 documents.
7. **Aarsham:** add a schema version check or migration, so a future schema change does not repeat I6.
8. **Raheel:** implement `eval/evaluate.py` so TC-38/39 can be unblocked. Their exact
   assertions must come from the A1/A2 test plan.
9. **Both:** compare the TC-01..39 adaptations in `tests/testcases/` with the original
   A1/A2 test-plan wording (not available while writing them).
9b. **Raheel (owner, not done):** RQ-04 (top-3 factors per prediction) and RQ-08 (model
    activation gate: an unevaluated model must not become active). RQ-02 (band display in
    the UI) is **deferred to Assignment 4 (A1 milestone M3)** and is not part of the A3
    prototype. RQ-03 and RQ-10 are done (task 5). **Both:** confirm the new RQ-12..16
    against Assignment 1.
9c. **Aarsham:** schedule `python -m scripts.retention_job` (daily) on the deployment
    host. So far it only runs when started by hand or from the tests.
9d. **Aarsham:** I9 limit: the service compares only its own processing time with the
    client budget, so a result that is late only because of network time is still logged
    as `score`. Acceptable for the prototype; revisit if the service moves to another host.
10. **Aarsham:** decide whether an empty `RISK_API_KEY` should refuse to start instead
    of turning auth off (I7).
11. **Both:** install Python 3.11 and re-run all tests on it (only 3.13.5 has been tested so
   far, see §5).

## 5. Known issues and defects found

| # | Found | Description | Status |
|---|---|---|---|
| A4-GAP | 2026-12-20, A4 step 1 | The A3 report describes commit `d558ab1` (RQ-04 explainer, RQ-08 gate, web UI TC-35..37, retention scheduler; 113 passed / 2 skipped), but it was never pushed. `a3-final` was placed on `755483f`. | RQ-08 gate re-implemented in A4 from the A3 report's rules. UI, explainer and scheduler **not** rebuilt (outside the A4 module). Open if Raheel still has `d558ab1`. |
| A4-D1 | 2026-12-20, TC-43 | A corrupt `gbm.joblib` made `GBMModel()` raise, so the risk service could not start. | Fixed in A4: adapter reports `gbm-unloadable`, gate rejects, `/score` 503 → rule. Retest TC-43 passed. Same weakness remains in the unused `logreg` adapter. |
| D1 | 2026-12-11, while writing the policy engine | Float arithmetic: `0.20 - 0.15` evaluates to `0.05000000000000002`, so a score of exactly 0.15 failed the "within 0.05 of a threshold" review check when compared with `<=`. | Fixed: a 1e-9 tolerance in `scheduler/policy_engine.py`. Covered by `tests/unit/test_policy_engine.py` (case 0.15). |
| I1 | 2026-12-11 | Python 3.11 is not installed on the development machine (`py -3.11` says no runtime). Everything was tested on Python 3.13.5. The pinned packages declare 3.11 support, but this has not been checked by running them on 3.11. | Open |
| I2 | 2026-12-11 (**A4: partially resolved**, constant defaults hour 0 / provider rate 0 / provider load 1, see `training/prepare_data.py`; the information gap remains, risk R3 in `docs/a4/decision.md`) | The Kaggle CSV has no appointment time (AppointmentDay is always 00:00:00) and no provider id. `hour_of_day`, `provider_noshow_rate` and `provider_appts_same_day` cannot be built from it as they are. Options: use Neighbourhood as a provider proxy, or drop or constant-fill these features at training time. | Open. **Assigned to Member 1 (Raheel)**, who owns `risk_service/features.py` and `training/`. Member 2 does not edit `features.py`. |
| I3 | 2026-12-11 | Observed in the demo: with `--no-service` (nothing on port 9), the client waited until the 300 ms timeout (`round_trip_ms=318.444`) instead of failing fast. On Windows a refused localhost connection did not return early here. The behaviour is still correct (fallback used, booking unaffected). | Note only |
| I4 | 2026-12-11 (**A4: resolved for `gbm`**; `logreg` still untrained) | `gbm` / `logreg` adapters are placeholders. With `ACTIVE_MODEL=gbm` the service returns 503 and every booking falls back to the rule. | Open until training is done |
| I6 | 2026-12-11 | There are no schema migrations. `init_db` uses `CREATE TABLE IF NOT EXISTS`, so a DB created before task 2 keeps the old columns. A local `data/openemr_sim.db` exists with the old `openemr_postcalendar_events` (no `pc_hometext`) and 0 rows. Booking into it would fail on the missing column. Fix: delete it (it is gitignored and is recreated). `demo.db` and the test DBs are recreated on every run. | **Closed 2026-12-11.** The stale `data/openemr_sim.db` was deleted and recreated with `python -m scripts.demo_run --db data/openemr_sim.db` (exit 0). `PRAGMA table_info` shows `pc_hometext` in `openemr_postcalendar_events` and `reminder_priority` in `noshow_risk_prediction`. The DB now holds the demo seed (5 events, 1 prediction). The lack of migrations is still a risk for future schema changes (next step 7). |
| D2 | 2026-12-11, TC-08 | **No AI feature flag.** `Settings` had no `ai_enabled`, so there was no way to switch the AI off and run rule-only. Cause: the feature was never implemented. | Fixed in `fb0e979`: `AI_ENABLED` env flag; `BookingWorkflow(ai_enabled=False)` never calls the client and the rule decides. Retest: group B 13 passed; final run passed. |
| D3 | 2026-12-11, TC-18 | **A review decision could not be saved.** `ai_review_log` rows were created, but no code could record a reviewer's decision (`ModuleNotFoundError: scheduler.access`). Cause: review workflow not implemented. | Fixed in `761e69c`: `scheduler/access.py` (roles, deny by default) and `scheduler/review_service.py` (CONFIRM/OVERRIDE_*, saves reviewer_id + reviewed_at; clinician/admin only). Retest: group D 5 passed. |
| D4 | 2026-12-11, TC-34 | **No access control on admin functions.** Anyone with DB access could change the policy thresholds, and there was no role check. Cause: not implemented. | Fixed in `997654c`: `scheduler/admin_service.py`, admin role only; invalid combinations (e.g. high ≤ medium) are rolled back. Retest: TC-34 passed. |
| D5 | 2026-12-11, TC-22 | **Malformed stored data was reported as a model failure.** A row written without BookingService validation (empty start time, `pc_time="not-a-date"`, date `2026-13-45`) made `FeatureBuilder` raise `ValueError`. The service answered **503 "model unavailable"** instead of **422 invalid input** (`assert 503 == 422`). Cause: `app.py` caught it in the generic model-failure branch. | Fixed in `3c50045` (`risk_service/app.py` only; `features.py` untouched): a `ValueError` from feature building becomes `InputValidationError` → 422; the model is never called. Retest: TC-22 3 passed. |
| D6 | 2026-12-11, TC-23 | **The client accepted out-of-contract output.** A response with `band_hint: "PURPLE"` (valid score 0.5) was returned as a valid `RiskResult`. Cause: the client checked the score range but not the band. | Fixed in `5de848a`: `HttpRiskClient` accepts only LOW/MEDIUM/HIGH, else returns None → rule. Retest: TC-23 passed. |
| D7 | 2026-12-11, TC-24 | **The service accepted sensitive fields.** `POST /score {eid, fname, phone_cell, DOB}` returned **200**: pydantic ignored the extras. While fixing it, I found that FastAPI's default 422 body echoes the rejected values (`"input":"Jane"`). TC-24 was tightened, failed first, then the fix was applied. | Fixed in `74d353e`: `ScoreRequest` uses `extra="forbid"` (422), and a validation handler returns field names and error types only. Retest: TC-24 passed. |
| D8 | 2026-12-11, TC-25 | **No authentication on `/score`.** Any caller could score any eid (`Settings` had no `risk_api_key`). Cause: not implemented. | Fixed in `1f5943b`: `RISK_API_KEY` → `X-API-Key` checked in middleware before the body is read, constant-time compare, 401 logged as `auth_failed` without the key. The client sends the key, and the demo uses a random per-run key. Retest: group E 8 passed. |
| D9 | 2026-12-11, TC-30 | **Test defect, not a product defect.** TC-30 seeded patient P-NEW at DR-1 09:00, then booked P-NEW2 into the same slot. The double-booking check correctly refused it (`BookingValidationError`). | Fixed in `55a52f6`: the second booking moved to 10:00; assertions unchanged. Retest: group F 11 passed. |
| D10 | 2026-12-11, TC-32 (passed in run 1, failed in run 2 with 18/20 AI-sourced, then failed 1 of 6 repeats) | **Concurrent bookings pushed AI calls toward the 300 ms timeout.** With SQLite's default rollback journal, the risk service's reads block while the scheduler commits. In a diagnostic of 10 runs × 20 concurrent bookings, the slowest round trip was 294.0 ms and service-side time up to 266.6 ms; occasionally a call passed 300 ms and fell back to the rule. | Fixed in `aa84189`: WAL + `synchronous=NORMAL` in `data_access/db.py`. Same diagnostic with WAL: round-trip p95 139.5 → 68.5 ms, max 294.0 → 164.3 ms. Retest: TC-32 passed 10 of 10 repeats; final run passed. |
| I7 | 2026-12-11 | If `RISK_API_KEY` is empty, API-key auth is **off** (convenient for local dev; tests set a key explicitly). That is not safe for a deployment. | Open (next step 10) |
| I8 | 2026-12-11 | Under 20 concurrent bookings, a single `book()` call still took up to 805.4 ms (p95 343.4 ms) with WAL in the diagnostic. This is SQLite write serialisation, not the AI: TC-15 shows `book()` < 300 ms while the AI is busy. Fine for a prototype; a real OpenEMR uses MySQL. | Note only |
| I9 | 2026-12-11, failure-injection re-run (TC-21) | After a client timeout the service still finishes and logs a normal `score` event (802.671 ms in the demo, 1021.585 ms in pytest) for the same `request_id`, although the scheduler stored `RULE`. The service log alone suggests the AI answered. The late score is never used. | **Closed** 2026-12-11: fix `963a3d9`. Late results are logged as `late_discarded` / `ClientTimeoutExceeded` without score/band/source. Retest: TC-21 passed; demo shows `late_discarded` at 804.659 ms. Limit: see §4 step 9d |
| I10 | 2026-12-11, failure-injection re-run (TC-24) | A direct `POST /score` carrying `fname`/`phone_cell`/`DOB` is refused with 422 but **writes no log line**, so there is no audit trail of the attempt. The client-side `privacy_mask` covers only the scheduler path. | **Closed** 2026-12-11: fix `417e0ee`. Logged as `sensitive_data_refused` (field names only) plus an OPEN `admin_incident` for admin review (A1 F6). Retest: TC-24 passed |
| I5 | 2026-12-11 | The first AI call in each demo run took 124–134 ms round trip even with the mock delay at 0. Most of this is probably connection setup, which has not been profiled. | Note only |

## 6. Real measured results so far

Only numbers produced by commands actually run. **No model metrics exist yet.** Training
and evaluation are placeholders, and the mock model's score is a configured constant.

| Result | Value | Source |
|---|---|---|
| **A4 test-split evaluation** (22,151 appts, 12,460 patients) | V2 ROC-AUC 0.7173, PR-AUC 0.3306, Brier 0.1443, top-20 % recall 0.344; V0 rule single-point AUC 0.601, top-20 % recall 0.310 | `eval/results/a4_test_split_metrics.json` |
| **A4 comparison, 30 cases** | V0 15/30; V1 15/30 ×3; V2 15/30 ×3; V2 p95 1.7661 ms; 100 % consistency | `eval/a4_results.csv`, `docs/a4/evaluation_summary.md` |
| **A4 regression** | V1 (`a3-final`) 98 passed / 5 skipped; V2 125 passed / 3 skipped, coverage 97 % | `docs/a4/regression_v1.txt`, `docs/a4/regression_v2.txt` |
| Failure-injection re-run (task 4) | demo `--no-service`: RULE HIGH, round trip 316.854 ms; `--mock-delay-ms 800`: RULE HIGH, 313.158 ms; `--mock-score 1.7`: RULE HIGH, `OutputValidationError`, 249.091 ms; default: AI MEDIUM, 57.084 ms. Group E pytest: 8 passed in 6.46s. `ai_review_log` rows in all scenarios: 0 | `docs/failure_injection.md` |
| **Full run after task 5** (`docs/test_runs/run4_task5.txt`) | **98 passed, 5 skipped, 0 failed in 41.78s; coverage 96% (811 statements, 31 missed); ruff: all checks passed** | `docs/test_runs/run4_task5.txt` |
| Failure-injection run 2 (task 5) | demo `--mock-delay-ms 800`: RULE HIGH, round trip 329.367 ms, service `late_discarded` at 804.659 ms; demo `--mock-score 1.7`: RULE HIGH, `needs_review=1`, `ai_output_invalid`, round trip 41.281 ms; group E pytest: 8 passed in 7.54s; TC-24: 1 OPEN admin incident | `docs/failure_injection.md` |
| **TC-01..39 final run (task 3)** | 95 passed, 5 skipped, 0 failed in 40.49s. By TC id: 34 passed, 0 failed, 2 blocked (TC-38/39), 3 not run (TC-35..37) | `docs/test_runs/run3_final.txt`, `docs/test_summary.md` |
| TC-01..39 first run (task 3) | 10 failed, 85 passed, 5 skipped in 49.58s (8 TC ids failed) | `docs/test_runs/run1_initial.txt` |
| Coverage (task 3, `--cov=scheduler --cov=risk_service --cov=data_access`) | 97% total (702 statements, 23 missed) | `docs/test_runs/run3_final.txt` |
| Lint (task 3) | `ruff check .`: All checks passed! | same file |
| TC-31 latency, 100 sequential `/score` (mock, local) | failures 0; p50 8.663 ms; p95 13.792 ms; max 64.566 ms | `logs/perf/tc31_latency.json` (gitignored; regenerated by the test) |
| TC-32, 20 concurrent | 20/20 `/score` answered in 147.486 ms wall; 20/20 bookings AI-sourced, 227.669 ms wall, 1 overbooking suggestion | `logs/perf/tc32_concurrency.json` |
| D10 diagnostic (10 runs × 20 concurrent bookings) | rollback journal: round trip p95 139.5 / max 294.0 ms, service p95 112.5 / max 266.6 ms, book() max 1462.1 ms. WAL: 68.5 / 164.3, 45.3 / 146.0, 674.0 ms. After the fix in code: 47.6 / 160.1, 32.9 / 108.6, 805.4 ms | console output of a scratch diagnostic script (not committed) |
| Test suite (task 2) | 16 passed in 8.35s (13 unit: 10 boundary cases + 3 tests; 3 integration cases) | `python -m pytest -v --cov=... --cov-report=term-missing` (Python 3.13.5, pytest 8.3.4, 2026-12-11) |
| Coverage (task 2) | 87% total (684 statements, 92 missed). `policy_engine.py` 100%, `privacy_filter.py` 100%, `risk_client.py` 93% | same run |
| Lint (task 2) | `ruff check .`: All checks passed! `ruff format --check .`: 37 files already formatted | ruff 0.8.6 |
| New test checked against the bug (task 2) | With the `p.source = 'AI'` filter removed for a moment, `test_rule_high_counts_for_reminders_but_not_overbooking` failed at `count_ai_high_in_session(...) == 1`. With the filter restored it passes. | manual check, not committed |
| Demo, default, after task 2 | AI, MEDIUM, `reminder_priority=STANDARD`; `book()` 36.8 ms; round trip 124.372 ms; `privacy_mask` logged `masked_fields` = 8 event-row field names incl. `pc_hometext` | `python -m scripts.demo_run` + `logs/scheduler.jsonl` |
| Default DB rebuilt (I6) | `demo_run --db data/openemr_sim.db`: AI, MEDIUM; `book()` 42.5 ms; round trip 76.198 ms; new columns present | console output + `PRAGMA table_info` |
| Test suite (scaffold) | 14 passed | `python -m pytest -q` (Python 3.13.5, 2026-12-11) |
| Coverage (scaffold) | 86% total (638 statements, 89 missed) | `pytest --cov=...` terminal report |
| Demo, default (mock 0.30) | AI, MEDIUM, review=False; `book()` returned in 24.0 ms; round trip 133.778 ms | `python -m scripts.demo_run`, output on console + `logs/scheduler.jsonl` |
| Demo, `--mock-score 0.62` | AI, HIGH; `book()` 36.4 ms; round trip 124.35 ms | same |
| Demo, `--mock-delay-ms 800` | RULE fallback, HIGH (patient has 1 prior no-show); `book()` 33.2 ms; round trip 334.165 ms (300 ms timeout honoured) | same |
| Demo, `--no-service` | RULE fallback, HIGH; `book()` 27.7 ms; round trip 318.444 ms | same |

Timings come from single runs on one Windows 10 laptop and are not benchmarks.
`logs/` is gitignored, so re-run the demo to regenerate the log file.

## 7. How to run

```powershell
py -3.13 -m venv .venv            # tested on 3.13.5; 3.11 untested (I1)
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m scripts.demo_run
python -m scripts.demo_run --mock-delay-ms 800
python -m pytest -v --cov=scheduler --cov=risk_service --cov=data_access --cov-report=term-missing
ruff check .
$env:AI_ENABLED = "false"; python -m scripts.demo_run   # rule only, AI never called
uvicorn risk_service.app:create_app --factory --port 8000
python -m scripts.retention_job   # RQ-10: delete predictions older than 24 months (DB_PATH)
```

## 8. Decisions and changes from Assignments 1–2

"Same as A1/A2", "new in A3" and "change from A1" are the team's own comparison against
the Assignment 1–2 documents (filled in 2026-12-11). Rows still marked _to fill_ have not
been compared yet.

| Decision | Reason | Compared with A1–A2 |
|---|---|---|
| Thresholds: MEDIUM ≥ 0.20, HIGH ≥ 0.45 (`risk_policy_settings`) | Carried over from the design | **Same as A1/A2** |
| Review zone: score within ±0.05 of a threshold, boundaries inclusive (1e-9 float tolerance, see D1) | Carried over; the tolerance is an implementation detail | **Same as A1/A2** |
| Risk client timeout of 300 ms; on failure it returns None and the deterministic rule is used | Carried over | **Same as A1/A2** |
| Overbooking suggestion needs ≥ 2 HIGH in a session, with a cap of 1 per session (policy check + `UNIQUE(pc_aid, session_date, session_part)`) | Carried over; the UNIQUE constraint also stops duplicates when assessments run at the same time | **Same as A1/A2** |
| A **session** is one provider, one date and one half-day (AM before 12:00, PM from 12:00) | The overbooking rule needs a session unit | **New decision in A3** (A1 did not define it) |
| RULE (fallback) HIGH bands are **excluded** from overbooking. They still raise reminder priority (`reminder_priority = PRIORITY`). Only AI-sourced HIGH counts toward the ≥ 2 rule. | The rule is coarse, and overbooking is the riskiest action the system can suggest | **New decision in A3** (replaces the scaffold's first choice, which counted RULE HIGH) |
| Python simulation of OpenEMR scheduling instead of PHP inside OpenEMR | Deadline; the brief allows a faithful simulation; interfaces are unchanged (OpenEMR table and column names, AppointmentService validate/insert, the `/score` contract) | **Change from A1** |
| Developed and tested on **Python 3.13.5** instead of 3.11 | Python 3.11 is not installed on the development machine (see I1) | **Change from A1/A2 target** |
| Privacy filter (allowlist): only `eid` is sent to the risk service. Names, phone, DOB, `pc_hometext` and unknown fields are stripped. The masking event is logged with field names only. | Data minimisation; the service rebuilds features from history by eid | _to fill_ |
| Scoring runs in a background thread after the booking commits (`scheduler/workflow.py`) | This is how "a booking never waits for or fails because of the AI" is enforced. The integration test checks that `book()` returns in under 300 ms even with a 1000 ms model. | _to fill_ |
| The fallback rule yields only HIGH or LOW (never MEDIUM) | The spec defines only the HIGH condition | _to fill_ |
| The 14 features come from appointment history only, with no demographics (see `risk_service/features.py`, owned by Raheel) | Spec: "appointment history -> FeatureVector, no names" | _to fill_ |
| History is taken strictly before the appointment's date | Prevents label leakage | _to fill_ |
| `latency_ms` in the DB and scheduler log is the **client round-trip** time. The service log records its own internal latency. | The round trip also covers timeouts and fallbacks | _to fill_ |
| Rule fallback never triggers human review | Review is defined only by how close a score is to a threshold, and the rule produces no score | _to fill_ |
| Default `ACTIVE_MODEL=mock` | No trained artifact exists yet | _to fill_ |
| Extra files beyond the spec: `scheduler/workflow.py`, `scheduler/privacy_filter.py`, `risk_service/server.py`, `config/json_logger.py`, `pyproject.toml` | Post-save orchestration, the privacy filter, a test/demo server helper, a log whitelist that enforces "never log names", and tool config | _to fill_ |
| `AI_ENABLED` feature flag (default on); off → rule only, AI never called (D2) | Required by TC-08 | _to fill_ |
| Roles: receptionist (none), clinician (review decisions), admin (review + policy settings); deny by default (D3, D4) | Required by TC-18 and TC-34; simulates OpenEMR ACL | _to fill_ |
| Optional shared API key on `/score` (`X-API-Key`) (D8) | Required by TC-25; empty key = auth off for local dev (I7) | _to fill_ |
| SQLite in WAL mode with `synchronous=NORMAL` (D10) | Keeps AI calls inside the 300 ms budget under concurrent bookings; only the last commits can be lost on power failure | _to fill_ |
| `/score` refuses unknown fields (422) and never echoes rejected values (D7) | Data minimisation at the service as well as the client | _to fill_ |
| Invalid AI output (score outside [0,1], NaN, unknown band, service `OutputValidationError`): keep the rule fallback **and** set `needs_review=1`, `review_reason="ai_output_invalid"`, so the case appears in the review queue. Plain unavailability (timeout, service down, wrong key, AI off) is still not reviewed | TC-23 in the A3 test suite expects the case to be flagged for review, and invalid output signals a model fault | **Change from A1 (failure scenario F4 said no human was needed)** |
| A direct `/score` request carrying extra (possibly sensitive) fields is refused (422), logged as `sensitive_data_refused` with field names only, and opens an `admin_incident` that only the admin role can list | A1 failure scenario F6 requires incident review by an administrator | **Same as A1 (F6)**; the `admin_incident` table is new in A3 |
| After a client timeout, the service logs its late result as `late_discarded` (client sends its budget in `X-Client-Timeout-Ms`) | So a result the scheduler never used cannot be read as an AI answer (I9) | New in A3 |
| Reminder call list: band HIGH (AI and RULE) → MEDIUM → LOW → unscored, then date, start time, eid; latest prediction only; cancelled excluded; ids only, no contact data | RQ-03; RULE HIGH counts for reminders (task 2 decision) | _to fill_ |
| Retention: predictions created more than 24 calendar months ago are deleted (exactly 24 months is kept); their `ai_review_log` rows are deleted in the same transaction; appointments are never touched | RQ-10. Review rows reference the prediction (foreign key) and mean nothing without it. **Confirmed by Aarsham 2026-12-11:** review decisions are not kept beyond 24 months; they are purged with their prediction | _to fill_ |
| RQ-02 (band display in the UI) deferred to Assignment 4 (A1 milestone M3) | Not part of the A3 prototype (no UI) | **Change of scope for A3**; same milestone as A1 |
| RQ-04 (top-3 factors) and RQ-08 (activation gate) owned by Member 1 (Raheel) | Both depend on the trained model and evaluation | _to fill_ |
