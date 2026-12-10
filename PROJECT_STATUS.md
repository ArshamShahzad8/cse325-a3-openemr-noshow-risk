# PROJECT_STATUS — OpenEMR No-Show Risk Assistant

_Last updated: 2026-12-11 (scaffold task). Update this file at the end of every task and commit it._

## 1. Project summary

This is a Python simulation of OpenEMR's appointment scheduling plus an AI service that
scores each new appointment's no-show risk. The scheduler saves a booking first. It then
calls the FastAPI risk service in the background with a 300 ms timeout and maps the score
to LOW, MEDIUM or HIGH. Scores near a threshold are flagged for review, and an
overbooking slot is suggested when a session has 2 or more HIGH appointments. If the AI
fails, a deterministic rule is used, so a booking never waits for or fails because of
the AI.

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
| 2026-12-11 | Aarsham (with Claude Code) | README, AI log, this status file | `README.md`, `docs/ai-log.md`, `PROJECT_STATUS.md` | see `git log` (the commit that adds this file) |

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
6. **Both:** decide the open questions in §8. Do rule-fallback HIGH scores count toward
   overbooking? Is the session definition right?
7. **Both:** install Python 3.11 and re-run all tests on it (only 3.13.5 has been tested so
   far, see §5).

## 5. Known issues and defects found

| # | Found | Description | Status |
|---|---|---|---|
| D1 | 2026-12-11, while writing the policy engine | Float arithmetic: `0.20 - 0.15` evaluates to `0.05000000000000002`, so a score of exactly 0.15 failed the "within 0.05 of a threshold" review check when compared with `<=`. | Fixed: a 1e-9 tolerance in `scheduler/policy_engine.py`. Covered by `tests/unit/test_policy_engine.py` (case 0.15). |
| I1 | 2026-12-11 | Python 3.11 is not installed on the development machine (`py -3.11` says no runtime). Everything was tested on Python 3.13.5. The pinned packages declare 3.11 support, but this has not been checked by running them on 3.11. | Open |
| I2 | 2026-12-11 | The Kaggle CSV has no appointment time (AppointmentDay is always 00:00:00) and no provider id. `hour_of_day`, `provider_noshow_rate` and `provider_appts_same_day` cannot be built from it as they are. Options: use Neighbourhood as a provider proxy, or drop or constant-fill these features at training time. | Open (Raheel) |
| I3 | 2026-12-11 | Observed in the demo: with `--no-service` (nothing on port 9), the client waited until the 300 ms timeout (`round_trip_ms=318.444`) instead of failing fast. On Windows a refused localhost connection did not return early here. The behaviour is still correct (fallback used, booking unaffected). | Note only |
| I4 | 2026-12-11 | `gbm` / `logreg` adapters are placeholders. With `ACTIVE_MODEL=gbm` the service returns 503 and every booking falls back to the rule. | Open until training is done |
| I5 | 2026-12-11 | The first AI call in each demo run took 124–134 ms round trip even with the mock delay at 0. Most of this is probably connection setup, which has not been profiled. | Note only |

## 6. Real measured results so far

Only numbers produced by commands actually run. **No model metrics exist yet.** Training
and evaluation are placeholders, and the mock model's score is a configured constant.

| Result | Value | Source |
|---|---|---|
| Test suite | 14 passed (10 unit cases + 3 integration cases + 1 unit test) | `python -m pytest -q` (Python 3.13.5, 2026-12-11) |
| Coverage (risk_service, scheduler, data_access, config) | 86% total (638 statements, 89 missed) | `pytest --cov=...` terminal report |
| Lint | `ruff check .`: all checks passed | ruff 0.8.6 |
| Demo, default (mock 0.30) | AI, MEDIUM, review=False; `book()` returned in 24.0 ms; round trip 133.778 ms | `python -m scripts.demo_run`, output on console + `logs/scheduler.jsonl` |
| Demo, `--mock-score 0.62` | AI, HIGH; `book()` 36.4 ms; round trip 124.35 ms | same |
| Demo, `--mock-delay-ms 800` | RULE fallback, HIGH (patient has 1 prior no-show); `book()` 33.2 ms; round trip 334.165 ms (300 ms timeout honoured) | same |
| Demo, `--no-service` | RULE fallback, HIGH; `book()` 27.7 ms; round trip 318.444 ms | same |

Timings come from single runs on one Windows 10 laptop and are not benchmarks.
`logs/` is gitignored, so re-run the demo to regenerate the log file.

## 7. How to run

```powershell
py -3.11 -m venv .venv            # 3.13 also works (tested)
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m scripts.demo_run
python -m scripts.demo_run --mock-delay-ms 800
python -m pytest
ruff check .
uvicorn risk_service.app:create_app --factory --port 8000
```

## 8. Decisions and changes from Assignments 1–2

The rows below are decisions made while building the scaffold. The team must still
compare each one with the Assignment 1–2 design documents. Fill in the "A1–A2 said"
column; nothing has been assumed about it here.

| Decision | Reason | A1–A2 said |
|---|---|---|
| Scoring runs in a background thread after the booking commits (`scheduler/workflow.py`) | This is how "a booking never waits for or fails because of the AI" is enforced. The integration test checks that `book()` returns in under 300 ms even with a 1000 ms model. | _to fill_ |
| A **session** is one provider, one date and one half-day (AM before 12:00, PM from 12:00) | Overbooking needs a session unit, and the spec did not define one. | _to fill_ |
| HIGH bands from the rule fallback **count** toward the overbooking rule (latest prediction per appointment; cancelled appointments excluded) | Follows the literal rule "≥2 High in a session". This is open for team review because the rule is conservative and may over-suggest. | _to fill_ |
| Cap of 1 suggestion per session is enforced twice: by the policy check and by a `UNIQUE(pc_aid, session_date, session_part)` constraint | Stops duplicates if two assessments run at the same time | _to fill_ |
| The fallback rule yields only HIGH or LOW (never MEDIUM) | The spec defines only the HIGH condition | _to fill_ |
| The 14 features come from appointment history only, with no demographics (see `risk_service/features.py`) | Spec: "appointment history -> FeatureVector, no names". Kaggle demographic columns (age, SMS, etc.) are not used yet. | _to fill_ |
| History is taken strictly before the appointment's date | Prevents label leakage | _to fill_ |
| `latency_ms` in the DB and scheduler log is the **client round-trip** time. The service log records its own internal latency. | The round trip also covers timeouts and fallbacks | _to fill_ |
| Rule fallback never triggers human review | Review is defined only by how close a score is to a threshold, and the rule produces no score | _to fill_ |
| Default `ACTIVE_MODEL=mock` | No trained artifact exists yet | _to fill_ |
| Extra files beyond the spec: `scheduler/workflow.py`, `risk_service/server.py`, `config/json_logger.py`, `pyproject.toml` | Post-save orchestration, a test/demo server helper, and a log whitelist that enforces "never log names" | _to fill_ |
