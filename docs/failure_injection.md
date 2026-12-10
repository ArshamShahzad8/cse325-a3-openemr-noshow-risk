# Failure injection — TC-20..TC-25

All evidence below was produced on **2026-12-11** (Python 3.13.5, Windows 10) by two
re-runs made for this document:

1. **`scripts/demo_run.py`** for the scenarios it can reproduce (TC-20, TC-21, TC-23 and
   the scheduler side of TC-24). Each run had its own empty `LOG_DIR`, so every log line
   belongs to exactly one scenario.
2. **`pytest tests/testcases/test_group_e_failure_injection.py -v --basetemp=<dir>`** for
   all of TC-20..25. The temp directories were kept so the real log files and SQLite DBs
   could be read afterwards. Result: `8 passed, 1 warning in 6.46s`.

`demo_run.py` has no option to corrupt a stored row (TC-22) or to send a wrong API key
(TC-25), so those two rely on the pytest run only. No demo flags were added for this
document.

> **Mock model notice.** All runs use the **mock model** (`ACTIVE_MODEL=mock`, a
> configured constant score). The failure handling shown here does not depend on the
> model, but Group F (TC-26..30) does: **TC-26..28 must be re-run on the real GBM by
> Member 1 (Raheel)**. See `docs/test_plan.md`.

The log lines contain no patient data: only the appointment id (`eid`), a random
`request_id`, scores, bands and field *names*. `pc_pid`, names, phones, DOB and free text
never appear. API keys never appear either.

"Human review triggered" was read from the scenario's SQLite DB after the run: rows in
`ai_review_log` and predictions with `needs_review=1`. It was **0 in every scenario**.

> **Two runs in this file.** Run 1 (below) was made **before** the fixes for I9, I10 and
> invalid AI output; it is kept unchanged as the record that found them. **Run 2**
> ("After the fixes") re-ran TC-21, TC-23 and TC-24, the scenarios whose behaviour
> changed. TC-20, TC-22 and TC-25 are unchanged; their group-E tests passed again in run 2.

## Summary — run 1 (before the fixes)

