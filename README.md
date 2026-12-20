# OpenEMR No-Show Risk Assistant (CSE325 Assignments 3 and 4)

A Python simulation of OpenEMR's appointment scheduling workflow plus an AI no-show risk
service. The scheduler saves a booking first. Scoring happens afterwards in a background
thread. If the AI is slow (over 300 ms), down or returns bad output, a deterministic rule
is used instead. A booking never waits for the AI and never fails because of it.

```
scheduler (OpenEMR side, no AI)            risk_service (AI, FastAPI)
  BookingService.insert()  -> commit
  BookingWorkflow (thread) -> HttpRiskClient --POST /score {eid}--> FeatureBuilder -> validator
                              (300 ms timeout)                       -> RiskModel.predict
                           <- score | None  <--------------------- <- validator (0<=score<=1)
  PolicyEngine: band / review / overbooking   (None -> fallback_rule)
  store: noshow_risk_prediction, ai_review_log, overbooking_suggestion; JSON log
```

## Layout

| Folder | Purpose |
|---|---|
| `risk_service/` | FastAPI app, feature builder (14 features), validator, model adapters, registry |
| `scheduler/` | booking service, risk client, fallback rule, policy engine, post-save workflow |
| `data_access/` | SQLite schema (OpenEMR table names), connection helpers, repositories |
| `config/` | env-var settings, policy thresholds from `risk_policy_settings`, whitelisted JSON logger |
| `training/` | Kaggle CSV → leakage-safe feature table; train + calibrate the V2 GBM (A4) |
| `eval/` | test-split evaluation + RQ-08 manifest, A4 case selection, V0/V1/V2 comparison, result checker (A4) |
| `docs/a4/` | Assignment 4 evidence: plan, regression logs, new tests, evaluation, cause analysis, decision |
| `scripts/demo_run.py` | one full booking, end to end |
| `tests/` | unit + integration tests |
| `data/`, `logs/` | gitignored (Kaggle CSV, SQLite DBs, model artifacts, logs) |

## Setup (Windows PowerShell)

**Tested on Python 3.13.5** (Windows 10). The original target was Python 3.11, but 3.11 was
not installed on the development machine, so it has not been tested; see PROJECT_STATUS.md, I1.
The Assignment 4 runs used Python 3.13.18 on Linux with the pinned `requirements.txt`; on
Linux/macOS use `python3 -m venv .venv && . .venv/bin/activate`.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # optional; every value has a default
```

For training and the Assignment 4 evaluation, download `KaggleV2-May-2016.csv` from
https://www.kaggle.com/datasets/joniarroba/noshowappointments and save it as
`data/KaggleV2-May-2016.csv` (gitignored; SHA-256 used in A4:
`9132d3e7d0246617df9041d3764f20ad6f08e7b0d9f0997fa254fc5e52eda27d`).

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ACTIVE_MODEL` | `mock` | `mock`, `gbm` or `logreg` |
| `DB_PATH` | `data/openemr_sim.db` | SQLite file |
| `RISK_SERVICE_URL` | `http://127.0.0.1:8000` | used by the scheduler client |
| `RISK_TIMEOUT_MS` | `300` | client timeout |
| `RISK_API_KEY` | _(empty)_ | shared key for `/score` (`X-API-Key`); empty = auth off, local dev only |
| `AI_ENABLED` | `true` | `false` = never call the AI, the rule decides |
| `LOG_DIR` | `logs` | JSON-lines logs |
| `MODEL_DIR` | `data/models` | `gbm.joblib`, `logreg.joblib` |
| `EVAL_DIR` | `eval/results` | RQ-08 evaluation manifests (`<model_version>.json`) |
| `ALLOW_MOCK_MODEL` | `true` | `false` makes the RQ-08 gate refuse the mock model (production) |
| `MOCK_SCORE`, `MOCK_DELAY_MS`, `MOCK_FAIL` | `0.30`, `0`, `false` | mock model behaviour |

Policy thresholds live in the `risk_policy_settings` table (seeded with 0.20 / 0.45 /
margin 0.05 / overbook min 2 HIGH / cap 1 per session).

## Run

```powershell
python -m scripts.demo_run                       # mock score 0.30 -> MEDIUM
python -m scripts.demo_run --mock-score 0.62     # HIGH
python -m scripts.demo_run --mock-delay-ms 800   # timeout -> RULE fallback
python -m scripts.demo_run --no-service          # service down -> RULE fallback
```

To run the service on its own:

```powershell
uvicorn risk_service.app:create_app --factory --port 8000
```

`GET http://127.0.0.1:8000/health`, `POST http://127.0.0.1:8000/score` with body `{"eid": 1}`.

> The default `mock` model returns a configured constant. It is not a real prediction.
> `gbm` needs `data/models/gbm.joblib` from `training/train.py` **and** a passing
> evaluation manifest in `EVAL_DIR` (RQ-08 activation gate: ROC-AUC ≥ 0.65, PR-AUC ≥ 0.30,
> Brier ≤ 0.25, ≥ 50 samples). A model without either is recorded as rejected, `/score`
> returns 503 and the scheduler uses the rule. A4 decision: V2 passes the gate but not the
> A4 acceptance criteria, so production keeps `AI_ENABLED=false` (see
> `docs/a4/decision.md`).

## Assignment 4: train, evaluate and compare (reproducible)

Run from the repository root after setup, with the Kaggle CSV in `data/`:

```powershell
python -m training.prepare_data   # data/features.csv: 110,522 rows, PatientId split seed 42
python -m training.train          # data/models/gbm.joblib, version gbm-a4-f1763c3919
python -m eval.evaluate           # eval/results/<version>.json (RQ-08 manifest) + test-split metrics
python -m eval.select_a4_cases    # eval/a4_test_cases.csv (30 cases; no model involved)
python -m eval.a4_compare         # eval/a4_results.csv (210 rows) + eval/results/a4_comparison_metrics.json
python eval/a4_verify_results.py  # recomputes every metric from the 210 rows (exit 0 = all match)
```

The same inputs give the same feature file, model version, scores and case file on any
machine with the pinned packages (checked by TC-44). Response times differ by machine.

## Test and lint

TC-01..TC-39 suite: `tests/testcases/` (A3 results in `docs/test_summary.md`). A4 tests
TC-40..TC-44: `tests/testcases/test_group_i_a4_model.py`; tests that need the trained
artifact skip with a reason until the commands above have been run. A4 results:
`docs/a4/regression_v2.txt`, `docs/a4/new_tests_results.md`.

```powershell
python -m pytest -v --cov=scheduler --cov=risk_service --cov=data_access --cov-report=term-missing
python -m pytest tests/testcases/test_group_i_a4_model.py -v   # A4 new tests only
python -m pytest
python -m pytest --cov=risk_service --cov=scheduler --cov=data_access --cov=config
ruff check .
ruff format --check .
```

## Logging and privacy

`logs/scheduler.jsonl` and `logs/risk_service.jsonl` hold one JSON object per event:
`ts, event, request_id, eid, score, band, source (AI/RULE), model_version, latency_ms,
fallback_used`, plus `error_type` (the exception class name only) and `masked_fields`. `config/json_logger.py`
refuses any other field, so names, phones and keys cannot be logged.

Before any call to the risk service, `scheduler/privacy_filter.py` strips everything
except `eid`. That includes names, phone, DOB, free text (`pc_hometext`) and unknown
fields. Each strip is logged as a `privacy_mask` event that lists field names, never values.

Project status and the handoff notes are in [PROJECT_STATUS.md](PROJECT_STATUS.md).
