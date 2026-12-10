# Test plan — TC-01..TC-39

**Status column** = result of the latest full run `docs/test_runs/run4_task5.txt`
(2026-12-11, Python 3.13.5, pytest 8.3.4): **98 passed, 5 skipped, 0 failed**, coverage
96%, ruff clean. (The earlier task-3 run `run3_final.txt` had 95 passed, 5 skipped.) The
3 extra items are the new RQ-03 / RQ-10 tests listed below the table. TC-21, TC-23 and
TC-24 were extended for the I9 / invalid-output / I10 fixes; their rows describe the
extended checks. "n/n cases" counts the parametrised pytest cases of that TC.

> **Mock model notice.** Every test ran on the **mock model** (a configured constant
> score; `ACTIVE_MODEL=mock`). Group F (TC-26..30) therefore verifies the pipeline
> (features, validation, policy), **not model behaviour**. **TC-26, TC-27 and TC-28 must
> be re-run on the real calibrated GBM by Member 1 (Raheel)** once `training/train.py`
> produces `gbm.joblib`. Their GBM thresholds are not defined yet (see the "AI test
> thresholds" section).

> **Adaptation notice.** The tests were written from short TC descriptions, without the
> original A1/A2 test-plan wording. Each row describes what the code actually checks.

**Type codes:** UT = unit, IT = integration (component + DB/API), ST = system (live
uvicorn service + HTTP client + workflow + DB), AI = AI behaviour, FI = failure
injection, NF = non-functional.

**Expected result:** for deterministic tests, the exact expected output. For AI and timing
tests, the **threshold or range** (marked ⟨range⟩).

**Files:** `A` = `tests/testcases/test_group_a_validation.py`, `B` = `..._b_business_rules.py`,
`C` = `..._c_adapter.py`, `D` = `..._d_integration.py`, `E` = `..._e_failure_injection.py`,
`F` = `..._f_ai_behaviour.py`, `G` = `..._g_nonfunctional.py`, `H` = `..._h_not_run.py`
(all in `tests/testcases/`).

| ID | Type | Purpose | Input / precondition | Expected result | Requirement verified | Test file::function | Status (final run) |
|---|---|---|---|---|---|---|---|
| TC-01 | UT | Valid booking is accepted and stored | `AppointmentRequest(P-1, DR-1, 2026-05-04, "9:05", booked 2026-04-30 08:00:00)`, empty DB | `validate() == []`; eid > 0; stored `pc_startTime == "09:05:00"`, `pc_apptstatus == "-"` | RQ-12 | A::test_tc01_valid_booking_accepted_and_stored | PASSED |
| TC-02 | UT | Missing required field rejected | `pc_pid` or `pc_aid` = `"   "` | `BookingValidationError` containing `"<field> is required"`; 0 rows in events table | RQ-12 | A::test_tc02_missing_required_field_rejected | PASSED (2/2 cases) |
| TC-03 | UT | Malformed date/time and past appointment rejected | `pc_eventDate` 2026-02-30 / 04/05/2026 / 2026-04-01 (before booking); `pc_startTime` 25:00 / 9am; `pc_time` "yesterday" | `validate()` returns non-empty errors; 0 rows stored | RQ-12 | A::test_tc03_invalid_format_rejected | PASSED (6/6) |
| TC-04 | UT | Double booking of a provider slot rejected | DR-1 09:00 already booked; then same slot for P-2; other provider same slot; cancelled ('x') slot on DR-3 | Error `"provider already has an appointment in this slot"`; other provider → `[]`; cancelled slot → `[]` | RQ-12 | A::test_tc04_double_booking_rejected | PASSED |
| TC-05 | IT | `/score` rejects invalid eid before the model | body `{"eid": 0}`, `-1`, `"1"`, `1.5`, `true`, `{}`, `{"eid": null}`; and unknown eid 999999 | HTTP **422** (404 for unknown eid); no `score` in body; model call count **0** | RQ-12 | A::test_tc05_score_api_rejects_invalid_eid, A::test_tc05b_score_api_unknown_eid_is_404 | PASSED (7/7 + 1/1) |
| TC-06 | UT | Score → band and reminder priority; fallback rule | AI scores 0.0, 0.199, 0.20, 0.449, 0.45, 1.0; rule inputs (prior_noshows, lead_days) = (0,0) (0,14) (0,15) (1,0) (3,30) | Bands LOW, LOW, MEDIUM, MEDIUM, HIGH, HIGH; priority PRIORITY only for HIGH. Rule: LOW, LOW, HIGH, HIGH, HIGH with `source="RULE"` | RQ-02 (band logic only, not display), RQ-03 (priority flag only), RQ-11 | B::test_tc06_band_and_reminder_priority_from_score, B::test_tc06b_fallback_rule | PASSED (6/6 + 5/5) |
| TC-07 | IT | Overbooking can never break the rules | Patient with 1 prior no-show; 5 bookings in one AM session with results [None, None, AI 0.70, AI 0.80, AI 0.90]; then direct DB insert bypassing the policy; then medium_threshold set to 0.6 | Sources RULE, RULE, AI, AI, AI, all HIGH; suggestion only on the 4th booking `[F, F, F, T, F]`; exactly **1** suggestion row; direct insert returns `None`; thresholds load raises `ValueError` | RQ-05 | B::test_tc07_rule_breaking_output_blocked | PASSED |
| TC-08 | IT | AI feature flag OFF | `AI_ENABLED=false`; workflow with `ai_enabled=False`; client stub that would return 0.90 | Default flag is `True`; client calls **0**; `source="RULE"`, band `LOW`; booking row stored; log shows one assessment with `source="RULE"` | RQ-07, RQ-11 | B::test_tc08_ai_flag_off_uses_rule_without_calling_ai | PASSED |
| TC-09 | IT | Score result has the contract fields | live service, mock score 0.33 | Raw JSON keys exactly `{score, band_hint, model_version, latency_ms}`; `RiskResult(score=0.33, band_hint="MEDIUM", model_version="mock-0.1", latency_ms ≥ 0)` | RQ-01 | C::test_tc09_result_has_required_fields | PASSED |
| TC-10 | IT | Model swapped by `ACTIVE_MODEL` only | Env only: `ACTIVE_MODEL` = mock / logreg (fixture trained on random data, seed 42) / gbm (no artifact) | `/health` versions: `mock-0.1`, `logreg-test-fixture`, `gbm-untrained`; mock + logreg score in [0,1]; gbm `/score` → **503**; active row in `ai_model_version` = `gbm-untrained` | RQ-08 (**partial**: activation by config only; no evaluation gate exists) | C::test_tc10_provider_swap_via_active_model_only | PASSED |
| TC-11 | UT | Malformed service response handled | Mocked HTTP: not JSON; `[]`; no score; score "abc"; no latency; HTTP 500 | `HttpRiskClient.score()` returns **None** in every case (→ rule) | RQ-14, RQ-11 | C::test_tc11_malformed_response_returns_none | PASSED (6/6) |
| TC-12 | IT | Score within ±0.05 of a threshold goes to review | live service, mock scores 0.15, 0.20, 0.25, 0.40, 0.45, 0.50 | `source="AI"`, `needs_review=True`; exactly 1 `ai_review_log` row linked to the prediction | RQ-09 | C::test_tc12_score_within_005_of_threshold_goes_to_review | PASSED (6/6) |
| TC-13 | IT | Score outside the review zone is accepted | mock scores 0.0, 0.14, 0.30, 0.51, 1.0 | `source="AI"`, `needs_review=False`; 0 review rows | RQ-09 | C::test_tc13_score_outside_review_zone_is_accepted | PASSED (5/5) |
| TC-14 | IT | 300 ms client timeout | live service, model delay 1000 ms then 100 ms; client timeout 300 ms | 1000 ms: `None` after ⟨range⟩ **0.25 s ≤ t < 0.6 s**; 100 ms: result returned | RQ-06, RQ-07 | C::test_tc14_timeout_300ms | PASSED |
| TC-15 | ST | Booking is saved before scoring | model delay 500 ms, client timeout 2000 ms | `book()` returns in ⟨range⟩ **< 300 ms**; event row visible while 0 predictions exist; later `source="AI"` | RQ-07 | D::test_tc15_booking_saved_before_scoring | PASSED |
| TC-16 | ST | Stored prediction metadata | mock score 0.62 | Row: UUID `request_id`, eid, score 0.62, band HIGH, source AI, model_version `mock-0.1`, latency_ms > 0, fallback 0, review 0, reminder_priority PRIORITY, created_at set; active model `mock-0.1`; the same request_id in scheduler and service logs | RQ-01, RQ-03 (priority stored) | D::test_tc16_stored_metadata | PASSED |
| TC-17 | ST | Logs are safe | booking with pid P-777 and free text "Jane Doe 0300-1234567 DOB 1990-04-01" | Every log key ⊆ whitelist + `ts`; the free text, "Jane" and "P-777" do not appear in either log; `log_event(fname=...)` raises `ValueError` | RQ-10 | D::test_tc17_safe_logs | PASSED |
| TC-18 | ST | Review decision is saved | mock score 0.22 (review zone); clinician u-7 records CONFIRM | Review row `decision=CONFIRM`, `reviewer_id=u-7`, `reviewed_at` set | RQ-09 | D::test_tc18_review_decision_saved | PASSED |
| TC-19 | ST | Existing rows are never changed | 3 seeded events + 1 booking; then 1 more booking and a re-score of the first | Old event rows and old prediction rows identical; events +1, predictions +2 (appended) | RQ-16 | D::test_tc19_existing_rows_unchanged | PASSED |
| TC-20 | FI | Service down | client URL `http://127.0.0.1:9` (no listener) | Booking stored; `source=RULE`, `fallback_used=True`; round trip ⟨range⟩ **< 1500 ms**; prediction `score=NULL` | RQ-07, RQ-11 | E::test_tc20_service_down_falls_back_and_booking_saved | PASSED |
| TC-21 | FI | Service slow | model delay 1000 ms, timeout 300 ms, mock score 0.9 | Booking stored; `source=RULE`; round trip ⟨range⟩ **< 600 ms**; the late service result is logged only as `late_discarded` / `ClientTimeoutExceeded` (no score/band/source), and a fast result is still logged as `score` (I9) | RQ-06, RQ-07, RQ-11 | E::test_tc21_slow_service_falls_back_within_timeout | PASSED |
| TC-22 | FI | Partial input bypassing the first check | Event row inserted directly (no BookingService): empty start time / `pc_time="not-a-date"` / date `2026-13-45` | `/score` → **422**; model calls **0** | RQ-12 | E::test_tc22_partial_input_bypassing_first_check_is_rejected | PASSED (3/3) |
| TC-23 | FI | Rule-violating AI output blocked | model returns 1.7; model returns NaN; fake service returns score 1.7 / −0.1 / band "PURPLE" | 1.7: `source=RULE`, `fallback_used`, no stored score, service log `error_type=OutputValidationError`, **`needs_review=1`, `review_reason=ai_output_invalid`**; NaN → **503**; client returns **None** for all three fake responses and each such booking is flagged `ai_output_invalid`; service down → RULE **without** review; exactly 4 `ai_output_invalid` review rows | RQ-14, RQ-11, RQ-09 | E::test_tc23_rule_violating_output_blocked | PASSED |
| TC-24 | FI | Sensitive fields refused | `POST /score {eid, fname:"Jane", phone_cell, DOB}`; then the same data passed as client context | Service **422**, model calls 0, values not in the 422 body nor in logs; **one `sensitive_data_refused` log event with `masked_fields=["DOB","fname","phone_cell"]`; one OPEN `admin_incident` (`field_names="DOB,fname,phone_cell"`), listed only for the admin role (clinician → `PermissionError`)**; bad `eid` alone → 422 but no incident; via client (privacy filter strips them) → result returned | RQ-10, RQ-13 | E::test_tc24_sensitive_field_rejected_and_not_logged | PASSED |
| TC-25 | FI | Wrong API key | service with `RISK_API_KEY` = random 32-hex; requests with no key / wrong key / right key | **401 / 401 / 200**; client with wrong key → `None` → booking `source=RULE`; neither key appears in the logs | RQ-13 | E::test_tc25_wrong_api_key_rejected | PASSED |
| TC-26 | AI | Repeated runs give the same result | same eid (patient with 1 prior no-show); mock 0.37; 10× features, 10× `/score`, 10× assess | **Mock:** 10 identical feature vectors; all results `(0.37, MEDIUM, mock-0.1)`; 10 rows all `(MEDIUM, AI, review False)`. **GBM re-run:** ⟨range⟩ identical scores expected (deterministic model), tolerance not yet defined | RQ-15 | F::test_tc26_ten_repeated_runs_identical | PASSED (mock) — **GBM re-run pending (Member 1)** |
| TC-27 | AI | Small input change | two appointments differing only by booking time (1 day) and provider | **Mock:** only `lead_days` differs, by exactly 1. **GBM re-run:** ⟨range⟩ max allowed score change **not yet defined** | RQ-15 | F::test_tc27_small_input_change_changes_only_related_feature | PASSED (mock) — **GBM re-run pending (Member 1)** |
| TC-28 | AI | Boundary inputs | lead 0, lead 730, lead 731, start 00:00 and 23:59; patient with 28 prior no-shows | lead 0 / 730 / 00:00 / 23:59 → 200 with score ⟨range⟩ **[0, 1]**; lead 731 → **422** (validator max 730); 28 no-shows → `prior_noshows=28.0`, rate 1.0, 200 | RQ-15, RQ-12 | F::test_tc28_boundary_inputs, F::test_tc28b_many_prior_noshows | PASSED (5/5 + 1/1, mock) — **GBM re-run pending (Member 1)** |
| TC-29 | AI | Score exactly on a threshold | mock score 0.20 and 0.45 | 0.20 → MEDIUM + review; 0.45 → HIGH + review; 1 review row each | RQ-09, RQ-02 (band logic) | F::test_tc29_score_exactly_on_threshold | PASSED (2/2, mock) |
| TC-30 | AI | Patient with no history | new patient P-NEW | Features: prior counts 0, rate 0, `days_since_last_appt=-1`, `last_appt_was_noshow=0`; `/score` returns a result; with service down → `RULE`, `LOW` | RQ-15, RQ-11 | F::test_tc30_patient_with_no_history | PASSED (mock) |
| TC-31 | NF | Latency of 100 requests | 100 sequential `/score` calls, local uvicorn, mock, 300 ms timeout | failures 0; ⟨range⟩ **p95 < 300 ms** (measured p95 13.792 ms, `logs/perf/tc31_latency.json`) | RQ-06 | G::test_tc31_latency_p95_of_100_requests | PASSED |
| TC-32 | NF | 20 concurrent requests | 20 parallel `/score`; 20 parallel bookings in one AM session, mock 0.7 | All 20 scored; 20 distinct eids; all 20 `source=AI` (within the 300 ms timeout); 20 prediction rows; exactly **1** overbooking suggestion; 0 `assessment_error` | RQ-06, RQ-05 | G::test_tc32_twenty_concurrent_requests | PASSED |
| TC-33 | NF | Secret scan of repo and git history | `git ls-files` contents + `git log -p --all`; patterns for AWS key, `sk-` key, GitHub token, private key, quoted `api_key/secret/password/token = "..."` | No match in files or history; `.env`, `*.joblib`, `*.csv`, `*.db` never tracked; every `.env.example` line has no value | RQ-13 | G::test_tc33_secret_scan_repo_and_history | PASSED |
| TC-34 | NF | Access control on review/admin functions | review row from score 0.22; users with roles receptionist / unknown / "" / clinician / admin | review decision by receptionist/unknown/"" → `PermissionError`; bad decision → `ValueError`; policy update by receptionist/clinician → `PermissionError`; admin high=0.10 → `ValueError`; admin high=0.50 → applied; review row unchanged | RQ-09, RQ-13 | G::test_tc34_access_control_on_review_and_admin | PASSED |
| TC-35 | ST | UI | — | — | RQ-02 (*assumed*: band display is the UI requirement; original TC text not available) | H::test_tc35_ui | **Not run** - no UI in prototype |
| TC-36 | ST | UI | — | — | RQ-02 (*assumed*, as TC-35) | H::test_tc36_ui | **Not run** - no UI in prototype |
| TC-37 | ST | UI | — | — | RQ-02 (*assumed*, as TC-35) | H::test_tc37_ui | **Not run** - no UI in prototype |
| TC-38 | AI | Model evaluation (Member 1's eval script) | needs `eval/evaluate.py` + trained model | not defined yet | RQ-08 (*assumed*: the activation gate depends on evaluation results) | H::test_tc38_model_evaluation | **Blocked** - `eval/evaluate.py` is a placeholder |
| TC-39 | AI | Model evaluation (Member 1's eval script) | as TC-38 | not defined yet | RQ-08 (*assumed*, as TC-38) | H::test_tc39_model_evaluation | **Blocked** - `eval/evaluate.py` is a placeholder |

## Additional tests (outside TC-01..39)

Added in task 5 to close requirement gaps in Member 2's area. Both are deterministic.

| ID | Type | Purpose | Input / precondition | Expected result (exact) | Requirement verified | Test file::function | Status |
|---|---|---|---|---|---|---|---|
| RQ03-T1 | IT | Reminder call list order | 11 appointments on 2026-05-04..06: AI/RULE HIGH, MEDIUM, LOW, one re-scored LOW→RULE HIGH, one HIGH→MEDIUM, one cancelled HIGH, one HIGH outside range, one unscored, two HIGH in the same slot; list for 2026-05-04..05 | Exactly `e5 HIGH AI, e11 HIGH RULE, e6 HIGH RULE, e2 HIGH RULE, e1 HIGH AI, e10 MEDIUM AI, e3 MEDIUM AI, e4 LOW AI, e9 unscored`; cancelled e7 and out-of-range e8 absent; first 5 are PRIORITY; entries hold ids/date/time/band only | RQ-03 | `tests/integration/test_reminder_list.py`::test_rq03_reminder_list_exact_order | PASSED |
| RQ10-T1 | IT | Retention purge | now = 2026-12-11 12:00:00; predictions created 2020-01-01, 2024-12-11 11:59:59, 2024-12-11 12:00:00, 12:00:01, 2026-12-01; a review on the 11:59:59 and on the 2026 row | cut-off `2024-12-11 12:00:00`; 2 predictions + 1 review deleted; kept = the exactly-at-cut-off, +1 s and recent rows; appointment untouched; log `retention_purge` with cutoff and `deleted_count=2`; re-run deletes 0 | RQ-10 | `tests/integration/test_retention.py`::test_rq10_retention_deletes_only_rows_older_than_24_months | PASSED |
| RQ10-T2 | UT | 24-calendar-month cut-off | 2026-12-11 12:00:00; 2028-02-29 00:00:00 | `2024-12-11 12:00:00`; `2026-02-28 00:00:00` (leap day clamped) | RQ-10 | `tests/integration/test_retention.py`::test_rq10_cutoff_is_24_calendar_months | PASSED |

## AI test thresholds

| TC | Mock run (done) | Real GBM run (Member 1, pending) |
|---|---|---|
| TC-26 | exact: identical score 0.37 across 10 runs | identical scores expected for a fixed artifact; tolerance to be set by Member 1 |
| TC-27 | exact: only `lead_days` changes, by 1 | max allowed Δscore for a 1-day change: **not defined**; Member 1 to propose |
| TC-28 | score ∈ [0, 1] for valid boundaries; lead 731 → 422 | score ∈ [0, 1]; no 5xx at any boundary |
| TC-31 | p95 < 300 ms (13.792 ms measured, mock) | must be re-measured with the GBM, since the model's predict time is not included in the mock |

## Requirement coverage

| RQ | Requirement (Assignment 1) | Covered by | Coverage |
|---|---|---|---|
| RQ-01 | Score stored | TC-09, TC-16 | Covered |
| RQ-02 | Band display | TC-06, TC-29 (band logic); TC-35..37 (UI, not run) | **Deferred to Assignment 4 (A1 milestone M3)**: not part of the A3 prototype. Band computation is covered; the UI display is not built |
| RQ-03 | Reminder order | TC-06, TC-16 (`reminder_priority`); RQ03-T1 (call list order) | **Covered** (task 5): `scheduler/reminder_list.py` |
| RQ-04 | Top-3 factors | — | **Not done. Owner: Member 1 (Raheel).** Not implemented, no test |
| RQ-05 | Overbooking cap | TC-07, TC-32 | Covered |
| RQ-06 | 300 ms p95 | TC-14, TC-21, TC-31, TC-32 | Covered for the mock; must be re-measured with the GBM |
| RQ-07 | Booking works when AI is down | TC-08, TC-14, TC-15, TC-20, TC-21 | Covered |
| RQ-08 | Model activation gate | TC-10 (config swap); TC-38/39 (blocked) | **Not done. Owner: Member 1 (Raheel).** Models can be swapped by config, but no gate stops an unevaluated model |
| RQ-09 | Human approval | TC-12, TC-13, TC-18, TC-29, TC-34 | Covered (service level; no UI) |
| RQ-10 | Privacy / retention | TC-17, TC-24 (+ `tests/unit/test_privacy_filter.py`); RQ10-T1, RQ10-T2 | **Covered** (task 5): privacy + 24-month retention job (`scheduler/retention.py`, `scripts/retention_job.py`). Not yet scheduled to run automatically |
| RQ-11 | Fallback rule | TC-06, TC-08, TC-11, TC-20, TC-21, TC-23, TC-30 | Covered |

## New requirement IDs (added in A3, not in Assignment 1)

| RQ | Requirement | Why it was added | Tests |
|---|---|---|---|
| RQ-12 | Invalid input is rejected before the model, both at booking and at `/score` | TC-01..05, TC-22 and TC-28 (lead 731) check validation, which no Assignment 1 RQ names | TC-01..05, TC-22, TC-28 |
| RQ-13 | Security: API key on `/score`, role-based access to review/admin, no secrets in the repo or its history | TC-25, TC-33, TC-34 test controls not listed in RQ-01..11 | TC-25, TC-33, TC-34 |
| RQ-14 | AI output contract: malformed or out-of-range output (score ∉ [0,1], NaN, unknown band) is never used | Separate from the fallback itself (RQ-11): this is the check that triggers it | TC-11, TC-23 |
| RQ-15 | AI behaviour is consistent: deterministic, stable under small changes, safe at boundaries and for new patients | Group F needs a target requirement | TC-26..30 |
| RQ-16 | Data integrity: scoring never modifies existing appointments or past predictions (append-only) | TC-19 | TC-19 |

These IDs must be added to the requirement list in the report. RQ-12..16 were defined
here and have not been checked against Assignment 1 by the team.
