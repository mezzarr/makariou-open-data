"""Weekly scorecard: reports/YYYY-Www.md (+ chart) and reports/latest.md.

  python analysis/scorecard.py                 # last complete ISO week
  python analysis/scorecard.py --week 2026-W46

Definitions (fixed in config/panel.json and METHOD.md):
  window      Mon-Fri 09:00-16:59 local: the hours private cars are allowed in the trial
  weekend     Sat-Sun 09:00-16:59: same hours, no cars (control)
  evening     Mon-Fri 19:00-21:59: no cars (control; 17-19 is a buffer, not control)
  per day     the sum over those hours, averaged over the days of the week that have data
              (weekday averages leave out public holidays)
  coverage    share of window hours in which the camera reported anything at all
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collect"))
from common import DATA, TZ, load_json  # noqa: E402

REPORTS = ROOT / "reports"
TYPES = ["people", "bike", "car", "motorcycle", "bus", "truck"]
WINDOW_H, EVENING_H = range(9, 17), range(19, 22)
_cal = DATA / "context" / "calendar.csv"
HOLIDAYS = set(pd.to_datetime(pd.read_csv(_cal).date).dt.date) if _cal.exists() else set()


def iso_week_dates(label: str):
    y, w = label.split("-W")
    mon = dt.date.fromisocalendar(int(y), int(w), 1)
    return [mon + dt.timedelta(days=i) for i in range(7)]


def load_sn(months: set[str]) -> pd.DataFrame:
    parts = []
    for m in sorted(months):
        p = DATA / "smartnicosia" / "hourly" / f"{m}.csv.gz"
        if p.exists():
            parts.append(pd.read_csv(p, dtype={"line": str, "dir": str}))
    if not parts:
        return pd.DataFrame(columns=["hour_local", "cam_id", "line"] + TYPES)
    df = pd.concat(parts, ignore_index=True)
    df["ts"] = pd.to_datetime(df["hour_local"])
    df["date"] = df.ts.dt.date
    df["hour"] = df.ts.dt.hour
    df["wd"] = df.ts.dt.weekday
    return df


def months_for(dates):
    return {d.strftime("%Y-%m") for d in dates}


def indicator_day_values(df, ind, dates):
    """Per-day sums for window / weekend / evening, plus window coverage."""
    d = df[(df.cam_id == ind["cam_id"]) & (df.date.isin(dates))]
    cam_hours = set(zip(d.date, d.hour))
    x = d[d.line.isin(ind["lines"])]
    x = x.groupby(["date", "hour", "wd"])[ind["measure"]].sum().reset_index()
    res = {}
    wdays = [t for t in dates if t.weekday() < 5 and t not in HOLIDAYS]  # as downloads/weekly.csv
    wends = [t for t in dates if t.weekday() >= 5]

    def per_day(days, hours):
        vals = []
        for day in days:
            if not any((day, h) in cam_hours for h in hours):
                continue  # camera silent all period that day -> no data, not zero
            vals.append(x[(x.date == day) & (x.hour.isin(hours))][ind["measure"]].sum())
        return (sum(vals) / len(vals)) if vals else None, len(vals)

    res["window"], res["window_days"] = per_day(wdays, WINDOW_H)
    res["weekend"], _ = per_day(wends, WINDOW_H)
    res["evening"], _ = per_day(wdays, EVENING_H)
    exp = len(wdays) * len(WINDOW_H)
    got = sum(1 for day in wdays for h in WINDOW_H if (day, h) in cam_hours)
    res["coverage"] = got / exp if exp else None
    return res


def pct(a, b):
    if a is None or b in (None, 0):
        return "–"
    return f"{(a - b) / b * 100:+.0f}%"


def fmt(v):
    return "no data" if v is None else f"{v:,.0f}"


def camera_section(week_dates, panel):
    prev4 = [d - dt.timedelta(weeks=k) for k in range(1, 5) for d in week_dates]
    ly = iso_week_dates(f"{week_dates[0].isocalendar()[0] - 1}-W{week_dates[0].isocalendar()[1]:02d}") \
        if week_dates[0].isocalendar()[1] <= 52 else []
    df = load_sn(months_for(week_dates + prev4 + ly))
    out = ["| Indicator | Mon–Fri 09–17 per day | vs previous 4 weeks | vs same week last year | Sat–Sun 09–17 per day | Mon–Fri 19–22 per day | Coverage 09–17 |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    group = None
    rows = []
    for ind in panel["camera_indicators"]:
        if ind["group"] != group:
            group = ind["group"]
            out.append(f"| **{group}** | | | | | | |")
        cur = indicator_day_values(df, ind, week_dates)
        p4 = indicator_day_values(df, ind, prev4)
        lyv = indicator_day_values(df, ind, ly) if ly else {"window": None}
        cov = "–" if cur["coverage"] is None else f"{cur['coverage'] * 100:.0f}%"
        flag = " ⚠️" if cur["coverage"] is not None and cur["coverage"] < 0.8 else ""
        out.append(f"| {ind['label']} ({ind['measure']}, cam {ind['cam_id']}) | {fmt(cur['window'])} | "
                   f"{pct(cur['window'], p4['window'])} | {pct(cur['window'], lyv['window'])} | "
                   f"{fmt(cur['weekend'])} | {fmt(cur['evening'])} | {cov}{flag} |")
        rows.append({"week": week_dates[0].strftime("%G-W%V"), "id": ind["id"], **{k: cur[k] for k in ("window", "weekend", "evening", "coverage")}})
    return "\n".join(out), rows


def bus_section(week_dates):
    m = months_for(week_dates)
    parts = [pd.read_csv(p) for p in (DATA / "bus").glob("traversals_*.csv") if p.stem[-7:] in m]
    if not parts:
        return "_No bus traversal data for this week yet (the live poller started on 17 Dec 2026)._"
    t = pd.concat(parts)
    t["ts"] = pd.to_datetime(t.enter_local)
    t = t[t.ts.dt.date.isin(week_dates) & (t.ts.dt.weekday < 5) & (t.ts.dt.hour.isin(WINDOW_H))]
    if not len(t):
        return "_No bus traversals in the Mon–Fri 09–17 window this week._"
    g = t.groupby(["segment", "direction"]).agg(n=("travel_s", "size"), median_s=("travel_s", "median"),
                                                 p85_s=("travel_s", lambda s: s.quantile(.85)),
                                                 median_kmh=("speed_kmh", "median")).reset_index()
    lines = ["| Segment | Direction | Bus traversals | Median time | 85th percentile | Median speed |", "|---|---|---:|---:|---:|---:|"]
    for r in g.itertuples():
        lines.append(f"| {r.segment.replace('_', ' ')} | {r.direction} | {r.n} | {r.median_s:.0f} s | {r.p85_s:.0f} s | {r.median_kmh:.1f} km/h |")
    return "\n".join(lines)


def bt_section(week_dates, panel):
    parts = [pd.read_csv(p) for p in (DATA / "bluetooth").glob("*.csv") if p.stem in months_for(week_dates)]
    if not parts:
        return "_No Bluetooth journey-time data for this week yet (polling started 17 Dec 2026)._"
    b = pd.concat(parts)
    b["ts"] = pd.to_datetime(b.ts_local)
    b = b[b.ts.dt.date.isin(week_dates) & (b.ts.dt.weekday < 5) & b.ts.dt.hour.isin(WINDOW_H) & b.travel_time_s.notna()]
    lines = ["| Route (Bluetooth sensor pair) | Readings | Median journey time | 85th percentile |", "|---|---:|---:|---:|"]
    for pair, label in panel["bluetooth_pairs"].items():
        x = b[b.pair == pair].travel_time_s
        if len(x):
            lines.append(f"| {label} | {len(x)} | {x.median():.0f} s | {x.quantile(.85):.0f} s |")
        else:
            lines.append(f"| {label} | 0 | – | – |")
    return "\n".join(lines)


def aq_section(week_dates):
    parts = [pd.read_csv(p) for p in (DATA / "air_quality").glob("*.csv.gz") if p.name[:7] in months_for(week_dates)]
    if not parts:
        return "_No air-quality data._"
    a = pd.concat(parts)
    a["ts"] = pd.to_datetime(a.datetime_local)
    a = a[a.ts.dt.date.isin(week_dates) & a.pollutant.isin(["NO2", "PM10", "PM2.5"])]
    w = a[(a.ts.dt.weekday < 5) & a.ts.dt.hour.isin(WINDOW_H)]
    lines = ["| Station | Pollutant | Week mean | Mon–Fri 09–17 mean |", "|---|---|---:|---:|"]
    for (st, pol), g in a.groupby(["station", "pollutant"]):
        ww = w[(w.station == st) & (w.pollutant == pol)].value
        lines.append(f"| {st.replace('_', ' ')} | {pol} | {g.value.mean():.1f} µg/m³ | {ww.mean():.1f} µg/m³ |")
    return "\n".join(lines) + "\n\n_The traffic station is ~2 km from Makariou: it tracks the city, not the avenue._"


def weather_section(week_dates):
    parts = [pd.read_csv(p) for p in (DATA / "weather").glob("*.csv") if p.stem in months_for(week_dates)]
    if not parts:
        return "_No weather data._"
    w = pd.concat(parts)
    w["ts"] = pd.to_datetime(w.datetime_local)
    w = w[w.ts.dt.date.isin(week_dates)]
    win = w[w.ts.dt.hour.isin(WINDOW_H)]
    rows = []
    for d in week_dates:
        x = win[win.ts.dt.date == d]
        if len(x):
            rows.append(f"{d:%a %d %b}: {x.temperature_2m.mean():.0f}°C, rain {x.precipitation.sum():.1f} mm")
    return " · ".join(rows) + " _(09–17 local)_"


def waze_bike_section(week_dates):
    out = []
    parts = [pd.read_csv(p) for p in (DATA / "waze").glob("sightings_*.csv") if p.stem[-7:] in months_for(week_dates)]
    if parts:
        w = pd.concat(parts)
        w["ts"] = pd.to_datetime(w.seen_utc).dt.tz_convert(TZ)
        w = w[w.ts.dt.date.isin(week_dates) & (w.dist_km <= 1.0)].drop_duplicates("alert_id")
        if len(w):
            top = w.groupby(["type", "street"]).size().sort_values(ascending=False).head(6)
            out.append("Waze alerts within 1 km (unique): " + " · ".join(f"{t} {s or '?'} ×{n}" for (t, s), n in top.items()))
    parts = [pd.read_csv(p) for p in (DATA / "nextbike").glob("*.csv") if p.stem in months_for(week_dates)]
    if parts:
        b = pd.concat(parts)
        b["ts"] = pd.to_datetime(b.ts_utc).dt.tz_convert(TZ)
        b = b[b.ts.dt.date.isin(week_dates)].sort_values("ts")
        b["moves"] = b.groupby("station_uid").bikes.diff().abs()
        act = b.groupby("name").moves.sum().sort_values(ascending=False).head(5)
        out.append("nextbike activity, sum of bike-count changes (a proxy, not trips): "
                   + " · ".join(f"{n} {v:.0f}" for n, v in act.items()))
    return "\n\n".join(out) or "_No Waze / nextbike data for this week yet (polling started 17 Dec 2026)._"


def context_section(week_dates):
    out = []
    cal = pd.read_csv(DATA / "context" / "calendar.csv", parse_dates=["date"])
    for r in cal[cal.date.dt.date.isin(week_dates)].itertuples():
        out.append(f"- {r.date:%a %d %b}: public holiday, {r.name}")
    notes = pd.read_csv(DATA / "context" / "notes.csv", parse_dates=["date_from", "date_to"])
    for r in notes.itertuples():
        if r.date_from.date() <= week_dates[-1] and r.date_to.date() >= week_dates[0]:
            out.append(f"- {r.date_from:%d %b}–{r.date_to:%d %b}: {r.note} ({r.source})")
    return "\n".join(out) or "- Nothing recorded."


def coverage_section(week_dates):
    df = load_sn(months_for(week_dates))
    df = df[df.date.isin(week_dates)]
    g = df.groupby("date").agg(h=("hour", "nunique"), c=("cam_id", "nunique"))
    days = {d: f"{r.h}h / {r.c} cams" for d, r in g.iterrows()}
    s = "City cameras (hours with any data / cameras reporting): " + " · ".join(
        f"{d:%a} {days.get(d, 'NO DATA')}" for d in week_dates)
    hb = list((DATA / "poller").glob("heartbeat_*.csv"))
    if hb:
        h = pd.concat(pd.read_csv(p) for p in hb)
        h["ts"] = pd.to_datetime(h.ts_utc).dt.tz_convert(TZ)
        h = h[h.ts.dt.date.isin(week_dates)]
        if len(h):
            s += "\n\nLive poller (share of successful polls): " + " · ".join(
                f"{src} {g.ok.mean() * 100:.0f}% of {len(g)}" for src, g in h.groupby("source"))
    return s


def chart(label, panel, history_rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ids = ["N_cars_in_lpr", "N_peds_istorm", "N_bikes_mid", "S_cars_ethnikis"]
    week_dates = iso_week_dates(label)
    weeks = [[d - dt.timedelta(weeks=k) for d in week_dates] for k in range(25, -1, -1)]
    lyweeks = [[d - dt.timedelta(weeks=52) for d in w] for w in weeks]
    df = load_sn(months_for([d for w in weeks + lyweeks for d in w]))
    inds = {i["id"]: i for i in panel["camera_indicators"]}
    BLUE, GREY, INK, INK2 = "#257de0", "#9c9c9c", "#191919", "#666666"
    fig, axes = plt.subplots(2, 2, figsize=(11, 6.4), dpi=130, sharex=True)
    x = [w[0] for w in weeks]
    for ax, iid in zip(axes.flat, ids):
        ind = inds[iid]
        cur = [indicator_day_values(df, ind, w)["window"] for w in weeks]
        ly = [indicator_day_values(df, ind, w)["window"] for w in lyweeks]
        ax.plot(x, ly, color=GREY, lw=2, marker="o", ms=4, label="Same weeks, a year earlier")
        ax.plot(x, cur, color=BLUE, lw=2, marker="o", ms=4, label="This year")
        ax.set_title(f"{ind['label']}", fontsize=10, color=INK, loc="left")
        ax.grid(axis="y", color="#e6e6e6", lw=0.8)
        ax.set_ylim(bottom=0)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=INK2, labelsize=8)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    fig.suptitle(f"Mon–Fri 09–17 per day, week by week, to {label}  ·  source: Smart Nicosia, City of Nicosia",
                 fontsize=10, color=INK2, x=0.01, ha="left")
    h, l = axes.flat[0].get_legend_handles_labels()
    fig.legend(h[::-1], l[::-1], loc="lower center", ncol=2, frameon=False, fontsize=9)
    fig.autofmt_xdate()
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    out = REPORTS / "img" / f"{label}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week")
    ap.add_argument("--no-chart", action="store_true")
    a = ap.parse_args()
    if a.week:
        label = a.week
    else:
        last = dt.datetime.now(TZ).date() - dt.timedelta(days=7)
        y, w, _ = last.isocalendar()
        label = f"{y}-W{w:02d}"
    panel = load_json("panel.json")
    days = iso_week_dates(label)
    cam_md, rows = camera_section(days, panel)
    img = None if a.no_chart else chart(label, panel, rows)
    md = f"""# Makariou weekly scorecard: {label} ({days[0]:%a %d %b} – {days[-1]:%a %d %b %Y})