| TC | What we caused (exact method) | What the system did (real output) | Fallback worked | Human review triggered | Log evidence (actual line) |
|---|---|---|---|---|---|
| TC-20 Service down | Risk client pointed at `http://127.0.0.1:9`, where nothing listens. Demo: `python -m scripts.demo_run --no-service`. Test: `test_tc20_service_down_falls_back_and_booking_saved`. | Booking saved first (`book()` returned in 43.2 ms). The client gave up after `round_trip_ms=316.854` (timeout, see I3). The rule decided `band=HIGH` (patient has 1 prior no-show). Stored `score=None, source=RULE, fallback_used=1`. The service log is empty because the request never arrived. Pytest: `band=LOW` (new patient), `latency_ms=313.04`. | **Yes** | **No** (0 review rows; demo `review_logged=False`) | `{"ts":"2026-12-10T21:03:30.579+00:00","event":"assessment","request_id":"abf13828-5d46-4377-875d-953a473a2f75","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":316.854,"fallback_used":true}` |
| TC-21 Service slow | Mock model sleeps longer than the 300 ms client timeout. Demo: `--mock-delay-ms 800`. Test: model `delay_ms=1000`, score 0.9. | Booking saved (`book()` 29.8 ms). The client stopped waiting at `round_trip_ms=313.158`, and the rule decided `HIGH`. **The service finished anyway**: it logged a normal `score` event 802.671 ms later (pytest: 1021.585 ms) with the same `request_id`. That late result was discarded; the stored row is `RULE`. See issue I9. | **Yes** | **No** (0 review rows) | scheduler: `{"ts":"2026-12-10T21:03:32.830+00:00","event":"assessment","request_id":"59484baf-0a83-409b-8de3-62fea5b07717","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":313.158,"fallback_used":true}` — service (late): `{"ts":"2026-12-10T21:03:33.311+00:00","event":"score","request_id":"59484baf-0a83-409b-8de3-62fea5b07717","eid":5,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":802.671,"fallback_used":false}` |
| TC-22 Partial input bypassing the first check | Event row inserted **directly** with `AppointmentRepository.insert` (no BookingService validation): (1) empty `pc_startTime`, (2) `pc_time="not-a-date"`, (3) `pc_eventDate="2026-13-45"`; then `POST /score {"eid": 1}` via TestClient. | `/score` returned **422** in all 3 cases, and the model was never called (asserted `calls == 0`). The service logged `InputValidationError`. No prediction row (`predictions=0`). Before fix D5 this returned 503. | **Not exercised.** The test calls `/score` directly, with no scheduler. Through the scheduler a 422 makes the client return `None`, and the rule decides (non-200 handling is covered by TC-11). | **No** (0 review rows) | `{"ts":"2026-12-10T21:03:50.094+00:00","event":"score_error","request_id":"01ef7f44-5fde-4d5d-8e89-71e7a1170815","eid":1,"model_version":"mock-0.1","error_type":"InputValidationError"}` |
| TC-23 Rule-violating AI output | Demo: `--mock-score 1.7` (model returns 1.7). Test, additionally: model returns NaN, and a fake service (httpx `MockTransport`) answers score 1.7, score −0.1 and `band_hint "PURPLE"`. | The service's output check refused 1.7 (`OutputValidationError`, HTTP 503). The scheduler fell back: `band=HIGH, source=RULE`, `score=None`, so **1.7 was never stored**. NaN → 503. The client returned `None` for all 3 fake responses (PURPLE since fix D6). | **Yes** | **No** (0 review rows). The rule result is never reviewed, by design. Whether an invalid model output should alert a human is an open question. | service: `{"ts":"2026-12-10T21:03:35.486+00:00","event":"score_error","request_id":"de9c4cc0-f987-454e-8490-0d1600ec114e","eid":5,"model_version":"mock-0.1","error_type":"OutputValidationError"}` — scheduler: `{"ts":"2026-12-10T21:03:35.545+00:00","event":"assessment","request_id":"de9c4cc0-f987-454e-8490-0d1600ec114e","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":249.091,"fallback_used":true}` |
| TC-24 Sensitive field | Test: `POST /score {"eid": 1, "fname": "Jane", "phone_cell": "0300-1234567", "DOB": "1990-04-01"}` **directly** to the service; then the same dict passed as `context` to `HttpRiskClient.score()`. Demo (scheduler side): the default run books with `pc_hometext="follow-up visit"`. | Direct: **422**, model not called, and the 422 body names the fields without their values (fix D7). Via client: the privacy filter stripped `DOB, fname, phone_cell`, sent only `{"eid":1}`, and the service scored it (200, AI 0.3). Demo: `pc_hometext` and the 7 other row fields were stripped before the call; result AI MEDIUM. **The direct 422 rejection wrote no log line** (issue I10). | **Not applicable**: no failure to fall back from. The direct attempt was refused; the client path was served after stripping. | **No** (0 review rows) | client strip (pytest): `{"ts":"2026-12-10T21:03:51.378+00:00","event":"privacy_mask","request_id":null,"eid":1,"masked_fields":["DOB","fname","phone_cell"]}` — demo: `{"ts":"2026-12-10T21:03:37.629+00:00","event":"privacy_mask","request_id":"702e9d4a-7db2-4ebd-aeec-b5a0f717fe1f","eid":5,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}` — direct 422: **no log line exists** |
| TC-25 Wrong API key | Service started with `RISK_API_KEY` = random 32-hex. Requests with no key, a wrong random key and the right key (httpx); then `HttpRiskClient(api_key=<wrong>)`, alone and inside a booking. | 401 / 401 / 200. The wrong-key client returned `None`, and the booking fell back to `source=RULE, band=LOW`. Every rejection was logged as `auth_failed` with no key value; neither key appears in any log (asserted). | **Yes** | **No** (0 review rows) | `{"ts":"2026-12-10T21:03:53.743+00:00","event":"auth_failed","request_id":"abe97441-4e9c-4dc2-a418-82759bff1432","error_type":"InvalidApiKey"}` then scheduler `{"ts":"2026-12-10T21:03:53.763+00:00","event":"assessment","request_id":"abe97441-4e9c-4dc2-a418-82759bff1432","eid":2,"score":null,"band":"LOW","source":"RULE","model_version":null,"latency_ms":5.579,"fallback_used":true}` |

