"""Smart Nicosia (City of Nicosia) camera counts -> hourly counts per count line.

API: https://nokia.smartnicosia.eu/api-docs/  (base /backend/openapi, no login needed)
  /analytics                          camera list with its count lines
  /getTrafficReports?group_by=stream  counts per camera, per line, per object type, per crossing direction

Method (see METHOD.md): we query ALL cameras for one local hour at a time, with the window
[hour_start, hour_start + 1 h - 1 ms]. 24 such windows sum exactly to the daily totals (checked
17 Dec 2026). Object types: 0 people, 1 bike, 2 car, 3 motorcycle, 4 bus, 5 truck.
Crossing direction keys '1' / '2' are kept as the platform gives them.

Usage:
  python collect/smartnicosia.py cameras
  python collect/smartnicosia.py coverage          # recompute data/smartnicosia/coverage.csv for all months
  python collect/smartnicosia.py hourly --days-back 7
  python collect/smartnicosia.py hourly --start 2023-09-01 --end 2026-12-16 --reverse
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, TZ, polite_sleep, read_csv_any, session, upsert, write_csv_any  # noqa: E402

BASE = "https://nokia.smartnicosia.eu/backend/openapi"
TYPES = {"0": "people", "1": "bike", "2": "car", "3": "motorcycle", "4": "bus", "5": "truck"}
OUT = DATA / "smartnicosia"
S = session()


def clean(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip())


# ---------------------------------------------------------------- cameras
def cameras() -> pd.DataFrame:
    js = S.get(f"{BASE}/analytics", timeout=60).json()
    rows = []
    for a in js.get("analytics", []):
        created = dt.datetime.fromtimestamp(a["created_at"] / 1000, dt.timezone.utc) if a.get("created_at") else None
        lines = (a.get("module") or {}).get("lines") or []
        for ln in lines or [{}]:
            rows.append({
                "cam_id": a["id"], "cam_name": clean(a.get("name")), "status": a.get("status"),
                "created_utc": created.strftime("%Y-%m-%d") if created else "",
                "line": clean(ln.get("name", "")), "line_direction": ln.get("direction", ""),
                "line_count_type": ln.get("count_type", ""),
                "line_types": ",".join(TYPES.get(str(t), str(t)) for t in ln.get("types", [])),
            })
    # NB: stream URLs / internal addresses in the API response are deliberately not stored.
    df = pd.DataFrame(rows).sort_values(["cam_id", "line"])
    write_csv_any(df, OUT / "cameras.csv")
    return df


# ---------------------------------------------------------------- counts
def fetch_hour(h_utc: dt.datetime) -> list[dict] | None:
    start = int(h_utc.timestamp() * 1000)
    params = dict(va_ids="[]", group_by="stream", start_date=start, end_date=start + 3_600_000 - 1)
    for attempt in range(4):
        try:
            js = S.get(f"{BASE}/getTrafficReports", params=params, timeout=90).json()
        except Exception as e:  # network / JSON error
            err = str(e)
            polite_sleep(3 * (attempt + 1))
            continue
        if isinstance(js, dict) and js.get("status") == "ok":
            g = js["data"].get("group_by") or {}
            acc: dict[tuple, dict] = defaultdict(lambda: {v: 0 for v in TYPES.values()})
            for _day, cams in (g.items() if isinstance(g, dict) else []):
                for cam, lines in cams.items():
                    for line, types in lines.items():
                        for t, dirs in types.items():
                            for d, n in dirs.items():
                                if d == "total" or not n:
                                    continue
                                acc[(cam, clean(line), d)][TYPES.get(t, f"type{t}")] += int(n)
            h_loc = h_utc.astimezone(TZ)
            return [{"hour_utc": h_utc.strftime("%Y-%m-%dT%H:00Z"),
                     "hour_local": h_loc.strftime("%Y-%m-%d %H:00"),
                     "cam_id": k[0], "line": k[1], "dir": k[2], **v} for k, v in acc.items()]
        err = str(js)[:200]
        polite_sleep(3 * (attempt + 1))
    log(h_utc, "error", err)
    return None


def log(h_utc, status, msg=""):
    p = OUT / "fetch_log.csv"
    row = pd.DataFrame([{"logged_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "hour_utc": h_utc.strftime("%Y-%m-%dT%H:00Z"), "status": status, "msg": msg}])
    old = read_csv_any(p)
    write_csv_any(row if old is None else pd.concat([old, row.astype(str)]), p)


KEYS = ["hour_utc", "cam_id", "line", "dir"]
COUNT_COLS = list(TYPES.values())


def merge_month(path: Path, new_rows: list[dict], fetched_hours: set[str]) -> None:
    """Replace the fetched hours in the month file, but never let a suspiciously small
    re-fetch (< 50 % of what we already hold for that hour) overwrite good data."""
    new = pd.DataFrame(new_rows, columns=KEYS[:1] + ["hour_local"] + KEYS[1:] + COUNT_COLS)
    old = read_csv_any(path)
    if old is not None and len(old):
        for c in COUNT_COLS:
            old[c] = pd.to_numeric(old[c], errors="coerce").fillna(0).astype(int)
        old_tot = old.groupby("hour_utc")[COUNT_COLS].sum().sum(axis=1)
        new_tot = new.groupby("hour_utc")[COUNT_COLS].sum().sum(axis=1) if len(new) else pd.Series(dtype=int)
        keep_old = {h for h in fetched_hours
                    if old_tot.get(h, 0) > 100 and new_tot.get(h, 0) < 0.5 * old_tot.get(h, 0)}
        for h in sorted(keep_old):
            log(dt.datetime.strptime(h, "%Y-%m-%dT%H:00Z"), "kept_previous",
                f"refetch {new_tot.get(h, 0)} < 50% of held {old_tot.get(h, 0)}")
        replace = fetched_hours - keep_old
        old = old[~old["hour_utc"].isin(replace)]
        new = new[new["hour_utc"].isin(replace)]
        df = pd.concat([old, new], ignore_index=True)
    else:
        df = new
    for c in COUNT_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)
    df["cam_id"] = df["cam_id"].astype(int)
    df = df.sort_values(KEYS).reset_index(drop=True)
    df["cam_id"] = df["cam_id"].astype(str)
    write_csv_any(df, path)


def coverage(months: set[str]) -> None:
    rows = []
    for m in sorted(months):
        df = read_csv_any(OUT / "hourly" / f"{m}.csv.gz")
        if df is None or not len(df):
            continue
        for c in COUNT_COLS:
            df[c] = pd.to_numeric(df[c])
        df["date"] = df["hour_local"].str[:10]
        df["tot"] = df[COUNT_COLS].sum(axis=1)
        g = df.groupby("date").agg(hours_with_data=("hour_local", "nunique"),
                                   cams_with_data=("cam_id", "nunique"), total_count=("tot", "sum"))
        rows.append(g.reset_index())
    if rows:
        upsert(OUT / "coverage.csv", pd.concat(rows), ["date"])


def hourly(start: dt.date, end: dt.date, reverse: bool = False) -> None:
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    if reverse:
        days = days[::-1]
    touched: set[str] = set()
    for day in days:
        loc0 = dt.datetime(day.year, day.month, day.day, tzinfo=TZ)
        utc0 = loc0.astimezone(dt.timezone.utc)
        utc1 = (loc0 + dt.timedelta(days=1)).replace(tzinfo=TZ).astimezone(dt.timezone.utc)
        hours = []
        h = utc0
        while h < utc1:
            hours.append(h)
            h += dt.timedelta(hours=1)
        rows, fetched = [], set()
        for h in hours:
            r = fetch_hour(h)
            if r is not None:
                rows += r
                fetched.add(h.strftime("%Y-%m-%dT%H:00Z"))
            polite_sleep(0.25)
        month = day.strftime("%Y-%m")
        merge_month(OUT / "hourly" / f"{month}.csv.gz", rows, fetched)
        touched.add(month)
        print(f"{day}  hours ok {len(fetched)}/{len(hours)}  rows {len(rows)}", flush=True)
    coverage(touched)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("cameras")
    sub.add_parser("coverage")
    h = sub.add_parser("hourly")
    h.add_argument("--start"); h.add_argument("--end")
    h.add_argument("--days-back", type=int)
    h.add_argument("--reverse", action="store_true")
    a = ap.parse_args()
    if a.cmd == "cameras":
        print(cameras().groupby("cam_id").size().shape[0], "cameras")
    elif a.cmd == "coverage":
        coverage({p.name[:7] for p in (OUT / "hourly").glob("*.csv.gz")})
    else:
        today = dt.datetime.now(TZ).date()
        if a.days_back:
            start, end = today - dt.timedelta(days=a.days_back), today - dt.timedelta(days=1)
        else:
            start = dt.date.fromisoformat(a.start)
            end = dt.date.fromisoformat(a.end) if a.end else today - dt.timedelta(days=1)
        hourly(start, end, a.reverse)


if __name__ == "__main__":
    main()