Trial: private cars northbound on Makariou north, Mon–Fri 09:00–17:00 (start date: {panel['trial']['start_date'] or 'not yet set'}).
How to read: one row = one fixed camera count line. Lines are never added together. "vs" columns compare the Mon–Fri 09–17 figure.
Generated automatically by `analysis/scorecard.py`; method in METHOD.md.

## 1. City camera counts (Smart Nicosia, City of Nicosia)
{cam_md}

{'![chart](img/' + label + '.png)' if img else ''}

## 2. Bus travel times along Makariou (from live bus positions, Mon–Fri 09–17)
{bus_section(days)}

## 3. Car journey times (Public Works Bluetooth sensors, Mon–Fri 09–17)
{bt_section(days, panel)}

## 4. Waze alerts and nextbike
{waze_bike_section(days)}

## 5. Air quality (Department of Labour Inspection)
{aq_section(days)}

## 6. Weather
{weather_section(days)}

## 7. Context this week
{context_section(days)}

## 8. Data coverage
{coverage_section(days)}

---
Sources: Smart Nicosia, City of Nicosia (camera counts) · Cyprus National Access Point / Public Works Department (bus feed, Bluetooth; CC BY 4.0) · Department of Labour Inspection (air quality; CC BY-SA 4.0) · Open-Meteo (weather; CC BY 4.0) · © OpenStreetMap contributors (geometry; ODbL).
"""
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{label}.md").write_text(md, encoding="utf-8")
    (REPORTS / "latest.md").write_text(md.replace("](img/", "](img/"), encoding="utf-8")
    print("wrote", REPORTS / f"{label}.md")


if __name__ == "__main__":
    main()