## Findings from run 1 (added to PROJECT_STATUS.md §5) — all fixed, see run 2

- **I9** (fixed in `963a3d9`): after a client timeout (TC-21) the service still finishes and logs a normal
  `score` event for the same `request_id`, although the scheduler discarded it and stored
  RULE. Anyone reading only the service log would think the AI answered. Not a safety
  problem, because the late score is never used.
- **I10** (fixed in `417e0ee`): a direct `/score` request carrying sensitive fields is refused (422) but **not
  logged**, so there is no audit trail of the attempt. Only the client-side
  `privacy_mask` line exists, and it covers only the client path.
- **Open question, decided:** invalid model output (TC-23) fell back silently. Team
  decision: keep the fallback **and** queue the case for review with
  `review_reason="ai_output_invalid"` (fixed in `c6bfd49`; differs from A1 F4, see
  PROJECT_STATUS §8).

## After the fixes — run 2 (2026-12-11)

Re-run with the same methods as run 1: `demo_run.py` with an empty `LOG_DIR` per scenario,
and group E under pytest with kept temp dirs (`8 passed, 1 warning in 7.54s`). The
review and incident rows were read from each scenario's DB after the run.

| TC | What changed | What the system did (real output) | Fallback worked | Human review triggered | Log evidence (actual line) |
|---|---|---|---|---|---|
| TC-21 Service slow (I9) | Client now sends `X-Client-Timeout-Ms`; the service logs a result that took longer than that as `late_discarded` | Demo `--mock-delay-ms 800`: booking saved (33.2 ms), client gave up at `round_trip_ms=329.367`, stored `RULE HIGH`. The service finished at 804.659 ms and logged **`late_discarded`** without score/band/source; there is no `score` line for that request any more. Pytest: 1003.378 ms → `late_discarded`; a fast request in the same test → normal `score` (2.263 ms), stored AI | **Yes** | **No** (`ai_review_log` empty). Timeouts are not reviewed. | `{"ts":"2026-12-10T21:15:07.598+00:00","event":"late_discarded","request_id":"6870309c-1405-46ce-8597-fde492b9875a","eid":5,"model_version":"mock-0.1","latency_ms":804.659,"error_type":"ClientTimeoutExceeded"}` |
| TC-23 Invalid AI output | The service tags `OutputValidationError` as `ai_output_invalid`; the scheduler keeps the rule result and sets `needs_review` | Demo `--mock-score 1.7`: stored `RULE HIGH`, `score=None`, **`needs_review=1`, `review_reason="ai_output_invalid"`, `review_logged=True`**. Pytest: 4 review rows `ai_output_invalid` (model 1.7 + the three bad service bodies); the service-down booking in the same test → RULE, no review | **Yes** | **Yes**: demo `ai_review_log` = `[(1, 5, 'ai_output_invalid', None)]` (decision pending) | service: `{"ts":"2026-12-10T21:15:11.250+00:00","event":"score_error","request_id":"c7b8b5c3-3360-47e3-9b42-15911e26dccd","eid":5,"model_version":"mock-0.1","error_type":"OutputValidationError"}`. The `assessment` line has no review field (it is not in the log whitelist); the flag is in the DB row and in demo step [3]/[4]. |
| TC-24 Sensitive field (I10) | A 422 caused by extra fields is logged as `sensitive_data_refused` (names only) and opens an `admin_incident` | Direct `POST /score` with `fname`/`phone_cell`/`DOB` → 422, logged, and incident `(1, 'sensitive_data_refused', '606f6bba-…', 'DOB,fname,phone_cell', 'OPEN')`; visible to admin only. The values appear in no log and no DB row (asserted) | **Not applicable**, as in run 1 | **Yes: admin incident review** (A1 F6), not the clinician `ai_review_log` queue | `{"ts":"2026-12-10T21:15:26.850+00:00","event":"sensitive_data_refused","request_id":"606f6bba-9265-478d-bde7-764f75f140bd","masked_fields":["DOB","fname","phone_cell"]}` |

Remaining limit of the I9 fix: the service compares only **its own** processing time with
the client's budget. A result that finishes just under 300 ms service-side, but reaches
the client after 300 ms because of network/queue time, is still logged as `score`.

