"""Select the 30 Assignment 4 evaluation cases (Q1(b)) reproducibly.

Run BEFORE any model prediction is looked at:  python -m eval.select_a4_cases

Source pool: held-out TEST-split patients of data/features.csv (PatientId-grouped split,
seed 42, built by training/prepare_data.py). The model never sees these patients during
training or calibration. Assignment 3 used no Kaggle rows at all (its TC-01..39 used
hand-made fixtures), so none of these cases were used in Assignment 3.

Categories are defined from prediction-time features only (never from a model output),
checked in this order so every row has exactly one category:

  difficult  D-threshold: lead_days 13..16, i.e. within 2 days of the V0 rule's
                          "lead_days > 14" boundary
             D-conflict:  prior_noshows >= 1 but the most recent past appointment was
                          attended (history and latest behaviour disagree)
  rare       R-long-lead:  lead_days >= 60            (about 2% of test rows)
             R-multi-noshow: prior_noshows >= 2       (about 2%)
             R-dense-history: prior_appointments >= 5 (about 4%)
  common     everything else (including cold-start patients, who are 72% of this
             dataset and therefore common, not rare, here)

Fixed stratified quotas (attended, no-show) per sub-category give 15 / 10 / 5 cases and
15 attended + 15 no-show overall. The sample is deliberately enriched to 50% no-show for
testing; the real no-show prevalence in the dataset is about 20%, so pass rates on this
set are not clinic-level accuracy. One case per patient at most.
"""

from __future__ import annotations

import sys

import pandas as pd

from config.settings import REPO_ROOT
from risk_service.features import FeatureVector

SEED = 42
FEATURES_CSV = REPO_ROOT / "data" / "features.csv"
OUT_CSV = REPO_ROOT / "eval" / "a4_test_cases.csv"
SOURCE = "Kaggle KaggleV2-May-2016.csv (Hoppen 2016), held-out test-split patient"

# (category, sub-category, attended quota, no-show quota) in sampling order
QUOTAS = [
    ("difficult", "D-threshold", 1, 2),
    ("difficult", "D-conflict", 1, 1),
    ("rare", "R-long-lead", 2, 2),
    ("rare", "R-multi-noshow", 1, 2),
    ("rare", "R-dense-history", 2, 1),
    ("common", "C-typical", 8, 7),
]

JUSTIFICATION = {
    "D-threshold": "lead_days={lead} is within 2 days of the V0 rule boundary (lead_days > 14)",
    "D-conflict": (
        "{ns} prior no-show(s) in {pa} prior appointments, but the most recent one was "
        "attended (conflicting indicators)"
    ),
    "R-long-lead": "unusually long lead time: {lead} days (>= 60, about 2% of test rows)",
    "R-multi-noshow": "{ns} prior no-shows (>= 2, about 2% of test rows)",
    "R-dense-history": "dense history: {pa} prior appointments (>= 5, about 4% of test rows)",
    "C-typical": "typical booking: lead_days={lead}, {pa} prior appointment(s), {ns} no-show(s)",
}


def subcategory(row: pd.Series) -> str:
    if 13 <= row.lead_days <= 16:
        return "D-threshold"
    if row.prior_noshows >= 1 and row.last_appt_was_noshow == 0:
        return "D-conflict"
    if row.lead_days >= 60:
        return "R-long-lead"
    if row.prior_noshows >= 2:
        return "R-multi-noshow"
    if row.prior_appointments >= 5:
        return "R-dense-history"
    return "C-typical"


def select(features: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    pool = features[features["split"] == "test"].sort_values("source_row").copy()
    pool["subcategory"] = pool.apply(subcategory, axis=1)
    used_patients: set[str] = set()
    picked: list[pd.DataFrame] = []
    for category, sub, n_attend, n_noshow in QUOTAS:
        for label, n in ((0, n_attend), (1, n_noshow)):
            cand = pool[
                (pool["subcategory"] == sub)
                & (pool["no_show"] == label)
                & (~pool["patient_key"].isin(used_patients))
            ]
            # one row per patient, then a fixed-seed sample
            cand = cand.drop_duplicates("patient_key")
            if len(cand) < n:
                raise RuntimeError(f"not enough candidates for {sub}/{label}")
            chosen = cand.sample(n=n, random_state=seed).copy()
            chosen["category"] = category
            used_patients.update(chosen["patient_key"])
            picked.append(chosen)
    cases = pd.concat(picked).reset_index(drop=True)
    cases.insert(0, "case_id", [f"A4-{i:02d}" for i in range(1, len(cases) + 1)])
    cases["expected_label"] = cases["no_show"].map({1: "NO_SHOW", 0: "ATTENDED"})
    cases["source"] = cases["source_row"].map(
        lambda r: f"{SOURCE}; CSV data row {r} (0-based, header excluded)"
    )
    cases["selection_justification"] = cases.apply(
        lambda r: JUSTIFICATION[r.subcategory].format(
            lead=int(r.lead_days), ns=int(r.prior_noshows), pa=int(r.prior_appointments)
        ),
        axis=1,
    )
    cols = (
        ["case_id", "category", "subcategory"]
        + FeatureVector.names()
        + ["expected_label", "source", "selection_justification"]
    )
    return cases[cols]  # patient_key and raw ids are deliberately not written


def main() -> int:
    if not FEATURES_CSV.exists():
        print(f"missing {FEATURES_CSV}; run python -m training.prepare_data", file=sys.stderr)
        return 1
    cases = select(pd.read_csv(FEATURES_CSV))
    cases.to_csv(OUT_CSV, index=False)
    print(f"wrote {len(cases)} cases to {OUT_CSV}")
    print(cases.groupby(["category", "expected_label"]).size().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
