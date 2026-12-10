# PROJECT_STATUS — OpenEMR No-Show Risk Assistant

_Last updated: 2026-12-11 (task 2: overbooking source rule, privacy filter, §8 comparison). Update this file at the end of every task and commit it._

## 1. Project summary

This is a Python simulation of OpenEMR's appointment scheduling plus an AI service that
scores each new appointment's no-show risk. The scheduler saves a booking first. It then
calls the FastAPI risk service in the background with a 300 ms timeout and maps the score
to LOW, MEDIUM or HIGH. Only the eid is sent; a privacy filter strips everything else.
Scores near a threshold are flagged for review. Any HIGH band raises reminder priority,
and an overbooking slot is suggested when a session has 2 or more AI-sourced HIGH
appointments. If the AI fails, a deterministic rule is used, so a booking never waits for
or fails because of the AI.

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
| 2026-12-11 | Aarsham (with Claude Code) | Deleted stale `data/openemr_sim.db`, recreated it with the new schema, closed I6 | `PROJECT_STATUS.md` (DB is gitignored) | see `git log -1 -- PROJECT_STATUS.md` |

## 4. In progress / next steps (ordered)

1. **Raheel:** download `KaggleV2-May-2016.csv` into `data/`. Implement
   `training/prepare_data.py` by mapping the CSV to the events table and reusing
   `risk_service.features.compute_features`.
2. **Raheel:** implement `training/train.py` for logreg and calibrated HGB (sigmoid), with
   a split grouped by PatientId and seed 42. Save `{"model", "version"}` joblib bundles to
   `data/models/`.
3. **Raheel:** implement `eval/evaluate.py`: ROC-AUC, PR-AUC, Brier score, calibration, and
   recall per band at 0.20 and 0.45. Write the results to `eval/results/*.json`.
4. **Aarsham:** add unit tests for `validator.py`, `features.py` (leakage: same-day and
   future appointments excluded) and `booking_service.validate()`.
5. **Aarsham:** add an integration test that runs with `ACTIVE_MODEL=gbm` once an
   artifact exists.
6. **Both:** compare the §8 rows still marked _to fill_ with the A1–A2 documents.
7. **Aarsham:** add a schema version check or migration, so a future schema change does not repeat I6.
8. **Both:** install Python 3.11 and re-run all tests on it (only 3.13.5 has been tested so
   far, see §5).

## 5. Known issues and defects found

| # | Found | Description | Status |
|---|---|---|---|
| D1 | 2026-12-11, while writing the policy engine | Float arithmetic: `0.20 - 0.15` evaluates to `0.05000000000000002`, so a score of exactly 0.15 failed the "within 0.05 of a threshold" review check when compared with `<=`. | Fixed: a 1e-9 tolerance in `scheduler/policy_engine.py`. Covered by `tests/unit/test_policy_engine.py` (case 0.15). |
| I1 | 2026-12-11 | Python 3.11 is not installed on the development machine (`py -3.11` says no runtime). Everything was tested on Python 3.13.5. The pinned packages declare 3.11 support, but this has not been checked by running them on 3.11. | Open |
| I2 | 2026-12-11 | The Kaggle CSV has no appointment time (AppointmentDay is always 00:00:00) and no provider id. `hour_of_day`, `provider_noshow_rate` and `provider_appts_same_day` cannot be built from it as they are. Options: use Neighbourhood as a provider proxy, or drop or constant-fill these features at training time. | Open. **Assigned to Member 1 (Raheel)**, who owns `risk_service/features.py` and `training/`. Member 2 does not edit `features.py`. |
| I3 | 2026-12-11 | Observed in the demo: with `--no-service` (nothing on port 9), the client waited until the 300 ms timeout (`round_trip_ms=318.444`) instead of failing fast. On Windows a refused localhost connection did not return early here. The behaviour is still correct (fallback used, booking unaffected). | Note only |
| I4 | 2026-12-11 | `gbm` / `logreg` adapters are placeholders. With `ACTIVE_MODEL=gbm` the service returns 503 and every booking falls back to the rule. | Open until training is done |
| I6 | 2026-12-11 | There are no schema migrations. `init_db` uses `CREATE TABLE IF NOT EXISTS`, so a DB created before task 2 keeps the old columns. A local `data/openemr_sim.db` exists with the old `openemr_postcalendar_events` (no `pc_hometext`) and 0 rows. Booking into it would fail on the missing column. Fix: delete it (it is gitignored and is recreated). `demo.db` and the test DBs are recreated on every run. | **Closed 2026-12-11.** The stale `data/openemr_sim.db` was deleted and recreated with `python -m scripts.demo_run --db data/openemr_sim.db` (exit 0). `PRAGMA table_info` shows `pc_hometext` in `openemr_postcalendar_events` and `reminder_priority` in `noshow_risk_prediction`. The DB now holds the demo seed (5 events, 1 prediction). The lack of migrations is still a risk for future schema changes (next step 7). |
| I5 | 2026-12-11 | The first AI call in each demo run took 124–134 ms round trip even with the mock delay at 0. Most of this is probably connection setup, which has not been profiled. | Note only |

## 6. Real measured results so far

Only numbers produced by commands actually run. **No model metrics exist yet.** Training
and evaluation are placeholders, and the mock model's score is a configured constant.

| Result | Value | Source |
|---|---|---|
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
python -m pytest --cov=risk_service --cov=scheduler --cov=data_access --cov=config --cov-report=term-missing
ruff check .
uvicorn risk_service.app:create_app --factory --port 8000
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
