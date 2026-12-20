# Assignment 4 — Regression test (Q2(b))

Per-test detail: `regression_summary.csv`. Raw logs: `regression_v1.txt`,
`regression_v2_unmodified_suite.txt`, `regression_v2.txt`. All runs: Python 3.13.18,
pytest 8.3.4, Linux, 2026-12-20, pinned `requirements.txt`.

**Historical (not re-measured):** the A3 report states 115 items, 113 passed and 2 skipped
(37 conceptual cases passed, 2 blocked) for commit `d558ab1`. That commit is not in the
repository, so these figures could not be reproduced. What was measured:

## Runs

| Run | Code | Tests | pytest items | Passed | Failed | Skipped |
|---|---|---|---|---|---|---|
| **V1** | `a3-final` (`755483f`), clean checkout | A3 suite | 103 | **98** | 0 | 5 |
| **V2, A3 suite unmodified** | `a4-final` code | `tests/` exactly as in `a3-final` | 103 | **96** | **2** (TC-10, TC-33) | 5 |
| **V2, final** | `a4-final` | A3 suite with 4 documented updates + 25 new A4 items | 128 | **125** | 0 | 3 |

V1 needed no setup repair: `pip install -r requirements.txt` on Python 3.13.18 and the
suite ran as committed.

V2 final items: 84 belong to TC-01..39 (81 passed, 3 skipped), 19 to the new TC-40..44
(all passed), and 25 are requirement/unit/integration tests outside the TC numbers (19
from A3 + 6 new RQ-08 gate tests; all passed). Coverage of `scheduler`, `risk_service`,
`data_access`: 97 % (912 statements, 28 missed). `ruff check` and `ruff format --check`:
clean.

## The 39 conceptual test cases

| | Passed | Failed | Blocked | Not run (no UI) | Total |
|---|---|---|---|---|---|
| V1 (`a3-final`) | 34 | 0 | 2 (TC-38, TC-39) | 3 (TC-35..37) | 39 |
| V2, A3 suite unmodified | 32 | 2 (TC-10, TC-33) | 2 (TC-38, TC-39) | 3 (TC-35..37) | 39 |
| V2, final | **36** | 0 | 0 | 3 (TC-35..37) | 39 |

TC-35..37 are "not run" in both versions because the web UI (A3 commit `d558ab1`) is not
in the repository.

## Every test whose status changed

| A3 test ID | Req. ID | V1 status | V2 status | Cause of the change | Action taken |
|---|---|---|---|---|---|
| TC-10 | RQ-08 | Passed | Failed with the unmodified test → **Passed** after update | A4 added the RQ-08 activation gate (repair). The A3 assertion expected an un-evaluated logreg fixture to answer 200 and `gbm-untrained` to become the active model; the gate now refuses both (503 `model_not_activated`, `is_active=0`). This is the intended behaviour of RQ-08. | Test updated and documented in its docstring: mock 200; logreg without manifest 503; logreg with a fixture manifest 200 and active; gbm-untrained 503, recorded as rejected. |
| TC-33 | RQ-13 | Passed | Failed with the unmodified test → **Passed** after update | A4 must commit its de-identified evaluation CSVs (`eval/a4_test_cases.csv`, `eval/a4_results.csv`, `docs/a4/regression_summary.csv`); the A3 assertion refuses any tracked `.csv`. No secret, key or personal data was found. | Test updated with an allowlist of exactly those three files; Kaggle/feature CSVs in `data/`, any other CSV, `.joblib` and `.db` are still refused. |
| TC-38 | RQ-08 | Blocked (skip) | **Passed** | `eval/evaluate.py` and the trained model now exist (the A3 weakness this assignment fixes). | Skip replaced by the A3 report's definition: V0 rule and V2 model evaluated on the same seed-42 test split (22,151 rows); manifest matches; gate decision follows the metrics. |
| TC-39 | RQ-08 | Blocked (skip) | **Passed** | Same as TC-38. | Skip replaced by the A3 report's definition: TC-38's evaluation run twice gives identical metrics. |

All other 35 test cases kept the same status (34 passed, TC-35..37 not run), and V1's
behaviour was not modified: `risk_service/models/mock.py`, `validator.py`,
`scheduler/fallback_rule.py` and `scheduler/policy_engine.py` are byte-identical between
`a3-final` and `a4-final`.