### Run 2 raw output — demo

TC-21 — `python -m scripts.demo_run --mock-delay-ms 800`

```
[1] booking saved: eid=5  (book() returned in 33.2 ms)
[2] risk service url=http://127.0.0.1:64674 active_model=mock
[3] decision: {"band": "HIGH", "source": "RULE", "score": null, "model_version": null, "needs_review": false, "review_reason": null, "fallback_used": true, "reminder_priority": "PRIORITY", "counts_for_overbooking": false}
[4] stored prediction_id=1 round_trip_ms=329.367 review_logged=False overbooking_suggestion_id=None
[5] noshow_risk_prediction row: {'pc_eid': 5, 'score': None, 'band': 'HIGH', 'source': 'RULE', 'model_version': None, 'fallback_used': 1, 'needs_review': 0}
--- scheduler.jsonl
{"ts":"2026-12-10T21:15:06.747+00:00","event":"privacy_mask","request_id":"6870309c-1405-46ce-8597-fde492b9875a","eid":5,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:15:07.102+00:00","event":"assessment","request_id":"6870309c-1405-46ce-8597-fde492b9875a","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":329.367,"fallback_used":true}
--- risk_service.jsonl
{"ts":"2026-12-10T21:15:07.598+00:00","event":"late_discarded","request_id":"6870309c-1405-46ce-8597-fde492b9875a","eid":5,"model_version":"mock-0.1","latency_ms":804.659,"error_type":"ClientTimeoutExceeded"}
```

TC-23 — `python -m scripts.demo_run --mock-score 1.7`

```
[1] booking saved: eid=5  (book() returned in 16.9 ms)
[2] risk service url=http://127.0.0.1:64684 active_model=mock
[3] decision: {"band": "HIGH", "source": "RULE", "score": null, "model_version": null, "needs_review": true, "review_reason": "ai_output_invalid", "fallback_used": true, "reminder_priority": "PRIORITY", "counts_for_overbooking": false}
[4] stored prediction_id=1 round_trip_ms=41.281 review_logged=True overbooking_suggestion_id=None
[5] noshow_risk_prediction row: {'pc_eid': 5, 'score': None, 'band': 'HIGH', 'source': 'RULE', 'model_version': None, 'fallback_used': 1, 'needs_review': 1}
--- scheduler.jsonl
{"ts":"2026-12-10T21:15:11.211+00:00","event":"privacy_mask","request_id":"c7b8b5c3-3360-47e3-9b42-15911e26dccd","eid":5,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:15:11.266+00:00","event":"assessment","request_id":"c7b8b5c3-3360-47e3-9b42-15911e26dccd","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":41.281,"fallback_used":true}
--- risk_service.jsonl
{"ts":"2026-12-10T21:15:11.250+00:00","event":"score_error","request_id":"c7b8b5c3-3360-47e3-9b42-15911e26dccd","eid":5,"model_version":"mock-0.1","error_type":"OutputValidationError"}
demo.db ai_review_log: [(1, 5, 'ai_output_invalid', None)]
```

### Run 2 raw output — pytest group E

