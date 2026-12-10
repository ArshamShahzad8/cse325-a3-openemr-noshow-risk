# Test execution summary — TC-01..TC-39

Every number below was copied from a real pytest run. The raw output is in
`docs/test_runs/`:

| Run | File | When | Result line |
|---|---|---|---|
| 1 (initial) | `run1_initial.txt` | 2026-12-11, before any fix | `10 failed, 85 passed, 5 skipped, 2 warnings in 49.58s` |
| 2 (after D2–D9) | `run2_final.txt` | 2026-12-11 | `1 failed, 94 passed, 5 skipped, 2 warnings in 45.43s` (TC-32, which led to D10) |
| 3 (final) | `run3_final.txt` | 2026-12-11, after D10 | `95 passed, 5 skipped, 2 warnings in 40.49s` |

Command: `pytest -v --cov=scheduler --cov=risk_service --cov=data_access --cov-report=term-missing`,
then `ruff check .`. Environment: Python 3.13.5, pytest 8.3.4, Windows 10, **mock model**.

**Scope note:** the tests are *adapted* from the TC descriptions given in the task, with
the TC ids kept in the test names. The original A1/A2 test-plan wording was not available
while writing them. Each test's docstring and assertions show what was actually checked.

## Execution summary — final run (run 3), counted per TC id

| Group | TC ids | Total | Passed | Failed | Blocked | Not run |
|---|---|---|---|---|---|---|
| A Validation | TC-01..05 | 5 | 5 | 0 | 0 | 0 |
| B Business rules | TC-06..08 | 3 | 3 | 0 | 0 | 0 |
| C Adapter | TC-09..14 | 6 | 6 | 0 | 0 | 0 |
| D Integration | TC-15..19 | 5 | 5 | 0 | 0 | 0 |
| E Failure injection | TC-20..25 | 6 | 6 | 0 | 0 | 0 |
| F AI behaviour | TC-26..30 | 5 | 5 | 0 | 0 | 0 |
| G Non-functional | TC-31..34 | 4 | 4 | 0 | 0 | 0 |
| UI | TC-35..37 | 3 | 0 | 0 | 0 | 3 |
| Model evaluation | TC-38..39 | 2 | 0 | 0 | 2 | 0 |
| **Total** | | **39** | **34** | **0** | **2** | **3** |

- **Not run:** TC-35..37, "Not run - no UI in prototype".
- **Blocked:** TC-38..39 need Member 1's `eval/evaluate.py`, which is still a placeholder.

A TC counts as passed only if all of its pytest cases passed.

## Initial run (run 1), counted per TC id

| Group | Total | Passed | Failed | Blocked | Not run | Failed TCs |
|---|---|---|---|---|---|---|
| A Validation | 5 | 5 | 0 | 0 | 0 | |
| B Business rules | 3 | 2 | 1 | 0 | 0 | TC-08 |
| C Adapter | 6 | 6 | 0 | 0 | 0 | |
| D Integration | 5 | 4 | 1 | 0 | 0 | TC-18 |
| E Failure injection | 6 | 2 | 4 | 0 | 0 | TC-22, TC-23, TC-24, TC-25 |
| F AI behaviour | 5 | 4 | 1 | 0 | 0 | TC-30 (test defect) |
| G Non-functional | 4 | 3 | 1 | 0 | 0 | TC-34 |
| UI + eval | 5 | 0 | 0 | 2 | 3 | |
| **Total** | **39** | **26** | **8** | **2** | **3** | |

TC-32 passed in run 1, failed in run 2 (intermittent), and was fixed as D10.

## Pytest cases (parametrised items) per group

| Group | Items | Run 1 passed / failed | Run 3 passed / failed |
|---|---|---|---|
| A | 18 | 18 / 0 | 18 / 0 |
| B | 13 | 12 / 1 | 13 / 0 |
| C | 20 | 20 / 0 | 20 / 0 |
| D | 5 | 4 / 1 | 5 / 0 |
| E | 8 | 2 / 6 | 8 / 0 |
| F | 11 | 10 / 1 | 11 / 0 |
| G | 4 | 3 / 1 | 4 / 0 |
| UI + eval (skipped) | 5 | 5 skipped | 5 skipped |
| Pre-existing unit/integration tests | 16 | 16 / 0 | 16 / 0 |
| **All** | **100** | **85 / 10, 5 skipped** | **95 / 0, 5 skipped** |

## Defects found by this suite

Full entries are in PROJECT_STATUS.md §5.

| Defect | Found by | Fix commit | Retest |
|---|---|---|---|
| D2 no AI feature flag | TC-08 | `fb0e979` | group B 13 passed |
| D3 review decision could not be saved | TC-18 | `761e69c` | group D 5 passed |
| D4 no access control on admin/policy settings | TC-34 | `997654c` | TC-34 passed |
| D5 malformed stored row reported as 503 model failure | TC-22 | `3c50045` | TC-22 3 passed |
| D6 client accepted band_hint "PURPLE" | TC-23 | `5de848a` | TC-23 passed |
| D7 service accepted sensitive extra fields; 422 echoed values | TC-24 | `74d353e` | TC-24 passed; A+E 25 passed |
| D8 no API key on /score | TC-25 | `1f5943b` | group E 8 passed |
| D9 TC-30 test data collided with itself (test defect) | TC-30 | `55a52f6` | group F 11 passed |
| D10 SQLite lock contention pushed AI calls toward the 300 ms timeout | TC-32 | `aa84189` | TC-32 10/10 repeats passed |

## Measured non-functional values

These come from single runs on one Windows 10 laptop with the mock model. They are not
benchmarks.

| Test | Value (run 3) | Source |
|---|---|---|
| TC-31: 100 sequential requests | failures 0; p50 8.663 ms; **p95 13.792 ms**; max 64.566 ms | `logs/perf/tc31_latency.json` (gitignored) |
| TC-32: 20 concurrent `/score` calls | all 20 answered; wall time 147.486 ms | `logs/perf/tc32_concurrency.json` |
| TC-32: 20 concurrent bookings | 20/20 AI-sourced; wall time 227.669 ms; 1 overbooking suggestion | same |

## Coverage (run 3)

Total **97%** (702 statements, 23 missed) for `scheduler`, `risk_service` and `data_access`.

## What these tests do not show

- **Model quality.** Group F runs the mock model, which returns a fixed score. It checks
  determinism, features and policy handling, not whether a trained model's predictions
  are good or stable.
- **TC-10.** It uses a logistic-regression fixture trained on random data, only to prove
  that the model can be swapped through config. That fixture says nothing about accuracy.
- **Python 3.11.** Every run was on 3.13.5.
