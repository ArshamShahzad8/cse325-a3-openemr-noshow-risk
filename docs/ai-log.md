# AI usage log

Record of AI assistance used in this project: the prompt, what the AI produced, and what
the team checked or changed. Add an entry for every AI session.

---

## Entry 1 — 2026-12-11 — repository scaffold

- **Tool:** Claude Code (model Claude Opus 5.5), desktop app
- **Run by:** Member 2 (Aarsham)
- **Prompt (summary):** Create the repo `cse325-a3-openemr-noshow-risk` with the given
  structure:
  - risk_service: FastAPI `/score` and `/health`, a 14-field feature builder, a validator,
    and model adapters for gbm, logreg and mock, plus a registry.
  - scheduler: booking service, HTTP risk client (300 ms timeout, returns None on
    failure), fallback rule, and policy engine (0.20 / 0.45, review within 0.05,
    overbooking at 2 or more HIGH, cap 1).
  - SQLite schema using OpenEMR table names, config, and training/eval placeholders.
  - A demo script and one unit and one integration test.
  - Pinned requirements, `.env.example`, `.gitignore`, README and PROJECT_STATUS.md.
  - Small commits. Never invent results.
- **Output:** all files in commits `d3a9975`..`2368758` plus this docs commit. See
  PROJECT_STATUS.md §3.
- **What the AI ran and observed (real output):**
  - `pytest`: 14 passed. Coverage 86% total across risk_service, scheduler, data_access
    and config.
  - `ruff check .`: all checks passed.
  - `scripts/demo_run.py`: 4 modes run (default, `--mock-score 0.62`,
    `--mock-delay-ms 800`, `--no-service`). The results are listed in PROJECT_STATUS.md §6.
  - Python: `0.20 - 0.15 == 0.05000000000000002`. This showed that a plain `<=` review
    check misses the boundary, so a 1e-9 tolerance was added and a test covers it.
- **AI design choices to review as a team:** see PROJECT_STATUS.md §8. Examples: a
  session is one provider, one date and one half-day (AM/PM). Rule-fallback HIGH counts
  toward overbooking. The 14 features use appointment history only.
- **Human verification:** _to be filled in by the team after reviewing the code._

---

## Entry 2 — 2026-12-11 — overbooking source rule, privacy filter, status §8

- **Tool:** Claude Code (model Claude Opus 5.5), desktop app
- **Run by:** Member 2 (Aarsham)
- **Prompt (summary):**
  1. RULE HIGH counts for reminder priority but not for overbooking; only AI HIGH
     counts. Add a unit test.
  2. Add a privacy filter that strips names, phone, DOB and free text (`pc_hometext`)
     before anything is sent to the risk service. Log the masking event with field
     names only. Add a test.
  3. Fill the §8 comparison with A1/A2.
  4. README: state tested on Python 3.13.5.
  5. Do not touch `risk_service/features.py` (Raheel's); assign I2 to him.
  6. Run pytest with coverage and ruff, update the status file, and commit each step.
- **Output:** commits `e95ba66`, `ccace14`, `5c37366`, `d87030d` and the final status
  commit. `risk_service/features.py` is unchanged (`git diff --quiet HEAD --
  risk_service/features.py`).
- **Design choice by the AI:** the privacy filter is an allowlist (only `eid` passes) and
  runs inside `HttpRiskClient`, the only path out to the service. The workflow passes
  the full saved event row so the filter is exercised on every booking.
- **Process incident:** while checking that the new unit test fails without the fix, the
  AI ran `git checkout` on `data_access/repositories.py`. That also discarded its own
  uncommitted step-1 edits to that file. The edits were restored from a backup copy made
  just before, and the tests were re-run (15 passed) before committing. No work was lost.
- **Results:** see PROJECT_STATUS.md §6 (16 passed, 87% coverage, ruff clean).
- **Human verification:** _to be filled in by the team._

---

## Entry 3 — 2026-12-11 — TC-01..TC-39 test suite and defect fixes

- **Tool:** Claude Code (model Claude Opus 5.5), desktop app
- **Run by:** Member 2 (Aarsham)
- **Prompt (summary):**
  - Write pytest tests adapted from TC-01..39, keeping the TC ids, for groups A–G.
  - UI tests TC-35..37: "Not run". Eval tests TC-38/39: "Blocked".
  - Use the mock model. Run coverage and ruff, and show the raw output.
  - Do not weaken failing tests. Log each failure as a defect, fix it, commit per fix,
    and retest.
  - Write `docs/test_summary.md` from the real run only.
- **Note:** the AI did not have the original TC wording. The tests were written from the
  short descriptions in the prompt and must be checked against the A1/A2 test plan.
- **Result:** first run 10 failed / 85 passed / 5 skipped. Fixes D2–D9 followed, then a
  re-run showed TC-32 failing intermittently (D10, SQLite lock contention, diagnosed with
  measurements before fixing). Final run: 95 passed / 5 skipped. Raw output is in
  `docs/test_runs/`.
- **Tests changed after being written (and why):**
  - **TC-24 was made stricter.** It now also checks that the 422 body does not echo the
    rejected values. The new assertion was seen failing before the fix.
  - **TC-30 test data was corrected (D9).** The test had booked into its own occupied slot.
  - No assertion was removed or loosened.
- **AI mistake:** the D7 commit message first claimed "groups A+E all passed" while
  TC-25 was still failing. The message of that local, unpushed commit was amended to the
  true result (25 passed, 1 failed) before continuing.
- **Human verification:** _to be filled in by the team._