```
tests/testcases/test_group_e_failure_injection.py::test_tc20_service_down_falls_back_and_booking_saved PASSED [ 12%]
tests/testcases/test_group_e_failure_injection.py::test_tc21_slow_service_falls_back_within_timeout PASSED [ 25%]
tests/testcases/test_group_e_failure_injection.py::test_tc22_partial_input_bypassing_first_check_is_rejected[no-start-time] PASSED [ 37%]
tests/testcases/test_group_e_failure_injection.py::test_tc22_partial_input_bypassing_first_check_is_rejected[bad-pc_time] PASSED [ 50%]
tests/testcases/test_group_e_failure_injection.py::test_tc22_partial_input_bypassing_first_check_is_rejected[bad-event-date] PASSED [ 62%]
tests/testcases/test_group_e_failure_injection.py::test_tc23_rule_violating_output_blocked PASSED [ 75%]
tests/testcases/test_group_e_failure_injection.py::test_tc24_sensitive_field_rejected_and_not_logged PASSED [ 87%]
tests/testcases/test_group_e_failure_injection.py::test_tc25_wrong_api_key_rejected PASSED [100%]
======================== 8 passed, 1 warning in 7.54s =========================
=== test_tc21 / risk_service.jsonl
{"ts":"2026-12-10T21:15:24.508+00:00","event":"late_discarded","request_id":"55462287-76de-4145-baa8-b5f177abf685","eid":1,"model_version":"mock-0.1","latency_ms":1003.378,"error_type":"ClientTimeoutExceeded"}
{"ts":"2026-12-10T21:15:24.868+00:00","event":"score","request_id":"bc5adab1-34f5-4559-bb79-b66c805a72a5","eid":2,"score":0.9,"band":"HIGH","source":"AI","model_version":"mock-0.1","latency_ms":2.263,"fallback_used":false}
ai_review_log: []
admin_incident: []
=== test_tc23 / risk_service.jsonl
{"ts":"2026-12-10T21:15:25.907+00:00","event":"score_error","request_id":"c77f5ec8-f82b-4a67-9a01-9e39562d7969","eid":1,"model_version":"mock-0.1","error_type":"OutputValidationError"}
{"ts":"2026-12-10T21:15:25.980+00:00","event":"score_error","request_id":"348e9fd5-28c3-4e48-8cd8-48d102ce9cbd","eid":2,"model_version":"mock-0.1","error_type":"OutputValidationError"}
ai_review_log: [(1, 1, 'ai_output_invalid'), (2, 3, 'ai_output_invalid'), (3, 4, 'ai_output_invalid'), (4, 5, 'ai_output_invalid')]
admin_incident: []
=== test_tc24 / scheduler.jsonl
{"ts":"2026-12-10T21:15:27.178+00:00","event":"privacy_mask","request_id":null,"eid":1,"masked_fields":["DOB","fname","phone_cell"]}
=== test_tc24 / risk_service.jsonl
{"ts":"2026-12-10T21:15:26.850+00:00","event":"sensitive_data_refused","request_id":"606f6bba-9265-478d-bde7-764f75f140bd","masked_fields":["DOB","fname","phone_cell"]}
{"ts":"2026-12-10T21:15:27.208+00:00","event":"score","request_id":"0b3ca861-15e3-4681-b3f9-99828e5430f1","eid":1,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":4.067,"fallback_used":false}
ai_review_log: []
admin_incident: [(1, 'sensitive_data_refused', '606f6bba-9265-478d-bde7-764f75f140bd', 'DOB,fname,phone_cell', 'OPEN')]
```

(The TC-21 and TC-23 scheduler.jsonl lines from pytest only repeat the privacy_mask /
assessment pattern shown in the demo blocks above, so they are left out here.)

## Raw output — demo runs

Command pattern: `LOG_DIR=<empty scratch dir> python -m scripts.demo_run <flags>`.

### TC-20 — `python -m scripts.demo_run --no-service`

```
[1] booking saved: eid=5  (book() returned in 43.2 ms)
[2] risk service url=http://127.0.0.1:9 active_model=mock
[3] decision: {"band": "HIGH", "source": "RULE", "score": null, "model_version": null, "needs_review": false, "review_reason": null, "fallback_used": true, "reminder_priority": "PRIORITY", "counts_for_overbooking": false}
[4] stored prediction_id=1 round_trip_ms=316.854 review_logged=False overbooking_suggestion_id=None
[5] noshow_risk_prediction row: {'pc_eid': 5, 'score': None, 'band': 'HIGH', 'source': 'RULE', 'model_version': None, 'fallback_used': 1, 'needs_review': 0}
exit=0
--- scheduler.jsonl
{"ts":"2026-12-10T21:03:30.235+00:00","event":"privacy_mask","request_id":"abf13828-5d46-4377-875d-953a473a2f75","eid":5,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:30.579+00:00","event":"assessment","request_id":"abf13828-5d46-4377-875d-953a473a2f75","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":316.854,"fallback_used":true}
--- risk_service.jsonl
(no file)
```

### TC-21 — `python -m scripts.demo_run --mock-delay-ms 800`

