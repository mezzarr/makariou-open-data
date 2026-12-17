"""Excel-ready summaries for people who don't want to touch code: downloads/*.csv

  python analysis/downloads.py

Writes (UTF-8 with BOM, so Excel opens Greek/µ symbols correctly):
  downloads/daily.csv    one row per day since Aug 2023, one column per measure (09:00-17:00 local)
  downloads/weekly.csv   one row per ISO week x measure: weekday / weekend / evening averages,
                         the same week a year earlier and the % change
Definitions are the scorecard's (analysis/scorecard.py, METHOD.md): window = 09:00-16:59,
evening = 19:00-21:59; a camera silent for a whole period counts as "no data", never as zero.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collect"))
from common import DATA, load_json  # noqa: E402
sys.path.insert(0, str(ROOT / "analysis"))
import iot  # noqa: E402  (Smart Nicosia parking sensors and air/noise units)

OUT = ROOT / "downloads"
WINDOW_H, EVENING_H = list(range(9, 17)), list(range(19, 22))
SEG = {"makariou_north": "Makariou north", "makariou_south": "Makariou south"}


def camera_daily(panel) -> pd.DataFrame:
    """Long table: date, measure, window, evening, window_hours (0-8)."""
    inds = panel["camera_indicators"]
    rows = []
    for p in sorted((DATA / "smartnicosia" / "hourly").glob("*.csv.gz")):
        df = pd.read_csv(p, dtype={"line": str, "dir": str})
        df = df[df.cam_id.isin({i["cam_id"] for i in inds})]
        ts = pd.to_datetime(df.hour_local)
        df = df.assign(date=ts.dt.date, hour=ts.dt.hour)
        present = df[["cam_id", "date", "hour"]].drop_duplicates()
        for ind in inds:
            pr = present[present.cam_id == ind["cam_id"]]
            x = df[(df.cam_id == ind["cam_id"]) & df.line.isin(ind["lines"])]
            for name, hours in (("window", WINDOW_H), ("evening", EVENING_H)):
                ph = pr[pr.hour.isin(hours)].groupby("date").size().rename(f"{name}_hours")
                v = x[x.hour.isin(hours)].groupby("date")[ind["measure"]].sum().rename(name)
                d = pd.concat([ph, v], axis=1)
                d[name] = d[name].fillna(0).where(d[f"{name}_hours"].notna())  # silent all period -> NaN
                d = d.reset_index().rename(columns={"index": "date"})
                d["measure"] = ind["label"]
                d["group"] = ind["group"]
                d["period"] = name
                rows.append(d.rename(columns={name: "value", f"{name}_hours": "hours"}))
    out = pd.concat(rows, ignore_index=True)
    return out


def bus_daily() -> pd.DataFrame:
    parts = [pd.read_csv(p) for p in (DATA / "bus").glob("traversals_*.csv")]
    if not parts:
        return pd.DataFrame()
    t = pd.concat(parts, ignore_index=True)
    ts = pd.to_datetime(t.enter_local)
    t = t[ts.dt.hour.isin(WINDOW_H)].assign(date=ts.dt.date)
    t["measure"] = ("Bus travel time, " + t.segment.map(SEG) + " " + t.direction + " (median s)")
    return t.groupby(["date", "measure"]).travel_s.median().rename("value").reset_index()


def bt_daily(panel) -> pd.DataFrame:
    parts = [pd.read_csv(p) for p in (DATA / "bluetooth").glob("*.csv")]
    if not parts:
        return pd.DataFrame()
    b = pd.concat(parts, ignore_index=True)
    ts = pd.to_datetime(b.ts_local)
    b = b[ts.dt.hour.isin(WINDOW_H) & b.pair.isin(panel["bluetooth_pairs"]) & b.travel_time_s.notna()]
    b = b.assign(date=ts.dt.date)
    b["measure"] = "Car journey time, " + b.pair.map(panel["bluetooth_pairs"]) + " (median s)"
    return b.groupby(["date", "measure"]).travel_time_s.median().rename("value").reset_index()


def env_daily() -> pd.DataFrame:
    rows = []
    parts = [pd.read_csv(p) for p in (DATA / "air_quality").glob("*.csv.gz")]
    if parts:
        a = pd.concat(parts, ignore_index=True)
        ts = pd.to_datetime(a.datetime_local)
        a = a[ts.dt.hour.isin(WINDOW_H) & (a.station == "nicosia_traffic") & a.pollutant.isin(["NO2", "PM10"])]
        a = a.assign(date=ts.dt.date, measure="Air, Nicosia traffic station (2 km away), " + a.pollutant + " (µg/m³)")
        rows.append(a.groupby(["date", "measure"]).value.mean().reset_index())
    parts = [pd.read_csv(p) for p in (DATA / "weather").glob("*.csv")]
    if parts:
        w = pd.concat(parts, ignore_index=True)
        ts = pd.to_datetime(w.datetime_local)
        w = w[ts.dt.hour.isin(WINDOW_H)].assign(date=ts.dt.date)
        g = w.groupby("date")
        rows.append(g.temperature_2m.mean().rename("value").reset_index().assign(measure="Temperature (°C)"))
        rows.append(g.precipitation.sum().rename("value").reset_index().assign(measure="Rain (mm)"))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def write(df: pd.DataFrame, name: str):
    OUT.mkdir(exist_ok=True)
    tmp = OUT / (name + ".tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig", lineterminator="\n")
    tmp.replace(OUT / name)
    print("wrote", OUT / name, len(df), "rows")


def main():
    panel = load_json(ROOT / "config" / "panel.json")
    cam = camera_daily(panel)
    cal = pd.read_csv(DATA / "context" / "calendar.csv", parse_dates=["date"])
    hol = dict(zip(cal.date.dt.date, cal.name))
    notes = pd.read_csv(DATA / "context" / "notes.csv", parse_dates=["date_from", "date_to"]) \
        if (DATA / "context" / "notes.csv").exists() else pd.DataFrame()

    # ---- daily (wide) ----
    win = cam[cam.period == "window"].pivot_table(index="date", columns="measure", values="value", aggfunc="first")
    win = win[[i["label"] for i in panel["camera_indicators"] if i["label"] in win.columns]]
    extra = pd.concat([iot.parking_daily(), iot.air_daily()], ignore_index=True)
    if len(extra):
        extra = extra[["date", "measure", "group", "period", "value", "hours"]]
    other = pd.concat([bus_daily(), bt_daily(panel), env_daily(),
                       extra[extra.period == "window"][["date", "measure", "value"]] if len(extra) else pd.DataFrame()], ignore_index=True)
    if len(other):
        win = win.join(other.pivot_table(index="date", columns="measure", values="value", aggfunc="first"), how="outer")
    cov = cam[cam.period == "window"].groupby("date").hours.mean()
    win.insert(0, "Camera data completeness 09-17 (%)", (cov / len(WINDOW_H) * 100).round(0))
    win = win.sort_index()
    idx = pd.to_datetime(pd.Series(win.index, index=win.index))
    win.insert(0, "Holiday / note", [hol.get(d, "") for d in win.index])
    win.insert(0, "Day type", np.where(idx.dt.weekday >= 5, "weekend",
                                       np.where([d in hol for d in win.index], "holiday", "weekday")))
    win.insert(0, "Weekday", idx.dt.strftime("%a"))
    if len(notes):
        for n in notes.itertuples():
            m = (idx.dt.date >= n.date_from.date()) & (idx.dt.date <= n.date_to.date())
            win.loc[m.values, "Holiday / note"] = (win.loc[m.values, "Holiday / note"] + " " + str(n.note).split(";")[0]).str.strip()
    win.index.name = "Date"
    write(win.round(1).reset_index(), "daily.csv")

    # ---- weekly (long) ----
    if len(extra):
        cam = pd.concat([cam, extra], ignore_index=True)
    db = cam.measure.str.endswith("(dB)")            # decibels are averaged on an energy basis
    cam.loc[db, "value"] = 10 ** (cam.loc[db, "value"] / 10)
    cam["d"] = pd.to_datetime(cam.date)
    cam["week"] = cam.d.dt.strftime("%G-W%V")
    cam["wd"] = cam.d.dt.weekday
    is_hol = cam.date.isin(hol.keys())
    sel = {
        "weekday_09_17": cam[(cam.period == "window") & (cam.wd < 5) & ~is_hol],
        "weekend_09_17": cam[(cam.period == "window") & (cam.wd >= 5)],
        "weekday_19_22": cam[(cam.period == "evening") & (cam.wd < 5) & ~is_hol],
    }
    wk = None
    for k, x in sel.items():
        g = x.groupby(["week", "group", "measure"]).value.agg(["mean", "count"])
        g.columns = [f"{k}_avg_per_day", f"{k}_days_with_data"]
        wk = g if wk is None else wk.join(g, how="outer")
    wk = wk.reset_index()
    dbw = wk.measure.str.endswith("(dB)")
    for k in sel:
        wk.loc[dbw, f"{k}_avg_per_day"] = 10 * np.log10(wk.loc[dbw, f"{k}_avg_per_day"])
    # same ISO week, one year earlier
    prev = wk[["week", "measure", "weekday_09_17_avg_per_day"]].copy()
    prev["week"] = prev.week.map(lambda s: f"{int(s[:4]) + 1}{s[4:]}")
    prev = prev.rename(columns={"weekday_09_17_avg_per_day": "weekday_09_17_same_week_last_year"})
    wk = wk.merge(prev, on=["week", "measure"], how="left")
    wk["change_vs_last_year_pct"] = ((wk.weekday_09_17_avg_per_day / wk.weekday_09_17_same_week_last_year - 1) * 100)
    wk.loc[wk.measure.str.endswith("(dB)"), "change_vs_last_year_pct"] = np.nan   # % change of decibels is meaningless
    order = {i["label"]: n for n, i in enumerate(panel["camera_indicators"])}
    wk = wk.sort_values(["week", "measure"], key=lambda s: s.map(order) if s.name == "measure" else s)
    wk.insert(1, "week_starts", pd.to_datetime(wk.week + "-1", format="%G-W%V-%u").dt.date)
    write(wk.round(1), "weekly.csv")


if __name__ == "__main__":
    main()
