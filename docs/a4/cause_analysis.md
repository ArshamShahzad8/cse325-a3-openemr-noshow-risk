# Assignment 4 — Cause analysis of six cases (Q3(c))

Run 1 of `eval/a4_results.csv`. Group sizes (V2 against V0): V2 passed / V0 failed = 8,
V0 passed / V2 failed = 8, both failed = 7, so every group has at least two cases and no
substitute group was needed. Within each group the two cases were chosen to show two
different causes. "Train-split evidence" counts come from `data/features.csv` (train
patients only), never from the test cases.

| Test case | Features (prediction time) | Actual | V0 result | V1 result | V2 result | Cause and evidence | Could it be fixed? How? |
|---|---|---|---|---|---|---|---|
| **A4-04** (difficult, D-conflict) | lead 7 days; 2 prior appointments, 1 no-show, most recent **attended** | ATTENDED | HIGH → **FAIL** | MEDIUM (0.30) → PASS | MEDIUM, 0.296 → **PASS** | **Rule.** V0 fires on *any* past no-show (`prior_noshows >= 1`) and ignores that the patient attended since. In the train split, patients with a past no-show whose last visit was attended miss only 16.7 % of appointments (n = 2,313); V2 learned this and scores 0.296, close to that rate. | Yes for V0: require `last_appt_was_noshow = 1` or `prior_noshow_rate >= 0.5`. This is a rule change and would need its own evaluation. |
| **A4-06** (rare, R-long-lead) | lead **63** days; no prior history (cold start) | ATTENDED | HIGH → **FAIL** | MEDIUM → PASS | MEDIUM, 0.327 → **PASS** | **Rule.** V0's `lead_days > 14` flag treats every long-lead booking as a likely no-show, but in the train split lead ≥ 60 days has a 29.3 % no-show rate (n = 1,292): 7 in 10 such patients come. V2's 0.327 reflects that rate. | Not with a single cut-off: a higher lead threshold would trade these false alarms for missed no-shows. A score (V2) handles it better than a yes/no rule. |
| **A4-11** (rare, R-multi-noshow) | **same-day** booking; 4 prior appointments, **4 no-shows**, last was a no-show | NO_SHOW | HIGH → **PASS** | MEDIUM → FAIL | LOW, 0.176 → **FAIL** | **Data / model.** V2 has learned that same-day bookings are rarely missed (4.8 % in train, n = 23,024). Even with 2+ past no-shows, same-day bookings in the train split were missed only 20.9 % of the time (n = 886), so 0.176 is a faithful estimate for this group; this particular patient was in the minority. V0 wins by being blunt. | Partly. More history and features (reminder/SMS, age, travel) could separate this patient; the A4 FeatureVector cannot. A monotonic constraint on `prior_noshows` would not change much, because the training data itself shows low risk for this group. |
| **A4-12** (rare, R-multi-noshow) | lead 12 days; 3 prior appointments, **3 no-shows** | NO_SHOW | HIGH → **PASS** | MEDIUM → FAIL | MEDIUM, **0.361** → **FAIL** | **Threshold (policy), not ranking.** 0.361 is V2's highest score among all 30 cases, so the model ranked this patient as the riskiest; it fails only because HIGH starts at 0.45. A calibrated model at 20 % prevalence rarely reaches 0.45: only 0.9 % of the 22,151 test appointments do (99th percentile 0.440, 80th percentile 0.309). | Yes, but only by a policy decision: choose the HIGH (or a separate "call first") threshold on the **validation** split, e.g. the score of the top-20 % outreach budget, re-approve it under RQ-02/RQ-08 and re-test. It was not done in A4 because thresholds must not be tuned on the 30 test cases. |
| **A4-02** (difficult, D-threshold) | lead **14** days (exactly at V0's limit); no prior history | NO_SHOW | LOW → **FAIL** | MEDIUM → FAIL | MEDIUM, 0.310 → **FAIL** | **Rule boundary + missing information.** V0 uses `> 14`, so 14 days is just outside the flag (A4-03, lead 15, was flagged and passed). V2 scores 0.310, above the population average (cold-start bookings at 13–14 days lead: 31.1 % no-show in train, n = 2,096), but nothing else about a first-time patient distinguishes the one who will not come. | Not reliably. Moving the rule to `>= 14` would catch this case but also flag thousands of attenders. Better data (reminder status, demographics, travel distance) is the only real fix. |
| **A4-26** (common, C-typical) | **same-day** booking; no prior history | NO_SHOW | LOW → **FAIL** | MEDIUM → FAIL | LOW, 0.040 → **FAIL** | **Data (irreducible with these features).** Same-day, first-time bookings are almost always attended: 3.8 % no-show in train (n = 14,322), 3.7 % in test. V2's 0.040 matches that rate. No version can recognise this patient from booking-time history alone. | No, not from the FeatureVector. This is the expected small error rate of a calibrated model. |

## What the six cases show together

* V2's wins over V0 (A4-04, A4-06) come from **fewer false alarms**: V2 does not flag
  attended patients just because of one old no-show or a long lead time.
* V2's losses to V0 (A4-11, A4-12) come from the **fixed 0.45 HIGH threshold**: V2 never
  outputs HIGH on these 30 cases, so on the binary pass rule it cannot catch any no-show.
  A4-12 shows the model *ranked* the risk correctly; A4-11 shows the training data
  genuinely says such bookings are usually kept.
* Both-failed cases (A4-02, A4-26) are first-time patients with no history: the missing
  features recorded as issue I2 / risk R3 limit every version.
* V1 (constant MEDIUM) passes exactly the attended cases; its results carry no
  information about the patient.