```
[1] booking saved: eid=5  (book() returned in 29.8 ms)
[2] risk service url=http://127.0.0.1:63697 active_model=mock
[3] decision: {"band": "HIGH", "source": "RULE", "score": null, "model_version": null, "needs_review": false, "review_reason": null, "fallback_used": true, "reminder_priority": "PRIORITY", "counts_for_overbooking": false}
[4] stored prediction_id=1 round_trip_ms=313.158 review_logged=False overbooking_suggestion_id=None
[5] noshow_risk_prediction row: {'pc_eid': 5, 'score': None, 'band': 'HIGH', 'source': 'RULE', 'model_version': None, 'fallback_used': 1, 'needs_review': 0}
exit=0
--- scheduler.jsonl
{"ts":"2026-12-10T21:03:32.475+00:00","event":"privacy_mask","request_id":"59484baf-0a83-409b-8de3-62fea5b07717","eid":5,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:32.830+00:00","event":"assessment","request_id":"59484baf-0a83-409b-8de3-62fea5b07717","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":313.158,"fallback_used":true}
--- risk_service.jsonl
{"ts":"2026-12-10T21:03:33.311+00:00","event":"score","request_id":"59484baf-0a83-409b-8de3-62fea5b07717","eid":5,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":802.671,"fallback_used":false}
```

### TC-23 — `python -m scripts.demo_run --mock-score 1.7`

```
[1] booking saved: eid=5  (book() returned in 28.7 ms)
[2] risk service url=http://127.0.0.1:63701 active_model=mock
[3] decision: {"band": "HIGH", "source": "RULE", "score": null, "model_version": null, "needs_review": false, "review_reason": null, "fallback_used": true, "reminder_priority": "PRIORITY", "counts_for_overbooking": false}
[4] stored prediction_id=1 round_trip_ms=249.091 review_logged=False overbooking_suggestion_id=None
[5] noshow_risk_prediction row: {'pc_eid': 5, 'score': None, 'band': 'HIGH', 'source': 'RULE', 'model_version': None, 'fallback_used': 1, 'needs_review': 0}
exit=0
--- scheduler.jsonl
{"ts":"2026-12-10T21:03:35.253+00:00","event":"privacy_mask","request_id":"de9c4cc0-f987-454e-8490-0d1600ec114e","eid":5,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:35.545+00:00","event":"assessment","request_id":"de9c4cc0-f987-454e-8490-0d1600ec114e","eid":5,"score":null,"band":"HIGH","source":"RULE","model_version":null,"latency_ms":249.091,"fallback_used":true}
--- risk_service.jsonl
{"ts":"2026-12-10T21:03:35.486+00:00","event":"score_error","request_id":"de9c4cc0-f987-454e-8490-0d1600ec114e","eid":5,"model_version":"mock-0.1","error_type":"OutputValidationError"}
```

### TC-24 (scheduler side) — `python -m scripts.demo_run` (booking carries `pc_hometext`)

```
[1] booking saved: eid=5  (book() returned in 31.7 ms)
[2] risk service url=http://127.0.0.1:63705 active_model=mock
[3] decision: {"band": "MEDIUM", "source": "AI", "score": 0.3, "model_version": "mock-0.1", "needs_review": false, "review_reason": null, "fallback_used": false, "reminder_priority": "STANDARD", "counts_for_overbooking": false}
[4] stored prediction_id=1 round_trip_ms=57.084 review_logged=False overbooking_suggestion_id=None
[5] noshow_risk_prediction row: {'pc_eid': 5, 'score': 0.3, 'band': 'MEDIUM', 'source': 'AI', 'model_version': 'mock-0.1', 'fallback_used': 0, 'needs_review': 0}
exit=0
--- scheduler.jsonl
{"ts":"2026-12-10T21:03:37.629+00:00","event":"privacy_mask","request_id":"702e9d4a-7db2-4ebd-aeec-b5a0f717fe1f","eid":5,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:37.701+00:00","event":"assessment","request_id":"702e9d4a-7db2-4ebd-aeec-b5a0f717fe1f","eid":5,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":57.084,"fallback_used":false}
--- risk_service.jsonl
{"ts":"2026-12-10T21:03:37.683+00:00","event":"score","request_id":"702e9d4a-7db2-4ebd-aeec-b5a0f717fe1f","eid":5,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":3.571,"fallback_used":false}
```

(The demo's `[6] log file: ...` line, which only prints the local scratch path, is left
out of each block above.)

## Raw output — pytest re-run of group E

