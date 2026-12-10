"""PLACEHOLDER (Member 1 - Raheel): Kaggle CSV -> feature table.

Input:  data/KaggleV2-May-2016.csv (not committed; download from Kaggle "Medical
        Appointment No Shows").
Output: data/features.csv with the 14 FeatureVector columns + label `no_show` (1/0).

Plan:
  1. Map columns: PatientId -> pc_pid, AppointmentID -> pc_eid, ScheduledDay -> pc_time,
     AppointmentDay -> pc_eventDate, No-show ('Yes'/'No') -> pc_apptstatus ('?'/'@').
  2. Rebuild each patient's history and call risk_service.features.compute_features()
     so training and serving use the same feature code.
  3. Drop identifying columns before writing output.
Known gaps: the CSV has no appointment time (hour_of_day) and no provider id
(Neighbourhood is the closest proxy) - see PROJECT_STATUS.md, Known issues.
"""

from __future__ import annotations

import sys

from config.settings import REPO_ROOT

RAW_CSV = REPO_ROOT / "data" / "KaggleV2-May-2016.csv"
OUT_CSV = REPO_ROOT / "data" / "features.csv"


def main() -> int:
    if not RAW_CSV.exists():
        print(f"missing {RAW_CSV}; download the Kaggle CSV into data/", file=sys.stderr)
        return 1
    print("prepare_data.py is a placeholder - not implemented yet", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
