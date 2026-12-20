"""Kaggle "Medical Appointment No Shows" CSV -> leakage-safe feature table (Assignment 4).

Input:  data/KaggleV2-May-2016.csv (public Kaggle dataset, not committed; see README).
Output: data/features.csv (gitignored) with
        source_row, patient_key, split, the 14 FeatureVector columns, and label no_show (1/0).

Mapping to the OpenEMR simulation (the same Appointment / compute_features code the
service uses, so training and serving share one feature implementation):

  PatientId      -> pc_pid  (only used for grouping; never written out raw)
  AppointmentID  -> pc_eid  (never written out)
  ScheduledDay   -> pc_time (the booking moment = prediction time)
  AppointmentDay -> pc_eventDate
  No-show Yes/No -> pc_apptstatus '?' (no-show) / '@' (arrived)

Leakage rules (I2 / RQ-08, Assignment 4 Step 3):
  * Prediction time is the booking moment (ScheduledDay). A past appointment is only
    used as history if its AppointmentDay is strictly BEFORE the booking date, i.e. its
    outcome was already known when this booking was made. Appointments booked earlier
    but taking place on/after the booking date are not history.
  * patient_appts_same_day counts the patient's appointments on the same date that had
    already been booked at this booking's ScheduledDay (including this one), mirroring
    what the live database would contain at scoring time.
  * The label of the target row is never used to build its own features.

Fields the Kaggle CSV does not have (issue I2):
  * Appointment hour: every AppointmentDay is 00:00:00, so hour_of_day is the literal
    value 0 for every row (DEFAULT_START_TIME). The feature is constant in training.
  * Provider id: none. provider_noshow_rate uses compute_features' own default for "no
    provider history" (0.0) and provider_appts_same_day is 1 (only the target itself is
    known to belong to the unknown provider). Both are constant in training.
  Constant training features carry no information, so a tree model cannot split on them
  and its scores do not depend on these three inputs at serving time. Neighbourhood was
  not used as a provider proxy: it is a clinic area with hundreds of bookings a day, so
  its counts would not match the per-provider scale the live service computes.
  * Cancellations do not exist in the CSV, so prior_cancellations is always 0.

Rows dropped: AppointmentDay before the booking date (negative lead time, 5 rows in the
2016 file) because such a booking cannot exist at prediction time.

Split: GroupShuffleSplit on PatientId, seed 42 -> 60% train / 20% validation / 20% test
patients. No patient appears in two splits.
"""

from __future__ import annotations

import hashlib
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from config.settings import REPO_ROOT
from data_access.repositories import NO_SHOW, Appointment
from risk_service.features import FeatureVector, compute_features

RAW_CSV = REPO_ROOT / "data" / "KaggleV2-May-2016.csv"
OUT_CSV = REPO_ROOT / "data" / "features.csv"
SEED = 42
TEST_FRACTION = 0.20
VAL_FRACTION_OF_REST = 0.25  # 0.25 * 0.80 = 0.20 of all patients
ARRIVED = "@"
DEFAULT_START_TIME = "00:00"  # Kaggle AppointmentDay has no time of day (I2)
PROVIDER_PLACEHOLDER = "UNKNOWN"  # Kaggle has no provider id (I2)
DEFAULT_PROVIDER_APPTS_SAME_DAY = 1
REQUIRED_COLUMNS = ["PatientId", "AppointmentID", "ScheduledDay", "AppointmentDay", "No-show"]
# Fixed salt: patient_key only needs to be stable for grouping, not secret. It is kept in
# the gitignored features.csv and never copied into committed evaluation files.
_KEY_SALT = "cse325-a4"


def patient_key(patient_id: object) -> str:
    raw = f"{_KEY_SALT}:{int(float(patient_id))}".encode()
    return hashlib.sha256(raw).hexdigest()[:16]


def load_raw(path: Path = RAW_CSV) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing columns {missing}")
    df = df.reset_index(names="source_row")
    df["scheduled_ts"] = pd.to_datetime(df["ScheduledDay"], utc=True)
    df["event_date"] = pd.to_datetime(df["AppointmentDay"], utc=True).dt.date
    df["booked_date"] = df["scheduled_ts"].dt.date
    df["no_show"] = (df["No-show"].str.strip().str.lower() == "yes").astype(int)
    return df