```
tests/testcases/test_group_e_failure_injection.py::test_tc20_service_down_falls_back_and_booking_saved PASSED [ 12%]
tests/testcases/test_group_e_failure_injection.py::test_tc21_slow_service_falls_back_within_timeout PASSED [ 25%]
tests/testcases/test_group_e_failure_injection.py::test_tc22_partial_input_bypassing_first_check_is_rejected[no-start-time] PASSED [ 37%]
tests/testcases/test_group_e_failure_injection.py::test_tc22_partial_input_bypassing_first_check_is_rejected[bad-pc_time] PASSED [ 50%]
tests/testcases/test_group_e_failure_injection.py::test_tc22_partial_input_bypassing_first_check_is_rejected[bad-event-date] PASSED [ 62%]
tests/testcases/test_group_e_failure_injection.py::test_tc23_rule_violating_output_blocked PASSED [ 75%]
tests/testcases/test_group_e_failure_injection.py::test_tc24_sensitive_field_rejected_and_not_logged PASSED [ 87%]
tests/testcases/test_group_e_failure_injection.py::test_tc25_wrong_api_key_rejected PASSED [100%]
======================== 8 passed, 1 warning in 6.46s =========================
```

### Log files left by each test (`<basetemp>/<test>/logs/*.jsonl`)

```
=== test_tc20 / scheduler.jsonl
{"ts":"2026-12-10T21:03:48.214+00:00","event":"privacy_mask","request_id":"64068d9a-b6a4-4154-b3fa-3ffccd616a62","eid":1,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:48.555+00:00","event":"assessment","request_id":"64068d9a-b6a4-4154-b3fa-3ffccd616a62","eid":1,"score":null,"band":"LOW","source":"RULE","model_version":null,"latency_ms":313.04,"fallback_used":true}
=== test_tc21 / scheduler.jsonl
{"ts":"2026-12-10T21:03:48.886+00:00","event":"privacy_mask","request_id":"2b6b4bcc-dc83-43a5-b8a3-d2427acfcba2","eid":1,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:49.260+00:00","event":"assessment","request_id":"2b6b4bcc-dc83-43a5-b8a3-d2427acfcba2","eid":1,"score":null,"band":"LOW","source":"RULE","model_version":null,"latency_ms":357.001,"fallback_used":true}
=== test_tc21 / risk_service.jsonl
{"ts":"2026-12-10T21:03:49.972+00:00","event":"score","request_id":"2b6b4bcc-dc83-43a5-b8a3-d2427acfcba2","eid":1,"score":0.9,"band":"HIGH","source":"AI","model_version":"mock-0.1","latency_ms":1021.585,"fallback_used":false}
=== test_tc22[no-start-time] / risk_service.jsonl
{"ts":"2026-12-10T21:03:50.094+00:00","event":"score_error","request_id":"01ef7f44-5fde-4d5d-8e89-71e7a1170815","eid":1,"model_version":"mock-0.1","error_type":"InputValidationError"}
=== test_tc22[bad-pc_time] / risk_service.jsonl
{"ts":"2026-12-10T21:03:50.178+00:00","event":"score_error","request_id":"e6a1a761-35b1-439c-b9e9-7f1275205894","eid":1,"model_version":"mock-0.1","error_type":"InputValidationError"}
=== test_tc22[bad-event-date] / risk_service.jsonl
{"ts":"2026-12-10T21:03:50.377+00:00","event":"score_error","request_id":"2c6f5fb4-fce4-4176-a3a5-c655bd68b4a4","eid":1,"model_version":"mock-0.1","error_type":"InputValidationError"}
=== test_tc23 / scheduler.jsonl
{"ts":"2026-12-10T21:03:50.814+00:00","event":"privacy_mask","request_id":"5b29ad08-3599-47bd-b34f-11c2cca1df94","eid":1,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:50.842+00:00","event":"assessment","request_id":"5b29ad08-3599-47bd-b34f-11c2cca1df94","eid":1,"score":null,"band":"LOW","source":"RULE","model_version":null,"latency_ms":11.359,"fallback_used":true}
=== test_tc23 / risk_service.jsonl
{"ts":"2026-12-10T21:03:50.822+00:00","event":"score_error","request_id":"5b29ad08-3599-47bd-b34f-11c2cca1df94","eid":1,"model_version":"mock-0.1","error_type":"OutputValidationError"}
{"ts":"2026-12-10T21:03:50.902+00:00","event":"score_error","request_id":"69d20d62-2e99-4a1d-a21b-bbebe850667b","eid":2,"model_version":"mock-0.1","error_type":"OutputValidationError"}
=== test_tc24 / scheduler.jsonl
{"ts":"2026-12-10T21:03:51.378+00:00","event":"privacy_mask","request_id":null,"eid":1,"masked_fields":["DOB","fname","phone_cell"]}
=== test_tc24 / risk_service.jsonl
{"ts":"2026-12-10T21:03:51.397+00:00","event":"score","request_id":"7a2310c1-f78f-4dc4-b70c-83df20a95a01","eid":1,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":3.536,"fallback_used":false}
=== test_tc25 / scheduler.jsonl
{"ts":"2026-12-10T21:03:53.739+00:00","event":"privacy_mask","request_id":"abe97441-4e9c-4dc2-a418-82759bff1432","eid":2,"masked_fields":["pc_aid","pc_apptstatus","pc_eid","pc_eventDate","pc_hometext","pc_pid","pc_startTime","pc_time"]}
{"ts":"2026-12-10T21:03:53.763+00:00","event":"assessment","request_id":"abe97441-4e9c-4dc2-a418-82759bff1432","eid":2,"score":null,"band":"LOW","source":"RULE","model_version":null,"latency_ms":5.579,"fallback_used":true}
=== test_tc25 / risk_service.jsonl
{"ts":"2026-12-10T21:03:52.126+00:00","event":"auth_failed","request_id":null,"error_type":"InvalidApiKey"}
{"ts":"2026-12-10T21:03:52.392+00:00","event":"auth_failed","request_id":null,"error_type":"InvalidApiKey"}
{"ts":"2026-12-10T21:03:52.671+00:00","event":"score","request_id":"b2f049df-f0cd-4070-a91d-f69015966b02","eid":1,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":11.776,"fallback_used":false}
{"ts":"2026-12-10T21:03:52.893+00:00","event":"auth_failed","request_id":null,"error_type":"InvalidApiKey"}
{"ts":"2026-12-10T21:03:53.430+00:00","event":"score","request_id":"8b5fc2ab-e842-4026-86dc-09ea203fcfca","eid":1,"score":0.3,"band":"MEDIUM","source":"AI","model_version":"mock-0.1","latency_ms":3.311,"fallback_used":false}
{"ts":"2026-12-10T21:03:53.743+00:00","event":"auth_failed","request_id":"abe97441-4e9c-4dc2-a418-82759bff1432","error_type":"InvalidApiKey"}
```

