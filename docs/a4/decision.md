# Assignment 4 — Evaluation and decision (Q4)

Figures from `docs/a4/evaluation_summary.md` (30 cases, `eval/a4_results.csv`) and the
whole held-out test split (22,151 appointments, `eval/results/a4_test_split_metrics.json`).

## Q4(a) V2 against the acceptance criteria set before the runs

| # | Criterion (from `evaluation_plan.md`) | V2 measured | Met? |
|---|---|---|---|
| AC-1 | Pass rate ≥ 70 % and not lower than V0 | 15/30 = **50.0 %** in all three runs; V0 also 15/30 (50.0 %) | **No** (not lower than V0, but far below 70 %) |
| AC-2 | Recall ≥ 60 % for each class | NO_SHOW **0 %** (0/15); ATTENDED 100 % (15/15) | **No** |
| AC-3 | No-show precision ≥ 60 % | V2 never predicted NO_SHOW (0 HIGH bands), so precision is **undefined** | **No** |
| AC-4 | 100 % pass/fail consistency over 3 runs | 30/30 cases identical (scores bit-identical) | Yes |
| AC-5 | Scoring p95 < 300 ms | p95 **1.7661 ms** (median 1.3209, max 2.4652; 90 calls) | Yes |

Separately, the RQ-08 activation gate **passed** (ROC-AUC 0.7173 ≥ 0.65, PR-AUC 0.3306 ≥
0.30, Brier 0.1443 ≤ 0.25, n = 22,151 ≥ 50).

**Decision: use a hybrid (keep the Assignment 3 hybrid; V2 is not adopted and not
activated).** Three figures support it:

1. **Pass rate 50.0 % for V2 = 50.0 % for V0 = 50.0 % for V1**, below the 70 % target;
   the case-by-case table shows V2 and V0 disagree on 16 cases, 8 each way, so neither is
   better on this set.
2. **No-show recall 0 % for V2 against 53.3 % for V0.** Under the application's fixed
   HIGH ≥ 0.45 threshold, V2 produced no HIGH band on the 30 cases and only 0.9 % HIGH on
   the 22,151 test appointments (no-show recall at HIGH 1.8 %), so it cannot drive
   reminder priority or overbooking.
3. **ROC-AUC 0.717 for V2 against 0.601 for V0**, top-20 % outreach recall 0.344 against
   0.310, Brier 0.144 against 0.170 for V1: V2 ranks risk better than the rule across real
   prevalence and is well calibrated, so it is worth keeping for further investigation.

Exactly when each method is used:

* **Every booking's band in production (reminder priority, overbooking): the V0 rule.**
  Production configuration keeps `ACTIVE_MODEL` at its default (`mock`) with
  `AI_ENABLED=false`, so the AI is never called and the rule decides (A3 D2 flag). V2
  (`gbm-a4-f1763c3919`) is **not** set as `ACTIVE_MODEL` even though the RQ-08 gate would
  allow it, because AC-1..AC-3 failed. This is a team decision recorded here, not a code
  block; the gate thresholds were not changed.
* **The AI path is used only when the service is configured with `ACTIVE_MODEL=gbm` and a
  passing manifest**, in a test or demonstration environment, and every AI failure,
  invalid output or timeout still falls back to the rule (TC-42, TC-43).
* Human review stays as in A3: scores within ±0.05 of 0.20/0.45, `ai_output_invalid`
  fallbacks, all overbooking suggestions and admin incidents.

Before V2 may be reconsidered: choose the no-show operating threshold on the
**validation** split (for example the score that selects the top 20 % for outreach, derived on the
validation split only), get it approved as a change to
the RQ-02 thresholds, then re-run the A4 criteria on a **new** case sample.

## Q4(b) Check on the Assignment 3 decision

A3 decided: **Hybrid (conditional adoption)** — keep the deterministic rule for production
decisions and keep the AI pipeline behind the RQ-08 activation gate until a trained,
calibrated model passes real evaluation.