def drop_invalid(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    bad = df["event_date"] < df["booked_date"]
    return df.loc[~bad].copy(), int(bad.sum())


def history_for(recs: list[dict], i: int) -> list[int]:
    """Indexes of the patient's appointments whose outcome was known when row i was booked."""
    booked = recs[i]["booked_date"]
    return [j for j, o in enumerate(recs) if j != i and o["event_date"] < booked]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute the 14 features for every row with prediction-time-only information."""
    rows: list[dict] = []
    for pid, group in df.groupby("PatientId", sort=False):
        recs = group.to_dict("records")
        appts = [
            Appointment(
                pc_eid=int(r["AppointmentID"]),
                pc_pid=str(pid),
                pc_aid=PROVIDER_PLACEHOLDER,
                pc_eventDate=r["event_date"].isoformat(),
                pc_startTime=DEFAULT_START_TIME,
                pc_time=r["booked_date"].isoformat(),
                pc_apptstatus=NO_SHOW if r["no_show"] == 1 else ARRIVED,
            )
            for r in recs
        ]
        same_day: dict[object, list[int]] = defaultdict(list)
        for i, r in enumerate(recs):
            same_day[r["event_date"]].append(i)
        key = patient_key(pid)
        for i, r in enumerate(recs):
            # same-day count = bookings already made at this moment (incl. this one)
            n_same_day = sum(
                1 for j in same_day[r["event_date"]] if recs[j]["scheduled_ts"] <= r["scheduled_ts"]
            )
            fv = compute_features(
                appts[i],
                patient_history=[appts[j] for j in history_for(recs, i)],
                provider_history=[],
                provider_appts_same_day=DEFAULT_PROVIDER_APPTS_SAME_DAY,
                patient_appts_same_day=n_same_day,
            )
            row = {"source_row": int(r["source_row"]), "patient_key": key}
            row.update(zip(FeatureVector.names(), fv.as_list(), strict=True))
            row["no_show"] = int(r["no_show"])
            rows.append(row)
    return pd.DataFrame(rows).sort_values("source_row").reset_index(drop=True)


def assign_split(features: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    groups = features["patient_key"].to_numpy()
    idx = np.arange(len(features))
    outer = GroupShuffleSplit(n_splits=1, test_size=TEST_FRACTION, random_state=seed)
    rest_idx, test_idx = next(outer.split(idx, groups=groups))
    inner = GroupShuffleSplit(n_splits=1, test_size=VAL_FRACTION_OF_REST, random_state=seed)
    tr, va = next(inner.split(rest_idx, groups=groups[rest_idx]))
    split = np.empty(len(features), dtype=object)
    split[rest_idx[tr]] = "train"
    split[rest_idx[va]] = "val"
    split[test_idx] = "test"
    features = features.copy()
    features.insert(2, "split", split)
    return features


def check_split(features: pd.DataFrame) -> None:
    per_patient = features.groupby("patient_key")["split"].nunique()
    if (per_patient > 1).any():
        raise AssertionError("a patient appears in more than one split")


def main() -> int:
    if not RAW_CSV.exists():
        print(
            f"missing {RAW_CSV}\nDownload 'KaggleV2-May-2016.csv' from "
            "https://www.kaggle.com/datasets/joniarroba/noshowappointments and place it "
            "at that path. No data is generated without it.",
            file=sys.stderr,
        )
        return 1
    raw = load_raw()
    valid, dropped = drop_invalid(raw)
    features = assign_split(build_features(valid))
    check_split(features)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(OUT_CSV, index=False)
    counts = features.groupby("split")["no_show"].agg(["count", "sum", "mean"])
    print(f"read {len(raw)} rows, dropped {dropped} with appointment before booking date")
    print(f"wrote {len(features)} rows to {OUT_CSV}")
    print(f"patients: {features['patient_key'].nunique()}")
    print(counts.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