(pytest also keeps a `...current` copy of each test directory; those duplicate lines are
left out. The TC-22 and TC-24 direct-call parts write nothing to `scheduler.jsonl`
because no scheduler is involved.)

### Review rows read from each scenario's DB after the run

```
test_tc20_service_down_falls_b0      events= 1 predictions= 1 needs_review=1: 0 ai_review_log= 0 sources= RULE
test_tc21_slow_service_falls_b0      events= 1 predictions= 1 needs_review=1: 0 ai_review_log= 0 sources= RULE
test_tc22_partial_input_bypass0      events= 1 predictions= 0 needs_review=1: 0 ai_review_log= 0 sources= None
test_tc23_rule_violating_outpu0      events= 2 predictions= 1 needs_review=1: 0 ai_review_log= 0 sources= RULE
test_tc24_sensitive_field_reje0      events= 1 predictions= 0 needs_review=1: 0 ai_review_log= 0 sources= None
test_tc25_wrong_api_key_reject0      events= 2 predictions= 1 needs_review=1: 0 ai_review_log= 0 sources= RULE
test_tc22_partial_input_bypass1      events= 1 predictions= 0 needs_review=1: 0 ai_review_log= 0 sources= None
test_tc22_partial_input_bypass2      events= 1 predictions= 0 needs_review=1: 0 ai_review_log= 0 sources= None
--- demo DB (last demo run = tc24_privacy scenario):
ai_review_log rows: 0
```
