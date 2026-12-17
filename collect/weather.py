"""Hourly weather at Makariou from Open-Meteo (CC BY 4.0, free, no key). Rain and heat explain
footfall and cycling swings, so every scorecard reads counts against weather.

  python collect/weather.py --days-back 10
  python collect/weather.py --start 2023-08-01 --end 2026-12-16
Output: data/weather/YYYY-MM.csv
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CENTRE, DATA, TZ, session, upsert  # noqa: E402

VARS = "temperature_2m,apparent_temperature,precipitation,rain,wind_speed_10m,weather_code"
S = session()


def fetch(a: dt.date, b: dt.date, recent: bool) -> pd.DataFrame:
    base = "https://api.open-meteo.com/v1/forecast" if recent else "https://archive-api.open-meteo.com/v1/archive"
    params = dict(latitude=CENTRE[0], longitude=CENTRE[1], hourly=VARS, timezone="Asia/Nicosia",
                  start_date=a.isoformat(), end_date=b.isoformat())
    h = S.get(base, params=params, timeout=120).json()["hourly"]
    df = pd.DataFrame(h).rename(columns={"time": "datetime_local"})
    df["datetime_local"] = df["datetime_local"].str.replace("T", " ")
    return df.dropna(subset=["temperature_2m"])


def run(start: dt.date, end: dt.date):
    today = dt.datetime.now(TZ).date()
    archive_end = min(end, today - dt.timedelta(days=6))     # archive lags ~5 days
    parts = []
    if start <= archive_end:
        parts.append(fetch(start, archive_end, recent=False))
    if end > archive_end:
        parts.append(fetch(max(start, archive_end + dt.timedelta(days=1)), min(end, today), recent=True))
    df = pd.concat(parts)
    for m, g in df.groupby(df.datetime_local.str[:7]):
        upsert(DATA / "weather" / f"{m}.csv", g, ["datetime_local"])
    print(start, end, len(df), "hours")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--days-back", type=int)
    a = ap.parse_args()
    today = dt.datetime.now(TZ).date()
    if a.days_back:
        run(today - dt.timedelta(days=a.days_back), today - dt.timedelta(days=1))
    else:
        run(dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end) if a.end else today - dt.timedelta(days=1))
