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
