"""Fail (exit 1) only when a source has actually stopped delivering, not on a one-off glitch.

The daily job re-fetches several days back (cameras 7, DLI air 7, weather 10, Smart Nicosia air/parking 3), so a
source that fails one morning is filled in the next. This check looks at the newest timestamp stored for each source
and fails the job (GitHub then e-mails the owner) when one is older than its limit. It also writes a table to the
run's summary page.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, TZ  # noqa: E402

# (label, folder, pattern, time column, max age in hours)
SOURCES = [
    ("Smart Nicosia cameras", "smartnicosia/hourly", "*.csv.gz", "hour_local", 48),
    ("Smart Nicosia parking sensors", "smartnicosia/parking_events", "*.csv.gz", "ts_local", 48),
    ("Smart Nicosia air/noise units", "smartnicosia/air", "*.csv.gz", "hour_local", 72),
    ("DLI air quality", "air_quality", "*.csv.gz", "datetime_local", 96),
    ("Open-Meteo weather", "weather", "*.csv", "datetime_local", 48),
]


def newest(folder: str, pattern: str, col: str):
    files = sorted((DATA / folder).glob(pattern))
    for f in reversed(files[-2:]):          # the newest month, or the one before at a month change
        s = pd.read_csv(f, usecols=[col])[col]
        if len(s):
            return pd.to_datetime(s).max()
    return None


def main() -> int:
    now = pd.Timestamp(dt.datetime.now(TZ).replace(tzinfo=None))
    rows, stale = [], []
    for label, folder, pattern, col, limit in SOURCES:
        t = newest(folder, pattern, col)
        age = None if t is None else (now - t).total_seconds() / 3600
        # weather files hold forecast hours too: a future timestamp is fine
        ok = t is not None and age <= limit
        rows.append(f"| {label} | {t if t is not None else '—'} | {'' if age is None else f'{max(age, 0):.0f} h'} | {limit} h | {'ok' if ok else 'STALE'} |")
        if not ok:
            stale.append(label)
    table = "\n".join(["| Source | Newest data (Cyprus time) | Age | Limit | |", "|---|---|---|---|---|", *rows])
    print(table)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("### Data freshness\n\n" + table + "\n")
    for s in stale:
        print(f"::error::{s}: no new data within the limit")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
