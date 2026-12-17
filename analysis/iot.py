"""Daily values from the Smart Nicosia parking-space sensors and air/noise units, in the same long format as
the camera indicators (date, measure, group, period, value, hours), so downloads.py can treat them alike.

Parking occupancy (%): for each sensor, its last reported status (1 = occupied, 0 = free) is held until the
next message, but for at most 6 hours (live sensors re-confirm about every 4 hours; past 6 hours the space
counts as "no data", never as free or occupied). The state is sampled every 5 minutes; a sensor-hour needs at
least 6 of 12 valid samples; a zone-hour is the mean over its sensors with data and needs at least a third of
the zone's sensors. A day's 09-17 value needs at least 6 of the 8 hours.
Check of the 1 = occupied reading (Nov 2026, weekdays): 19% of spaces "1" at 03:00-06:00, about 60% at midday.

Zones (distance from the OSM centreline, config/basemap.json; each sensor goes to its nearer segment):
within 150 m of Makariou north (the trial stretch), 150-300 m from Makariou north, within 300 m of Makariou south.

Noise: hourly values per station; a day's 09-17 value needs at least 6 of the 8 hours; averaged on an energy
basis: 10*log10(mean(10^(L/10))). ONLY FROM 1 MAY 2026: every station's noise level steps in Mar-May 2026
(City Hall flat at 32 dB until March, then 52 dB; Municipal Theatre 35-48 -> 56-62 dB; Agios Antonios 44 -> 58 dB
with a device change; Kyriakou Matsi 62 -> 66 dB), i.e. sensors replaced or recalibrated, so earlier values are
not comparable. NO2 and PM10 from these low-cost units are NOT used: in summer 2025 their NO2 read 46-53 ug/m3
while the reference station (DLI) read 9-14; Kyriakou Matsi NO2 read ~4 for Jun-Oct 2026 (failure); PM10 steps
in May 2026. The raw readings stay in data/smartnicosia/air/ for anyone who wants them.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collect"))
from common import DATA  # noqa: E402

WINDOW_H, EVENING_H = list(range(9, 17)), list(range(19, 22))
HOLD_S, STEP_S = 6 * 3600, 300
PARK_GROUP = "Parking occupancy (Smart Nicosia sensors)"
AIR_GROUP = "Noise near the centre (Smart Nicosia)"
ZONES = {"N150": "Parking occupancy, within 150 m of Makariou north (%)",
         "N300": "Parking occupancy, 150-300 m from Makariou north (%)",
         "S300": "Parking occupancy, within 300 m of Makariou south (%)"}
STATIONS = {"AirQ#201": "Municipal Theatre", "AirQ#202": "City Hall", "AirQ#203": "Kyriakou Matsi",
            "AirQ#205": "Agios Antonios market"}
POLLUTANTS = {"Sound_level": ("Noise", "dB", (20, 130))}
VALID_FROM = "2026-05-01"   # see the docstring: sensor change/recalibration in Mar-May 2026


def _dist_to_line(p, line):
    best = 1e18
    for (x1, y1), (x2, y2) in zip(line[:-1], line[1:]):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy or 1e-9
        t = max(0, min(1, ((p[0] - x1) * dx + (p[1] - y1) * dy) / L2))
        best = min(best, math.hypot(p[0] - (x1 + t * dx), p[1] - (y1 + t * dy)))
    return best


def parking_zones() -> dict[str, str]:
    bm = json.loads((ROOT / "config" / "basemap.json").read_text(encoding="utf-8"))
    lc = json.loads((ROOT / "config" / "locations.json").read_text(encoding="utf-8"))
    north, south = bm["segments"]["makariou_north"], bm["segments"]["makariou_south"]
    zones = {}
    for p in lc.get("parking", []):
        dn, ds = _dist_to_line((p["x"], p["y"]), north), _dist_to_line((p["x"], p["y"]), south)
        if dn <= ds:
            zones[p["id"]] = "N150" if dn <= 150 else ("N300" if dn <= 300 else None)
        else:
            zones[p["id"]] = "S300" if ds <= 300 else None
    return {k: v for k, v in zones.items() if v}


def _period_values(hourly: pd.DataFrame, value_col: str, energy=False) -> pd.DataFrame:
    """hourly: columns ts (local hour), value_col -> rows (date, period, value, hours)."""
    h = hourly.assign(date=hourly.ts.dt.date, hour=hourly.ts.dt.hour)
    out = []
    for name, hours, need in (("window", WINDOW_H, 6), ("evening", EVENING_H, 2)):
        x = h[h.hour.isin(hours) & h[value_col].notna()]
        if energy:
            g = x.assign(e=10 ** (x[value_col] / 10)).groupby("date").agg(v=("e", "mean"), n=("e", "size"))
            g["v"] = 10 * np.log10(g.v)
        else:
            g = x.groupby("date").agg(v=(value_col, "mean"), n=(value_col, "size"))
        g = g[g.n >= need]
        out.append(pd.DataFrame({"date": g.index, "period": name, "value": g.v.values, "hours": g.n.values}))
    return pd.concat(out, ignore_index=True)


_HOURLY = None


def parking_hourly():
    """Hourly occupancy (%) per zone, local time -> (DataFrame indexed by hour, columns N150/N300/S300; members per zone).
    Cached: downloads.py and dashboard.py both use it."""
    global _HOURLY
    if _HOURLY is not None:
        return _HOURLY
    files = sorted((DATA / "smartnicosia" / "parking_events").glob("*.csv.gz"))
    if not files:
        _HOURLY = (pd.DataFrame(), {})
        return _HOURLY
    zones = parking_zones()
    ev = pd.concat([pd.read_csv(f, usecols=["ts_local", "sensor", "status"]) for f in files], ignore_index=True)
    ev = ev[ev.sensor.isin(zones)]
    ev["t"] = (pd.to_datetime(ev.ts_local) - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)
    t0 = (ev.t.min() // 3600) * 3600
    t1 = (ev.t.max() // 3600 + 1) * 3600
    grid = np.arange(t0, t1, STEP_S)
    nh = len(grid) // 12
    grid = grid[: nh * 12]
    sums = {z: np.zeros(nh) for z in ZONES}
    cnts = {z: np.zeros(nh) for z in ZONES}
    members = {z: 0 for z in ZONES}
    for sid, g in ev.sort_values("t").groupby("sensor"):
        z = zones[sid]
        members[z] += 1
        tt, ss = g.t.to_numpy(), g.status.to_numpy(dtype=float)
        idx = np.searchsorted(tt, grid, side="right") - 1
        ok = idx >= 0
        age = np.where(ok, grid - tt[np.clip(idx, 0, None)], np.inf)
        val = np.where(ok & (age <= HOLD_S), ss[np.clip(idx, 0, None)], np.nan).reshape(nh, 12)
        nvalid = np.sum(~np.isnan(val), axis=1)
        with np.errstate(invalid="ignore"):
            hourly = np.where(nvalid >= 6, np.nanmean(np.where(nvalid[:, None] > 0, val, 0), axis=1), np.nan)
        has = ~np.isnan(hourly)
        sums[z][has] += hourly[has]
        cnts[z][has] += 1
    hours = pd.to_datetime(grid[::12], unit="s")
    occ = pd.DataFrame({z: np.where(cnts[z] >= max(1, members[z] / 3), sums[z] / np.maximum(cnts[z], 1) * 100, np.nan)
                        for z in ZONES if members[z]}, index=hours)
    _HOURLY = (occ, members)
    return _HOURLY


def parking_daily() -> pd.DataFrame:
    occ, members = parking_hourly()
    rows = []
    for z, label in ZONES.items():
        if z not in occ:
            continue
        d = _period_values(pd.DataFrame({"ts": occ.index, "occ": occ[z].to_numpy()}), "occ")
        rows.append(d.assign(measure=label, group=PARK_GROUP, sensors=members[z]))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def air_daily() -> pd.DataFrame:
    files = sorted((DATA / "smartnicosia" / "air").glob("*.csv.gz"))
    if not files:
        return pd.DataFrame()
    a = pd.concat([pd.read_csv(f, usecols=["hour_local", "station", "key", "value"]) for f in files], ignore_index=True)
    a["sid"] = a.station.str.extract(r"(AirQ#\d+)", expand=False)
    a = a[a.sid.isin(STATIONS) & a.key.isin(POLLUTANTS) & (a.hour_local >= VALID_FROM)]
    a["ts"] = pd.to_datetime(a.hour_local)
    rows = []
    for (sid, key), g in a.groupby(["sid", "key"]):
        name, unit, (lo, hi) = POLLUTANTS[key]
        g = g[(g.value >= lo) & (g.value <= hi)].groupby("ts").value.mean().reset_index()
        d = _period_values(g, "value", energy=(unit == "dB"))
        rows.append(d.assign(measure=f"{name}, Smart Nicosia {sid} {STATIONS[sid]} ({unit})", group=AIR_GROUP))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


if __name__ == "__main__":
    import time
    t = time.time()
    p = parking_daily()
    print("parking", len(p), f"{time.time() - t:.0f}s")
    print(p[p.period == "window"].groupby("measure").agg(days=("value", "size"), mean=("value", "mean"), first=("date", "min"), sensors=("sensors", "first")))
    a = air_daily()
    print(a[a.period == "window"].groupby("measure").agg(days=("value", "size"), mean=("value", "mean"), first=("date", "min")))
