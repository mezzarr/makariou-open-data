"""Air quality, hourly, from the Department of Labour Inspection (licence CC BY-SA 4.0).

Stations kept: Nicosia Traffic (station_1, ~2 km SW of Makariou: a city-level reference, NOT a
corridor measurement) and Nicosia Residential (station_2, background). Nothing official measures
air on Makariou itself; see README ("what we still need").

  python collect/air_quality.py --days-back 7
  python collect/air_quality.py --start 2023-09-01 --end 2026-12-16
Output: data/air_quality/YYYY-MM.csv.gz  (datetime_local, station, pollutant, value in ug/m3)
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, TZ, polite_sleep, session, upsert  # noqa: E402

URL = "https://www.airquality.dli.mlsi.gov.cy/all_stations_data_range_PM/{a}%2000:00/{b}%2023:00"
STATIONS = {"station_1": "nicosia_traffic", "station_2": "nicosia_residential"}
NAMES = {"SO₂": "SO2", "PM₁₀": "PM10", "PM₂.₅": "PM2.5", "O₃": "O3", "NO₂": "NO2", "NOₓ": "NOx", "NO": "NO",
         "CO": "CO", "C₆H₆": "C6H6"}
S = session()


def fetch(a: dt.date, b: dt.date) -> pd.DataFrame:
    # The DLI site sometimes answers with an empty page (19 Dec 2026, from GitHub): wait and try again.
    for wait in (30, 90, 180, None):
        r = S.get(URL.format(a=a.isoformat(), b=b.isoformat()), timeout=120)
        try:
            js = r.json()
            break
        except ValueError:
            print(f"DLI answered {r.status_code} with {len(r.content)} bytes, not JSON" + (f"; retrying in {wait}s" if wait else ""), flush=True)
            if wait is None:
                raise
            polite_sleep(wait)
    rows = []
    for sid, label in STATIONS.items():
        st = (js.get("data") or {}).get(sid) or {}
        for _, rec in (st.get("values") or {}).items():
            p = rec.get("pollutants") or {}
            t = p.get("date_time")
            for k, v in p.items():
                if k.startswith("pollutant_") and v.get("value") not in (None, ""):
                    rows.append({"datetime_local": t[:16], "station": label,
                                 "pollutant": NAMES.get(v.get("notation"), v.get("notation")),
                                 "value": round(float(v["value"]), 2)})
    return pd.DataFrame(rows)


def run(start: dt.date, end: dt.date):
    d = start
    while d <= end:
        e = min(end, d + dt.timedelta(days=6))
        df = fetch(d, e)
        if len(df):
            for m, g in df.groupby(df.datetime_local.str[:7]):
                upsert(DATA / "air_quality" / f"{m}.csv.gz", g, ["datetime_local", "station", "pollutant"])
        print(d, e, len(df), "rows", flush=True)
        d = e + dt.timedelta(days=1)
        polite_sleep(0.5)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--days-back", type=int)
    a = ap.parse_args()
    today = dt.datetime.now(TZ).date()
    if a.days_back:
        run(today - dt.timedelta(days=a.days_back), today)
    else:
        run(dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end) if a.end else today)