The new evidence **supports the hybrid decision but changes one of its assumptions.** A
trained, calibrated model now exists and passes the RQ-08 gate, yet it fails the A4
acceptance criteria because the gate measures ranking and calibration (ROC-AUC, PR-AUC,
Brier) and not behaviour at the application's operating threshold. So "passes the gate"
is not enough on its own to switch production to the AI. The rule therefore stays the
decision maker, and activation additionally requires the A4 criteria (recorded above).

A3 also stated that the gate existed in the submitted code. In the shared repository it
did not: the commit holding it (`d558ab1`) was never pushed, so `a3-final` is `755483f`
and A4 re-implemented the gate from the A3 report's rules as a documented repair.

### Risk register update — R3

| Risk | A3 status | A4 update |
|---|---|---|
| **R3: Kaggle CSV missing `hour_of_day` and `provider_id` (I2); training gap** | Occurred; mitigation "low so far: documented, not yet implemented"; **Open (blocks real training)** | **Partially mitigated; training gap closed, information gap remains.** `training/prepare_data.py` maps the CSV to the 14-field FeatureVector with leakage-safe history and documented constant defaults (hour 0, provider no-show rate 0, provider load 1). The model is trained, calibrated and evaluated, and TC-38/39 now pass. Residual impact (measured): the three defaulted features carry no information (TC-40 shows the score does not change with them), no demographic or reminder features exist in the contract, and V2 reaches ROC-AUC 0.717 (A1's richer, leakage-prone model: 0.741) and never reaches the HIGH threshold on the 30 cases. Likelihood: certain while only Kaggle data is used. Impact: high (V2 not adoptable). Next action: obtain a real OpenEMR extract with appointment times and provider ids, or approve a validation-based operating threshold, then re-evaluate. Owner: Member 1. |

Related: **R5 (unevaluated model activated accidentally)** remains mitigated by the gate,
but A4 shows that a gate-passing model can still be unsuitable, so activation also needs
the A4 criteria and human sign-off.

## Q4(c) Limits of the evidence

* **Size.** 30 cases give wide uncertainty: the 95 % Wilson interval for 15/30 is about
  33 %–67 %, so V0, V1 and V2 cannot be told apart from the pass rate alone. With 8
  discordant cases each way, a McNemar comparison of V2 against V0 shows no difference.
  The 22,151-row test split is the stronger evidence for ranking quality.
* **Enrichment.** 50 % of the cases are no-shows against about 20 % in the data, and the
  rare/difficult groups were over-sampled. Pass rates and precision on this set are not
  clinic-level accuracy (precision would be lower at 20 % prevalence).
* **One dataset, one place, six weeks.** All rows come from public appointments in one
  Brazilian city in April–June 2016, with only six weeks of history. It cannot show how
  the model behaves at another clinic, in another year, or for patients with long
  histories.
* **No fairness evidence.** The FeatureVector excludes demographics, but outcomes can
  still differ by group. A1 already observed recall of 0.107 for patients aged 60+ (risk
  R4). A4 did not re-measure subgroup recall.
* **Not clinical validation.** Meeting academic thresholds on retrospective public data
  is not evidence of safety or benefit in a clinic.

**One further test needed before real use:** a prospective **silent-mode (shadow) trial**
on the clinic's own OpenEMR data: score every new booking with V2 without showing or
using the result, for at least one month, then compare V2 and the rule on the real
outcomes, overall and by age band, sex and neighbourhood, with an independent clinical
reviewer signing off the operating threshold and the fairness results.

## Q4(d) Testing AI compared with testing traditional code

For the traditional rule, a test can state the exact correct output in advance and one
counter-example proves a bug: TC-06 checks that `(prior_noshows=0, lead_days=15)` gives
HIGH, and it always will. For the AI, a single "wrong" answer is not a bug on its own.
In A4, case **A4-11** (4 of 4 past appointments missed) got V2 score 0.176 (LOW), which
looks like a defect, but the training data shows that same-day bookings by patients with
2+ past no-shows were missed only 20.9 % of the time (n = 886), so the model is behaving
as trained. AI results therefore have to be judged statistically over many cases
(ROC-AUC, calibration, recall per class) and with repeated runs, and the tests must
check properties such as range, determinism and leakage (TC-40..TC-44) instead of one
exact value. The equal 15/30 totals with 8 opposite disagreements also show that an AI
change can make different cases fail without moving the headline number.
