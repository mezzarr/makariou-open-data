"""One-page public dashboard: site/index.html (self-contained, data inlined; deployed to GitHub Pages).

  python analysis/dashboard.py

Everything the project collects, on one page (Greek first, English on a toggle):
  1. headline tiles for the last complete ISO week
  2. camera counts, every panel indicator (cars, buses, bicycles, motorcycles, trucks, pedestrians):
     weekdays 09-17 (car hours in the trial) vs weekends 09-17 (control) vs the same weeks last year
  3. journey times, daily since 17 Dec 2026: buses (from live positions) and cars (Bluetooth)
  4. Waze alerts and nextbike activity, daily
  5. air quality (weekly, same form as the cameras) and weather (weekly)
  6. data completeness (cameras weekly, live recorder daily) and notes / roadworks
Definitions are those of downloads.py / scorecard.py / METHOD.md.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collect"))
from common import DATA, TZ, load_json  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))

SITE = ROOT / "site"
REPO = os.environ.get("GITHUB_REPOSITORY", "mezzarr/makariou-open-data")
WINDOW_H = range(9, 17)
MIN_WEEKDAYS = 3  # a weekday average from fewer days is not shown
WAZE_KM = 1.0

EL = {
    "N_cars_in_lpr": "Αυτοκίνητα που μπαίνουν (κάμερα πινακίδων, i-storm)",
    "N_cars_out_lpr": "Αυτοκίνητα που βγαίνουν (κάμερα πινακίδων, i-storm)",
    "N_cars_police": "Αυτοκίνητα στην είσοδο της πιλοτικής, από Αστυνομία (κάμερα 83, χωρίς δεδομένα από τη διακοπή της 22ας Οκτ. 2026)",
    "N_cars_mid": "Αυτοκίνητα, μέσο του τμήματος (Beer & Beer, και οι δύο κατευθύνσεις)",
    "N_buses_mid": "Λεωφορεία, μέσο του τμήματος (Beer & Beer)",
    "N_bikes_mid": "Ποδήλατα, μέσο του τμήματος (Beer & Beer)",
    "N_motos_mid": "Μοτοσικλέτες, μέσο του τμήματος (Beer & Beer)",
    "N_trucks_mid": "Φορτηγά, μέσο του τμήματος (Beer & Beer)",
    "N_peds_istorm": "Πεζοί, πεζοδρόμιο i-storm (βόρειο άκρο)",
    "N_peds_arnaldas": "Πεζοί, πεζοδρόμιο Arnaldas",
    "N_peds_stasandrou": "Πεζοί, πεζοδρόμιο Στασάνδρου",
    "S_cars_ethnikis": "Αυτοκίνητα, Μακαρίου στην Εθνικής Φρουράς",
    "S_buses_ethnikis": "Λεωφορεία, Μακαρίου στην Εθνικής Φρουράς",
    "K_mnasiadou_turn": "Αυτοκίνητα που στρίβουν στη Μνασιάδου (στάθμευση)",
    "K_stasik_cars": "Αυτοκίνητα, Στασικράτους × Μνασιάδου",
    "K_stasik_peds": "Πεζοί, Στασικράτους × Μνασιάδου",
    "K_evagorou_cars": "Αυτοκίνητα, Ευαγόρου στη διασταύρωση με Μακαρίου",
    "K_spyrou_cars": "Αυτοκίνητα, Σπύρου Κυπριανού (κάμερα Στασικράτους)",
    "C_ledras_peds": "Πεζοί, Λήδρας στην Πλατεία Ελευθερίας",
    "C_onasagorou_peds": "Πεζοί, Ονασαγόρου",
    "C_matsi_cars": "Αυτοκίνητα, Κυριάκου Μάτση (Junior, και οι δύο κατευθύνσεις)",
}
GROUP_EL = {
    "Makariou north (trial stretch)": "Μακαρίου βόρεια (το τμήμα της πιλοτικής)",
    "Makariou south": "Μακαρίου νότια",
    "Knock-on streets": "Γειτονικοί δρόμοι",
    "Controls (away from the trial)": "Σημεία ελέγχου (μακριά από την πιλοτική)",
}
BT_EL = {
    "1012->7098": "Μακαρίου νότια, προς βορρά (Λεμεσού/Κέννεντυ → Λυκαβηττού)",
    "7098->1012": "Μακαρίου νότια, προς νότο (Λυκαβηττού → Λεμεσού/Κέννεντυ)",
    "7098->7099": "Λυκαβηττού → Γρίβα Διγενή ΙΙ (προς δυσμάς)",
    "7099->7098": "Γρίβα Διγενή ΙΙ → Λυκαβηττού (προς ανατολάς)",
    "1014->1011": "Μακαρίου/Ευαγόρου → Γρίβα/Σεβέρη",
    "1014->1003": "Μακαρίου/Ευαγόρου → Νίκης/Γρίβα/Δ. Ακρίτα",
}
SEG = {("makariou_north", "NB"): ("Μακαρίου βόρεια (τμήμα πιλοτικής), προς βορρά", "Makariou north (trial stretch), northbound"),
       ("makariou_north", "SB"): ("Μακαρίου βόρεια (τμήμα πιλοτικής), προς νότο", "Makariou north (trial stretch), southbound"),
       ("makariou_south", "NB"): ("Μακαρίου νότια, προς βορρά", "Makariou south, northbound"),
       ("makariou_south", "SB"): ("Μακαρίου νότια, προς νότο", "Makariou south, southbound")}
AQ = [("nicosia_traffic", "NO2", "Διοξείδιο του αζώτου (NO₂), σταθμός κυκλοφορίας Λευκωσίας", "Nitrogen dioxide (NO₂), Nicosia traffic station"),
      ("nicosia_traffic", "PM10", "Σωματίδια PM10, σταθμός κυκλοφορίας", "Particles PM10, Nicosia traffic station"),
      ("nicosia_traffic", "PM2.5", "Σωματίδια PM2.5, σταθμός κυκλοφορίας", "Particles PM2.5, Nicosia traffic station"),
      ("nicosia_residential", "NO2", "NO₂, οικιστικός σταθμός Λευκωσίας (υπόβαθρο)", "NO₂, Nicosia residential station (background)")]
WAZE_CAT = {"JAM": "jam", "ROAD_CLOSED": "closed"}  # everything else -> "other"
SEG_LEN: dict = {}
TILES = ["N_cars_in_lpr", "N_buses_mid", "N_bikes_mid", "N_peds_istorm"]


def week_label(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def read_all(pattern: str, folder: str) -> pd.DataFrame:
    parts = [pd.read_csv(p) for p in sorted((DATA / folder).glob(pattern))]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def rnd(v, k=1):
    return None if v is None or pd.isna(v) else round(float(v), k)


def main():
    panel = load_json(ROOT / "config" / "panel.json")
    corridor = load_json(ROOT / "config" / "corridor.json")
    global SEG_LEN
    SEG_LEN = {k: v.get("length_m") for k, v in corridor.get("segments", {}).items()}
    cal = pd.read_csv(DATA / "context" / "calendar.csv", parse_dates=["date"])
    hol = set(cal.date.dt.date)
    now = dt.datetime.now(TZ)
    today = now.date()
    last_sunday = today - dt.timedelta(days=today.weekday() + 1)
    last_week = week_label(last_sunday)

    # ---------------- weekly axis ----------------
    wk = pd.read_csv(ROOT / "downloads" / "weekly.csv", encoding="utf-8-sig")
    first = pd.to_datetime(wk.week_starts).min().date()
    weeks, d = [], first
    while d <= last_sunday:
        weeks.append({"w": week_label(d), "start": d.isoformat()})
        d += dt.timedelta(days=7)
    widx = {w["w"]: i for i, w in enumerate(weeks)}
    nw = len(weeks)

    def wseries(pairs):
        out = [None] * nw
        for w, v in pairs:
            if w in widx and v is not None and not pd.isna(v):
                out[widx[w]] = rnd(v)
        return out

    # camera indicators
    groups = []
    for ind in panel["camera_indicators"]:
        x = wk[wk.measure == ind["label"]]
        ok_wd = x.weekday_09_17_days_with_data >= MIN_WEEKDAYS
        ok_ev = x.weekday_19_22_days_with_data >= MIN_WEEKDAYS
        m = {"id": ind["id"], "cam": ind["cam_id"], "type": ind["measure"], "lines": ind["lines"],
             "el": EL.get(ind["id"], ind["label"]), "en": ind["label"],
             "wd": wseries(zip(x.week[ok_wd], x.weekday_09_17_avg_per_day[ok_wd])),
             "we": wseries(zip(x.week, x.weekend_09_17_avg_per_day)),
             "ev": wseries(zip(x.week[ok_ev], x.weekday_19_22_avg_per_day[ok_ev])),
             "days": [None] * nw}
        for r in x.itertuples():
            if r.week in widx and not pd.isna(r.weekday_09_17_days_with_data):
                m["days"][widx[r.week]] = int(r.weekday_09_17_days_with_data)
        g = next((g for g in groups if g["en"] == ind["group"]), None)
        if g is None:
            g = {"en": ind["group"], "el": GROUP_EL.get(ind["group"], ind["group"]), "measures": []}
            groups.append(g)
        g["measures"].append(m)

    # air quality, weekly: weekday 09-17 (no holidays) vs weekend 09-17
    air = []
    a = read_all("*.csv.gz", "air_quality")
    if len(a):
        ts = pd.to_datetime(a.datetime_local)
        a = a.assign(week=ts.dt.strftime("%G-W%V"), wd=ts.dt.weekday, h=ts.dt.hour, date=ts.dt.date)
        a = a[a.h.isin(WINDOW_H)]
        for st, pol, el_, en in AQ:
            x = a[(a.station == st) & (a.pollutant == pol)]
            wdm = x[(x.wd < 5) & ~x.date.isin(hol)].groupby("week").value.mean()
            wem = x[x.wd >= 5].groupby("week").value.mean()
            air.append({"el": el_, "en": en, "unit": "µg/m³", "station": st, "pollutant": pol,
                        "wd": wseries(wdm.items()), "we": wseries(wem.items())})

    # parking occupancy and noise (Smart Nicosia sensors), from downloads/weekly.csv (see analysis/iot.py)
    PARK_EL = {"within 150 m of Makariou north": ("Έως 150 μ. από τη Μακαρίου βόρεια (το τμήμα της πιλοτικής)", "N150"),
               "150-300 m from Makariou north": ("150–300 μ. από τη Μακαρίου βόρεια", "N300"),
               "within 300 m of Makariou south": ("Έως 300 μ. από τη Μακαρίου νότια", "S300")}
    NOISE_EL = {"AirQ#201": "Δημοτικό Θέατρο", "AirQ#202": "Δημαρχείο (εντός τειχών)", "AirQ#203": "Κυριάκου Μάτση", "AirQ#205": "Αγορά Αγίου Αντωνίου"}
    import iot as _iot  # noqa: E402
    zones = _iot.parking_zones()
    nz = {}
    for z in zones.values():
        nz[z] = nz.get(z, 0) + 1

    def wk_series(measure):
        x = wk[wk.measure == measure]
        ok = x.weekday_09_17_days_with_data >= MIN_WEEKDAYS
        days = [None] * nw
        for r in x.itertuples():
            if r.week in widx and not pd.isna(r.weekday_09_17_days_with_data):
                days[widx[r.week]] = int(r.weekday_09_17_days_with_data)
        return {"wd": wseries(zip(x.week[ok], x.weekday_09_17_avg_per_day[ok])), "we": wseries(zip(x.week, x.weekend_09_17_avg_per_day)),
                "ev": wseries(zip(x.week, x.weekday_19_22_avg_per_day)), "days": days}
    parking = []
    for key, (el_, z) in PARK_EL.items():
        m = f"Parking occupancy, {key} (%)"
        if (wk.measure == m).any():
            parking.append(dict(wk_series(m), el=el_, en=key[0].upper() + key[1:], sensors=nz.get(z, 0)))
    # hourly profile (Mon-Fri excl. holidays / Saturday / Sunday), complete days only, for three periods
    park_profile = {}
    occ, _ = _iot.parking_hourly()
    if len(occ):
        p_today = pd.Timestamp(dt.datetime.now(TZ).date())
        occ = occ[occ.index < p_today]
        end = p_today - pd.Timedelta(days=1)
        periods = {"w8": (p_today - pd.Timedelta(weeks=8), p_today), "p8": (p_today - pd.Timedelta(weeks=16), p_today - pd.Timedelta(weeks=8)),
                   "w8ly": (p_today - pd.Timedelta(weeks=60), p_today - pd.Timedelta(weeks=52))}
        dts = pd.Series(occ.index.date, index=occ.index)
        kind = np.where(occ.index.dayofweek == 5, "sat", np.where(occ.index.dayofweek == 6, "sun",
                        np.where(dts.isin(hol).to_numpy(), "hol", "wd")))
        for pk, (a, b) in periods.items():
            sel = (occ.index >= a) & (occ.index < b)
            prof = {}
            for z in occ.columns:
                prof[z] = {}
                for kd in ("wd", "sat", "sun"):
                    x = occ.loc[sel & (kind == kd), z]
                    g = x.groupby(x.index.hour).agg(["mean", "count"])
                    prof[z][kd] = [None if (h not in g.index or g.loc[h, "count"] < 3) else round(float(g.loc[h, "mean"]), 1) for h in range(24)]
            park_profile[pk] = {"from": str(a.date()), "to": str((b - pd.Timedelta(days=1)).date()), "zones": prof}
    zone_name = {z: (el_, key[0].upper() + key[1:]) for key, (el_, z) in PARK_EL.items()}
    park_profile = {"periods": park_profile, "zones": [{"z": z, "el": zone_name[z][0], "en": zone_name[z][1], "sensors": nz.get(z, 0)} for z in ("N150", "N300", "S300") if z in nz]}

    noise = []
    for m in sorted(wk.measure[wk.measure.str.startswith("Noise, Smart Nicosia")].unique()):
        sid = m.split()[3]
        noise.append(dict(wk_series(m), el=NOISE_EL.get(sid, sid), en=m.split(sid)[1].replace("(dB)", "").strip(), station=sid))

    # weather, weekly
    weather = {}
    w = read_all("*.csv", "weather")
    if len(w):
        ts = pd.to_datetime(w.datetime_local)
        w = w.assign(week=ts.dt.strftime("%G-W%V"), h=ts.dt.hour)
        weather["temp"] = wseries(w[w.h.isin(WINDOW_H)].groupby("week").temperature_2m.mean().items())
        weather["rain"] = wseries(w.groupby("week").precipitation.sum().items())

    # camera completeness, weekly (weekdays 09-17)
    comp = [None] * nw
    dd = pd.read_csv(ROOT / "downloads" / "daily.csv", encoding="utf-8-sig")
    col = "Camera data completeness 09-17 (%)"
    if col in dd:
        dts = pd.to_datetime(dd.Date)
        x = dd[(dts.dt.weekday < 5)].assign(week=dts.dt.strftime("%G-W%V"))
        comp = wseries(x.groupby("week")[col].mean().items())

    # ---------------- daily axis (live sources) ----------------
    hb = read_all("heartbeat_*.csv", "poller")
    days, live = [], {}
    if len(hb):
        hb["t"] = pd.to_datetime(hb.ts_utc, utc=True).dt.tz_convert(TZ)
        hb["date"] = hb.t.dt.date
        d0 = hb.date.min()
        days = [(d0 + dt.timedelta(days=i)) for i in range((today - d0).days + 1)]
    didx = {d: i for i, d in enumerate(days)}
    nd = len(days)

    def dseries(pairs, k=1):
        out = [None] * nd
        for d_, v in pairs:
            if d_ in didx and v is not None and not pd.isna(v):
                out[didx[d_]] = rnd(v, k)
        return out

    def polled(source):
        """days on which this source was polled successfully (so zero means zero)."""
        return set(hb[(hb.source == source) & (hb.ok == 1)].date) if len(hb) else set()

    times = []
    t = read_all("traversals_*.csv", "bus")
    if len(t):
        ts = pd.to_datetime(t.enter_local)
        t = t[ts.dt.hour.isin(WINDOW_H)].assign(date=ts[ts.dt.hour.isin(WINDOW_H)].dt.date)
        for (seg, dr), lab in SEG.items():
            x = t[(t.segment == seg) & (t.direction == dr)].groupby("date").travel_s.agg(["median", "size"])
            times.append({"kind": "bus", "el": lab[0], "en": lab[1], "seg": seg, "dir": dr, "len_m": SEG_LEN.get(seg),
                          "v": dseries(x["median"].items(), 0), "n": dseries(x["size"].items(), 0)})
    b = read_all("*.csv", "bluetooth")
    if len(b):
        b = b[b.travel_time_s.notna()]
        ts = pd.to_datetime(b.ts_local)
        b = b[ts.dt.hour.isin(WINDOW_H)].assign(date=ts[ts.dt.hour.isin(WINDOW_H)].dt.date)
        for pair, lab in panel["bluetooth_pairs"].items():
            x = b[b.pair == pair].groupby("date").travel_time_s.agg(["median", "size"])
            times.append({"kind": "bt", "el": BT_EL.get(pair, lab), "en": lab, "pair": pair,
                          "v": dseries(x["median"].items(), 0), "n": dseries(x["size"].items(), 0)})

    waze = {}
    z = read_all("sightings_*.csv", "waze")
    if len(z):
        z = z[z.dist_km <= WAZE_KM]
        z["date"] = pd.to_datetime(z.seen_utc, utc=True).dt.tz_convert(TZ).dt.date
        z["cat"] = z.type.map(WAZE_CAT).fillna("other")
        z = z.drop_duplicates(["date", "alert_id"])
        ok = polled("waze")
        for cat in ("jam", "closed", "other"):
            cnt = z[z.cat == cat].groupby("date").size()
            waze[cat] = [(int(cnt.get(d_, 0)) if d_ in ok else None) for d_ in days]
        top = z.groupby(["street"]).size().sort_values(ascending=False).head(8)
        waze["streets"] = [[s if isinstance(s, str) and s else "?", int(n)] for s, n in top.items()]

    bike = {}
    k = read_all("*.csv", "nextbike")
    if len(k):
        k["t"] = pd.to_datetime(k.ts_utc, utc=True).dt.tz_convert(TZ)
        k["date"] = k.t.dt.date
        k = k.sort_values("t")
        k["moves"] = k.groupby(["station_uid", "date"]).bikes.diff().abs()
        per_day = k.groupby("date").moves.sum()
        ok = polled("nextbike")
        bike["moves"] = [(int(per_day.get(d_, 0)) if d_ in ok else None) for d_ in days]
        last = k[k.t == k.t.max()]
        bike["now"] = int(last.bikes_available.sum()) if "bikes_available" in last else None
        bike["stations"] = int(k.station_uid.nunique())

    rec = [None] * nd
    if len(hb):
        x = hb[(hb.source == "bus") & (hb.ok == 1)]
        hrs = x.groupby("date").t.apply(lambda s: s.dt.hour.nunique())
        rec = dseries(hrs.items(), 0)

    # live tiles: last 7 days, weekdays 09-17
    since = today - dt.timedelta(days=7)
    live_tiles = []
    if len(t):
        x = t[(t.segment == "makariou_north") & (t.date >= since) & t.date.map(lambda d_: d_.weekday() < 5 and d_ not in hol)]
        live_tiles.append({"el": "Λεωφορεία: χρόνος διέλευσης Μακαρίου βόρεια (και οι δύο κατευθύνσεις)", "en": "Buses: time to cross Makariou north (both directions)",
                           "v": rnd(x.travel_s.median(), 0) if len(x) else None, "n": int(len(x)), "unit": "s"})
    if len(b):
        x = b[(b.pair == "1012->7098") & (b.date >= since) & b.date.map(lambda d_: d_.weekday() < 5 and d_ not in hol)]
        live_tiles.append({"el": "Αυτοκίνητα: χρόνος διαδρομής Μακαρίου νότια, προς βορρά", "en": "Cars: journey time Makariou south, northbound",
                           "v": rnd(x.travel_time_s.median(), 0) if len(x) else None, "n": int(len(x)), "unit": "s"})

    notes = []
    p = DATA / "context" / "notes.csv"
    if p.exists():
        for r in pd.read_csv(p).itertuples():
            notes.append({"from": r.date_from, "to": r.date_to, "type": r.type, "text": str(r.note), "src": str(r.source),
                          "text_el": str(getattr(r, "note_el", "") or "") if isinstance(getattr(r, "note_el", ""), str) else ""})
    gaps = [n for n in notes if n["type"] == "data_gap"]
    p = DATA / "context" / "roadworks.csv"
    roadworks = []
    if p.exists():
        for r in pd.read_csv(p).itertuples():
            roadworks.append({"start": str(r.start)[:10], "end": str(r.end)[:10],
                              "type": str(r.type).split(":")[-1], "km": rnd(r.dist_km, 1)})

    # ---------------- sources on standby (exist, but publish nothing usable yet) ----------------
    standby = []
    hourly = sorted((DATA / "smartnicosia" / "hourly").glob("*.csv.gz"), reverse=True)
    def cam_span(cam):
        first = last = None
        for f in hourly:
            x = pd.read_csv(f, usecols=["hour_local", "cam_id", "people", "bike", "car", "motorcycle", "bus", "truck"])
            x = x[(x.cam_id == cam) & (x[["people", "bike", "car", "motorcycle", "bus", "truck"]].sum(axis=1) > 0)]
            if len(x):
                last = last or str(x.hour_local.max())[:10]
                first = str(x.hour_local.min())[:10]
            elif last:
                break
        return first, last
    f83, l83 = cam_span(83)
    standby.append({"id": "cam83", "status": "active" if l83 and l83 >= (today - dt.timedelta(days=2)).isoformat() else "waiting",
                    "last": l83, "checked": today.isoformat()})
    f121, l121 = cam_span(121)
    standby.append({"id": "cam121", "status": "active" if l121 else "waiting", "first": f121, "last": l121, "checked": today.isoformat()})
    p = DATA / "context" / "watch.csv"
    if p.exists():
        wt = pd.read_csv(p).sort_values("date").groupby("item").tail(1)
        for item, sid in [("detector_makariou_1011", "detector"), ("bt_pair_7098_1014", "btpair"), ("parking_availability_feed", "parking")]:
            r = wt[wt.item == item]
            if len(r):
                st = r.status.iloc[0]
                standby.append({"id": sid, "status": "active" if st == "publishing" else ("broken" if st in ("broken_link", "error") else "waiting"),
                                "checked": str(r.date.iloc[0]), "detail": str(r.detail.iloc[0])})

    # ---------------- map: where each number is measured (config/basemap.json, config/locations.json) ----------------
    mapd = None
    if (ROOT / "config" / "basemap.json").exists() and (ROOT / "config" / "locations.json").exists():
        bm = load_json(ROOT / "config" / "basemap.json")
        lc = load_json(ROOT / "config" / "locations.json")
        uses = {}
        for ind in panel["camera_indicators"]:
            uses.setdefault(ind["cam_id"], []).append({"el": EL.get(ind["id"], ind["label"]), "en": ind["label"]})
        for c in lc["cameras"]:
            c["uses"] = uses.get(c["cams"][0], [])
        dv = DATA / "smartnicosia" / "devices.csv"
        st = pd.read_csv(dv).set_index("device_name").station.to_dict() if dv.exists() else {}
        for a_ in lc.get("smartsense", []):
            a_["station"] = str(st.get(a_["id"], "") or "")
        # one marker per station: a station that changed device keeps the device that reported most recently
        airf = sorted((DATA / "smartnicosia" / "air").glob("*.csv.gz"))
        live_dev = set(pd.read_csv(airf[-1], usecols=["device"]).device) if airf else set()
        best = {}
        for a_ in lc.get("smartsense", []):
            k_ = a_["station"] or a_["id"]
            if k_ not in best or (a_["id"] in live_dev and best[k_]["id"] not in live_dev):
                best[k_] = a_
        lc["smartsense"] = list(best.values())
        sb = {x["id"]: x["status"] for x in standby}
        mapd = {"roads": bm["roads"], "walls": bm["walls"], "labels": bm["labels"], "segs": bm["segments"], "loc": lc,
                "standby": {"cam83": sb.get("cam83"), "detector": sb.get("detector")}}

    data = {"generated": now.strftime("%Y-%m-%d %H:%M"), "last_week": last_week, "today": today.isoformat(),
            "trial_start": panel.get("trial", {}).get("start_date"), "repo": REPO,
            "holidays": sorted(d_.isoformat() for d_ in hol if d_ >= first),
            "weeks": weeks, "groups": groups, "air": air, "parking": parking, "park_profile": park_profile, "noise": noise, "weather": weather, "comp": comp,
            "days": [d_.isoformat() for d_ in days], "times": times, "waze": waze, "bike": bike, "rec": rec,
            "live_tiles": live_tiles, "centre": [35.16456, 33.36394], "waze_km": WAZE_KM, "notes": notes, "gaps": gaps, "roadworks": roadworks, "tiles": TILES, "standby": standby, "map": mapd}
    SITE.mkdir(exist_ok=True)
    html = TEMPLATE.replace("/*DATA*/", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    (SITE / "index.html").write_text(html, encoding="utf-8")
    print("wrote", SITE / "index.html", f"{len(html) / 1024:.0f} KB:", nw, "weeks, last", last_week, "·", nd, "live days")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="el">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Λεωφόρος Μακαρίου: ανοικτά δεδομένα · Makariou open data</title>
<meta name="description" content="Ανεξάρτητα ανοικτά δεδομένα για την πιλοτική επαναλειτουργία της Λεωφόρου Μακαρίου, εβδομάδα με εβδομάδα.">
<style>
:root{color-scheme:light;
 --page:#f9f9f9;--surface:#ffffff;--ink:#191919;--ink2:#666666;--grid:#e7e7e7;--axis:#c2c2c2;
 --s1:#257de0;--s2:#f47230;--s3:#00b894;--ly:#9c9c9c;--gap:#f1f1f1;--ring:rgba(11,11,11,.10);--tip:#ffffff;}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;
 --page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;
 --s1:#338ced;--s2:#e76624;--s3:#00a888;--ly:#7a7a7a;--gap:#232323;--ring:rgba(255,255,255,.10);--tip:#232323;}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:16px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
h1{font-size:22px;margin:0 0 4px;font-weight:650}
h2{font-size:19px;margin:30px 0 4px;font-weight:650}
h3.group{font-size:15px;margin:20px 0 8px;font-weight:650;color:var(--ink2)}
.sub{color:var(--ink2);margin:0 0 10px;font-size:14px}
.status{margin:14px 0 0;padding:10px 12px;border-radius:8px;background:var(--surface);box-shadow:0 0 0 1px var(--ring)}
nav{display:flex;gap:6px;flex-wrap:wrap;margin-top:12px}
nav a{display:inline-flex;align-items:center;gap:6px;font-size:13.5px;padding:7px 12px;border-radius:999px;background:var(--acc,var(--ink2));color:var(--acc-ink,#fff);text-decoration:none;font-weight:600}
nav a:hover,nav a:focus-visible{filter:brightness(1.12);outline:none}
/* section identity: solid accent on tabs and section titles, a tint behind each section.
   Chart colours (blue / orange / grey) stay the same everywhere. */
:root{--acc-ink:#ffffff}
[data-sec=counts]{--acc:#5b3fd6;--tint:#e9e3fb}
[data-sec=times]{--acc:#a3326b;--tint:#f7e0eb}
[data-sec=live]{--acc:#8a5a00;--tint:#faeac4}
[data-sec=air]{--acc:#0d7064;--tint:#d6efe9}
[data-sec=weather]{--acc:#3f5a70;--tint:#dfe8ef}
[data-sec=quality]{--acc:#6e5c44;--tint:#ede4d6}
[data-sec=parking]{--acc:#24508f;--tint:#e2ebf7}
[data-sec=notes],[data-sec=dl],[data-sec=src],[data-sec=map]{--acc:#555555;--tint:#e8e8e8}
@media (prefers-color-scheme:dark){
:root{--acc-ink:#111111}
[data-sec=counts]{--acc:#a495f2;--tint:#251d42}
[data-sec=times]{--acc:#e889b4;--tint:#3b1f2f}
[data-sec=live]{--acc:#e3ad48;--tint:#372a10}
[data-sec=air]{--acc:#4cc9b4;--tint:#14352d}
[data-sec=weather]{--acc:#a9bdd0;--tint:#1f2b36}
[data-sec=quality]{--acc:#cdbda5;--tint:#30291f}
[data-sec=parking]{--acc:#8fb3ea;--tint:#18222f}
[data-sec=notes],[data-sec=dl],[data-sec=src],[data-sec=map]{--acc:#b0b0b0;--tint:#2a2a2a}}
.sec{background:var(--tint);border-radius:16px;padding:0 14px 16px;margin-top:26px;scroll-margin-top:60px;overflow:hidden}
.sec>h2{display:flex;align-items:center;gap:10px;margin:0 -14px 12px;padding:12px 16px;background:var(--acc);color:var(--acc-ink);font-size:19px}
.ico{font-size:20px;line-height:1}
.sec .card{border-top:4px solid var(--acc)}
.sec h3.group{color:var(--acc)}
.sec .sub{color:var(--ink)}
.tile[data-sec]{border-top:4px solid var(--acc)}
.card.wide{grid-column:1/-1}
#map{margin-top:4px}
.mapbar{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;justify-content:space-between;margin:2px 0 8px}
.maplg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;color:var(--ink2)}
.maplg span{display:inline-flex;align-items:center;gap:5px}
.mapwrap{position:relative;max-width:980px;margin:0 auto}
.mapwrap svg{display:block;width:100%;height:auto;background:var(--surface);border-radius:8px;touch-action:manipulation;overflow:hidden;border:1px solid var(--ring)}
.maplg svg{width:auto;height:auto;flex:none;overflow:visible;display:inline-block}
.maplg span{white-space:nowrap}
.mapwrap .mk{cursor:pointer;outline:none}
.mapwrap .mk:focus-visible .hit{stroke:var(--ink);stroke-width:2}
.mapnote{font-size:12px;color:var(--ink2);margin:8px 2px 4px}
:root{--road0:#c9c9c9;--road1:#d9d9d9;--road2:#e9e9e9;--wall:#e6dcc8;--seg:#1b1b1b;--seg2:#8c8c8c}
@media (prefers-color-scheme:dark){:root{--road0:#4a4a4a;--road1:#3a3a3a;--road2:#2c2c2c;--wall:#3d3628;--seg:#f2f2f2;--seg2:#8a8a8a}}
.stat{display:flex;gap:22px;flex-wrap:wrap;padding:10px 0 4px}
.stat .v{font-size:26px;font-weight:600;font-variant-numeric:tabular-nums}
.stat .u{font-size:13px;color:var(--ink2);font-weight:400}
.stat .k{font-size:12px;color:var(--ink2)}
.soon{font-size:12.5px;color:var(--ink2);background:var(--page);border-radius:8px;padding:8px 10px;margin:8px 0 6px}
.src{font-size:12.5px;color:var(--ink2);margin:-4px 0 12px;line-height:1.6}
.src a,#srcTable a,.card .meta a{color:var(--acc);text-decoration:underline;text-underline-offset:2px}
.src b{color:var(--ink);font-weight:600}
#srcTable td{vertical-align:top;white-space:normal;text-align:left;font-size:12.5px}
#srcTable th{text-align:left}
.tile[data-sec] .l::before{content:attr(data-ico) " "}
.langs button,.range button{font:inherit;font-size:13px;padding:5px 10px;border:0;border-radius:6px;background:transparent;color:var(--ink2);cursor:pointer}
.langs,.range{display:inline-flex;gap:2px;padding:2px;border-radius:8px;background:var(--surface);box-shadow:0 0 0 1px var(--ring)}
.langs button[aria-pressed=true],.range button[aria-pressed=true]{background:var(--page);color:var(--ink);font-weight:600}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-top:10px}
.tile{background:var(--surface);border-radius:10px;padding:12px;box-shadow:0 0 0 1px var(--ring)}
.tile .l{font-size:13px;color:var(--ink2);min-height:2.6em}
.tile .v{font-size:28px;font-weight:600;margin-top:4px}
.tile .u{font-size:13px;color:var(--ink2);font-weight:400}
.tile .d{font-size:13px;color:var(--ink2);margin-top:2px}
.how{background:var(--surface);border-radius:10px;padding:12px 14px;box-shadow:0 0 0 1px var(--ring);margin-top:14px}
.how p{margin:4px 0}
.controls{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-top:18px;position:sticky;top:0;background:var(--page);padding:8px 0;z-index:5}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:13px;color:var(--ink2)}
.key{display:inline-block;width:16px;height:0;border-top:2px solid;vertical-align:middle;margin-right:6px}
.grid{display:grid;grid-template-columns:1fr;gap:10px}
@media (min-width:760px){.grid{grid-template-columns:1fr 1fr}}
.card{background:var(--surface);border-radius:10px;padding:12px 12px 6px;box-shadow:0 0 0 1px var(--ring);position:relative;min-width:0}
.card h4{font-size:14px;font-weight:600;margin:0}
.card .meta{font-size:12px;color:var(--ink2);margin:2px 0 4px}
.card .now{font-size:13px;color:var(--ink2);margin:0 0 2px}
.card .now b{color:var(--ink);font-size:15px}
.card .legend{font-size:12px;gap:10px;margin:2px 0 2px}
svg{display:block;width:100%;overflow:visible;touch-action:pan-y}
svg:focus{outline:2px solid var(--s1);outline-offset:2px;border-radius:4px}
.tick{font-size:11px;fill:var(--ink2);font-variant-numeric:tabular-nums}
.tip{position:absolute;pointer-events:none;background:var(--tip);color:var(--ink);border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 2px 10px rgba(0,0,0,.18),0 0 0 1px var(--ring);display:none;z-index:4;min-width:170px}
.tip .t{color:var(--ink2);margin-bottom:4px}
.tip .r{display:flex;align-items:center;gap:6px;white-space:nowrap}
.tip .r b{font-variant-numeric:tabular-nums;min-width:3.5em;text-align:right}
details{margin:4px 0 6px;font-size:12px;color:var(--ink2)}
summary{cursor:pointer}
table{border-collapse:collapse;width:100%;margin-top:6px;font-variant-numeric:tabular-nums}
th,td{padding:3px 6px;text-align:right;border-bottom:1px solid var(--grid);white-space:nowrap}
th:first-child,td:first-child{text-align:left}
td.txt{text-align:left;white-space:normal}
.tablewrap{max-height:260px;overflow:auto}
.sbt td,.sbt th{white-space:normal;text-align:left;vertical-align:top;font-size:13px;padding:6px}
.sbt td:last-child,.sbt th:last-child{white-space:nowrap}
.empty{color:var(--ink2);font-size:13px;padding:10px 0}
.list{background:var(--surface);border-radius:10px;padding:6px 12px;box-shadow:0 0 0 1px var(--ring);font-size:14px}
.list p{margin:8px 0}
.list .when{color:var(--ink2);font-size:12px;display:block}
.dl{display:flex;gap:8px;flex-wrap:wrap}
.dl a{display:inline-block;padding:9px 12px;border-radius:8px;background:var(--surface);box-shadow:0 0 0 1px var(--ring);color:var(--ink);text-decoration:none;font-size:14px}
footer{color:var(--ink2);font-size:12px;margin:30px 0 20px}
footer a,.how a{color:inherit}
</style>
</head>
<body>
<div class="wrap">
<header>
 <div>
  <h1 data-t="title"></h1>
  <p class="sub" data-t="subtitle"></p>
 </div>
 <div class="langs" role="group" aria-label="Language">
  <button data-lang="el">Ελληνικά</button><button data-lang="en">English</button>
 </div>
</header>
<div class="status" id="status"></div>
<nav id="nav"></nav>

<h2 id="weekTitle"></h2>
<div class="tiles" id="tiles"></div>
<div class="tiles" id="liveTiles"></div>

<div class="how">
 <p><b data-t="howTitle"></b></p>
 <p data-t="how1"></p>
 <p data-t="how2"></p>
</div>

<section class="sec" data-sec="map" id="s-map">
<h2><span class="ico" aria-hidden="true">📍</span><span data-t="mapTitle"></span></h2>
<p class="sub" data-t="mapSub"></p>
<p class="src" id="src-map"></p>
<div class="card wide" id="map"></div>
</section>

<div class="controls">
 <div class="legend" id="legend"></div>
 <div class="range" role="group" aria-label="Range">
  <button data-range="26"></button><button data-range="52"></button><button data-range="0"></button>
 </div>
</div>

<section class="sec" data-sec="counts" id="s-counts">
<h2><span class="ico" aria-hidden="true">📷</span><span data-t="countsTitle"></span></h2>
<p class="sub" data-t="countsSub"></p>
<p class="src" id="src-counts"></p>
<div id="groups"></div>
</section>

<section class="sec" data-sec="parking" id="s-parking">
<h2><span class="ico" aria-hidden="true">🅿️</span><span data-t="parkTitle"></span></h2>
<p class="sub" data-t="parkSub"></p>
<p class="src" id="src-parking"></p>
<div class="grid" id="parking"></div>
<h3 class="group" data-t="profTitle"></h3>
<p class="sub" data-t="profSub"></p>
<div id="parkprof"></div>
</section>

<section class="sec" data-sec="times" id="s-times">
<h2><span class="ico" aria-hidden="true">⏱️</span><span data-t="timesTitle"></span></h2>
<p class="sub" data-t="timesSub"></p>
<p class="src" id="src-times"></p>
<h3 class="group" data-t="busTitle"></h3>
<div class="grid" id="timesBus"></div>
<h3 class="group" data-t="btTitle"></h3>
<div class="grid" id="timesBt"></div>
</section>

<section class="sec" data-sec="live" id="s-live">
<h2><span class="ico" aria-hidden="true">🚦</span><span data-t="liveTitle"></span></h2>
<p class="sub" data-t="liveSub"></p>
<p class="src" id="src-live"></p>
<div class="grid" id="live"></div>
</section>

<section class="sec" data-sec="air" id="s-air">
<h2><span class="ico" aria-hidden="true">🌫️</span><span data-t="airTitle"></span></h2>
<p class="sub" data-t="airSub"></p>
<p class="src" id="src-air"></p>
<div class="grid" id="air"></div>
<h3 class="group" data-t="noiseTitle"></h3>
<p class="sub" data-t="noiseSub"></p>
<div class="grid" id="noise"></div>
</section>

<section class="sec" data-sec="weather" id="s-weather">
<h2><span class="ico" aria-hidden="true">🌤️</span><span data-t="weatherTitle"></span></h2>
<p class="sub" data-t="weatherSub"></p>
<p class="src" id="src-weather"></p>
<div class="grid" id="weather"></div>
</section>

<section class="sec" data-sec="quality" id="s-quality">
<h2><span class="ico" aria-hidden="true">🔎</span><span data-t="qualityTitle"></span></h2>
<p class="sub" data-t="qualitySub"></p>
<p class="src" id="src-quality"></p>
<div class="grid" id="quality"></div>
</section>

<section class="sec" data-sec="notes" id="s-notes">
<h2><span class="ico" aria-hidden="true">📝</span><span data-t="notesTitle"></span></h2>
<div class="list" id="notes"></div>
<p class="src" id="src-notes"></p>
</section>

<section class="sec" data-sec="src" id="s-src">
<h2><span class="ico" aria-hidden="true">📚</span><span data-t="srcTitle"></span></h2>
<p class="sub" data-t="srcSub"></p>
<div class="list"><div class="tablewrap" style="max-height:none" id="srcTable"></div></div>
</section>

<section class="sec" data-sec="dl" id="s-dl">
<h2><span class="ico" aria-hidden="true">⬇️</span><span data-t="dlTitle"></span></h2>
<div class="dl" id="dl"></div>
</section>

<footer>
 <p data-t="neutral"></p>
 <p data-t="sources"></p>
 <p><a data-t="srcAll" href="#s-src"></a></p>
 <p id="updated"></p>
</footer>
</div>
<script id="data" type="application/json">/*DATA*/</script>
<script>
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const T = {
 el:{  profTitle:"Πληρότητα ανά ώρα της ημέρας", profSub:"Μέσο ποσοστό θέσεων κατειλημμένων για κάθε ώρα. Σύγκριση των τελευταίων 8 εβδομάδων με τις 8 προηγούμενες και με τις ίδιες 8 εβδομάδες πέρσι. Επιλέξτε Δευτέρα–Παρασκευή (χωρίς αργίες), Σάββατο ή Κυριακή. Ενημερώνεται κάθε πρωί.",
  prof_w8:"Τελευταίες 8 εβδομάδες", prof_p8:"Προηγούμενες 8 εβδομάδες", prof_w8ly:"Ίδιες 8 εβδομάδες πέρσι",
  d_wd:"Δευτ.–Παρ.", d_sat:"Σάββατο", d_sun:"Κυριακή", hour:"Ώρα",
  parkTitle:"Στάθμευση γύρω από τη Μακαρίου", parkSub:"Πόσο γεμάτες είναι οι θέσεις στάθμευσης στον δρόμο, από τους αισθητήρες του Δήμου. Ποσοστό του χρόνου που οι θέσεις ήταν κατειλημμένες, 09:00–17:00, από το 2024.",
  parkMeta:"{n} αισθητήρες θέσεων · ποσοστό χρόνου κατειλημμένες", nav_parking:"Στάθμευση",
  noiseTitle:"Θόρυβος στο κέντρο (μονάδες Smart Nicosia)", noiseSub:"Μέσος θόρυβος 09:00–17:00 (ενεργειακός μέσος όρος, dB). Μόνο από τον Μάιο 2026: οι αισθητήρες άλλαξαν ή βαθμονομήθηκαν τον Μάρτιο–Μάιο 2026 και οι παλαιότερες τιμές δεν συγκρίνονται. Οι ίδιες μονάδες μετρούν NO₂ και σωματίδια, αλλά οι τιμές τους δεν είναι αξιόπιστες (π.χ. το καλοκαίρι 2025 έδειχναν 3–4 φορές πάνω από τον επίσημο σταθμό) και δεν εμφανίζονται· τα ακατέργαστα δεδομένα είναι στο αποθετήριο.",
  noiseCard:"Θόρυβος, {s}", noiseMeta:"Μονάδα Smart Nicosia {id} · dB",
  snOpen:"Ανοιχτά Δεδομένα κατά δήλωση του Δήμου· με αναφορά πηγής", nav_map:"Χάρτης", mapTitle:"Πού μετράμε", mapSub:"Κάθε κάμερα, αισθητήρας και σταθμός που τροφοδοτεί τη σελίδα. Αγγίξτε ή περάστε το ποντίκι πάνω από ένα σημείο για να δείτε τι μετράει.",
  mapNear:"Μακαρίου", mapAll:"Όλα τα σημεία",
  lg_cam:"Κάμερα (Smart Nicosia)", lg_camApprox:"Κάμερα, θέση κατά προσέγγιση", lg_standby:"Σε αναμονή / χωρίς δεδομένα", lg_bt:"Αισθητήρας Bluetooth", lg_det:"Μετρητής κυκλοφορίας (βρόχος)",
  lg_air:"Ποιότητα αέρα / θόρυβος", lg_bike:"Σταθμός nextbike", lg_park:"Αισθητήρας θέσης στάθμευσης", lg_trial:"Τμήμα της πιλοτικής (648 μ.)", lg_south:"Μακαρίου νότια (1.314 μ.)", lg_waze:"Ακτίνα 1 χλμ. για Waze",
  lg_trialShort:"Πιλοτική", camN:"Κάμερα {c}", camNoUse:"Δεν χρησιμοποιείται στους δείκτες",
  posExact:"Ακριβής θέση (συντεταγμένες του παρόχου).", posApprox:"Θέση κατά προσέγγιση: {how}.", posExactShort:"ακριβής", posApproxShort:"κατά προσέγγιση",
  btSensor:"Αισθητήρας Bluetooth {id}", btWhat:"Χρόνος διαδρομής αυτοκινήτων προς τους γειτονικούς αισθητήρες", aqWhat:"Σταθμός του Τμήματος Επιθεώρησης Εργασίας: NO₂, PM10, PM2.5",
  ssWhat:"Μονάδα Smart Nicosia: NO₂, PM10, PM2.5, O₃, CO, θόρυβος (dB)", bikeWhat:"Διαθέσιμα ποδήλατα",
  mapNote:"Οι κάμερες με διακεκομμένο περίγραμμα τοποθετήθηκαν από το όνομά τους (διασταύρωση ή κατάστημα) με το OpenStreetMap, γιατί ο Δήμος δεν δίνει τις συντεταγμένες τους. Οι υπόλοιπες θέσεις είναι αυτές που δημοσιεύουν οι ίδιοι οι πάροχοι. Οι {n} μικρές τελείες είναι αισθητήρες θέσεων στάθμευσης του Δήμου, έως 300 μ. από τη Μακαρίου· η πληρότητά τους είναι στην ενότητα «Στάθμευση».",
  mType:"Είδος", mName:"Όνομα", mWhat:"Τι μετράει", mPos:"Θέση",
  sbTitle:"Πηγές σε αναμονή", sbMeta:"Υπάρχουν, αλλά δεν δίνουν ακόμα χρήσιμα δεδομένα. Ελέγχονται αυτόματα κάθε μέρα.", sbSrc:"Πηγή", sbGives:"Τι θα έδινε", sbStatus:"Κατάσταση", sbChecked:"Έλεγχος",
  sb_cam83:"Κάμερα 83, είσοδος της πιλοτικής από Αστυνομία (Smart Nicosia)", sbg_cam83:"Αυτοκίνητα που μπαίνουν στο τμήμα της πιλοτικής",
  sbs_cam83_waiting:"Σιωπηλή· τελευταία δεδομένα {last}", sbs_cam83_active:"Στέλνει ξανά δεδομένα (τελευταία {last})",
  sb_cam121:"Κάμερα 121 «Archiepiskopou Makariou 2 LPR Outbound» (Smart Nicosia, νέα)", sbg_cam121:"Αυτοκίνητα, πιθανότατα στην οδό Αρχιεπισκόπου Μακαρίου Β΄ (άλλος δρόμος, ~1,6 χλμ. βορειοανατολικά), όχι στη Λεωφόρο Μακαρίου Γ΄",
  sbs_cam121_active:"Στέλνει δεδομένα από {first}· εκτός δεικτών μέχρι να γίνει γνωστή η θέση της", sbs_cam121_waiting:"Χωρίς δεδομένα",
  sb_detector:"Μετρητής κυκλοφορίας (βρόχος) του Τμήματος Δημοσίων Έργων, κόμβος Μακαρίου", sbg_detector:"Οχήματα στον κόμβο, περίπου 150 μ. νότια του τμήματος",
  sbs_detector_waiting:"Καταχωρισμένος, χωρίς τιμές", sbs_detector_active:"Δημοσιεύει τιμές· αποθηκεύονται",
  sb_btpair:"Ζεύγος αισθητήρων Bluetooth 7098 ↔ 1014 (στο ίδιο το τμήμα)", sbg_btpair:"Χρόνος διαδρομής αυτοκινήτων μέσα στο τμήμα της πιλοτικής",
  sbs_btpair_waiting:"Δεν δημοσιεύεται", sbs_btpair_active:"Δημοσιεύεται· καταγράφεται",
  sb_parking:"Διαθεσιμότητα θέσεων σε 4 δημοτικούς χώρους στάθμευσης (data.gov.cy, CC BY 4.0)", sbg_parking:"Πληρότητα των δημοτικών χώρων στάθμευσης",
  sbs_parking_broken:"Ο σύνδεσμος δεν λειτουργεί (ανακατευθύνει στην αρχική σελίδα του Δήμου)", sbs_parking_active:"Λειτουργεί",
  st_waiting:"Σε αναμονή", st_active:"Ενεργή", st_broken:"Δεν λειτουργεί",
  sbFoot:"Η κάμερα 83 έχει ήδη το διάγραμμά της πιο πάνω και θα γεμίσει μόνη της. Ο μετρητής ελέγχεται κάθε 5 λεπτά όσο τρέχει η καταγραφή και κάθε τιμή αποθηκεύεται από την πρώτη στιγμή. Για τις υπόλοιπες, η κατάσταση εδώ θα αλλάξει μόλις αρχίσουν να δίνουν δεδομένα.",
  soon:"Η καταγραφή ξεκίνησε στις 17 Δεκ. 2026. Το διάγραμμα εμφανίζεται μόλις υπάρξουν δεδομένα {k} ημερών (μέχρι στιγμής: {n}).", nBus:"Διελεύσεις λεωφορείων", availNow:"Διαθέσιμα ποδήλατα τώρα",
  srcLabel:"Πηγή", noLic:"όροι δεν αναφέρονται· με αναφορά πηγής", ourCopy:"το αντίγραφό μας", howCalc:"πώς υπολογίζεται",
  srcTitle:"Πηγές και άδειες", srcSub:"Από πού προέρχεται κάθε αριθμός της σελίδας. Οι σύνδεσμοι οδηγούν στον πάροχο, στην άδεια, στο αντίγραφο των δεδομένων μας και στον κώδικα που τα συλλέγει.",
  c_src:"Πηγή", c_what:"Τι δίνει", c_lic:"Άδεια", c_since:"Από", c_every:"Συχνότητα", c_copy:"Δεδομένα και κώδικας", nav_src:"Πηγές", srcAll:"Όλες οι πηγές και οι άδειες ↑",
  camMeta:"Κάμερα {c} · γραμμή μέτρησης: {l} · τύπος: {ty}", busMeta:"Τμήμα {len} μ. κατά μήκος του άξονα (OpenStreetMap) · από θέσεις GTFS-Realtime", btMeta:"Ζεύγος αισθητήρων Bluetooth {p}",
  wazeMeta:"Ακτίνα {km} χλμ. από {c}", aqMeta:"Σταθμός: {st} · ρύπος: {p}", omMeta:"Σημείο μοντέλου: {c}",
  ty_car:"αυτοκίνητα", ty_bus:"λεωφορεία", ty_bike:"ποδήλατα", ty_motorcycle:"μοτοσικλέτες", ty_truck:"φορτηγά", ty_people:"πεζοί",
  title:"Λεωφόρος Μακαρίου: ανοικτά δεδομένα",
  subtitle:"Ανεξάρτητη, ανοικτή καταγραφή για να διαβάζουμε την πιλοτική επαναλειτουργία της Μακαρίου για ιδιωτικά αυτοκίνητα, εβδομάδα με εβδομάδα.",
  before:"Η πιλοτική εφαρμογή δεν έχει ξεκινήσει. Ό,τι βλέπετε εδώ είναι η εικόνα «πριν». Αυτοκίνητα θα επιτρέπονται στη Μακαρίου βόρεια, προς βορρά, Δευτέρα–Παρασκευή 09:00–17:00.",
  started:"Η πιλοτική εφαρμογή ξεκίνησε στις {d}. Αυτοκίνητα επιτρέπονται στη Μακαρίου βόρεια, προς βορρά, Δευτέρα–Παρασκευή 09:00–17:00.",
  week:"Εβδομάδα {w} · {a} – {b}", perday:"ανά ημέρα", vsly:"σε σχέση με την ίδια εβδομάδα πέρσι", nodata:"χωρίς δεδομένα",
  days:"{n} από 5 καθημερινές", noly:"χωρίς σύγκριση με πέρσι", last7:"τελευταίες 7 ημέρες, καθημερινές 09–17 · {n} μετρήσεις",
  howTitle:"Πώς διαβάζονται τα διαγράμματα",
  how1:"Μπλε: καθημερινές 09:00–17:00, οι ώρες που θα έχει αυτοκίνητα. Πορτοκαλί: οι ίδιες ώρες τα Σαββατοκύριακα, χωρίς αυτοκίνητα (η ομάδα ελέγχου). Γκρι: οι ίδιες εβδομάδες πέρσι.",
  how2:"Αν η μπλε και η πορτοκαλί αλλάζουν μαζί, η αιτία είναι η εποχή, ο καιρός ή γενικότερη τάση, όχι η πιλοτική. Η επίδραση της πιλοτικής είναι η διαφορά ανάμεσά τους. Κενό σε γραμμή σημαίνει ότι δεν υπάρχουν δεδομένα, όχι μηδέν. Περάστε το δάχτυλο ή το ποντίκι πάνω από ένα διάγραμμα για τις τιμές.",
  s_wd:"Καθημερινές 09–17", s_we:"Σαββατοκύριακο 09–17", s_ly:"Καθημερινές 09–17, πέρσι",
  s_ev:"Καθημερινές 19–22", s_days:"Ημέρες", wk:"Εβδομάδα", day:"Ημέρα",
  r26:"6 μήνες", r52:"1 χρόνος", r0:"Όλα", table:"Πίνακας", cam:"Κάμερα {c}",
  thisweek:"Αυτή την εβδομάδα: {v} ανά ημέρα", gap:"Διακοπή δεδομένων", partial:"η ημέρα δεν έχει ολοκληρωθεί", holiday:"αργία",
  trialline:"Έναρξη πιλοτικής",
  nav_counts:"Καταμετρήσεις", nav_times:"Χρόνοι διαδρομής", nav_live:"Waze & ποδήλατα", nav_air:"Αέρας", nav_weather:"Καιρός", nav_quality:"Πληρότητα", nav_notes:"Σημειώσεις", nav_dl:"Λήψη",
  countsTitle:"Καταμετρήσεις από τις κάμερες της πόλης", countsSub:"Πεζοί, ποδήλατα, αυτοκίνητα, λεωφορεία, μοτοσικλέτες και φορτηγά, από τις κάμερες Smart Nicosia του Δήμου. Μέσος όρος ανά ημέρα, ανά εβδομάδα, από τον Αύγουστο 2023.",
  timesTitle:"Χρόνοι διαδρομής", timesSub:"Διάμεσος χρόνος ανά ημέρα, 09:00–17:00. Καταγράφονται από τις 17 Δεκ. 2026: οι πηγές αυτές δεν κρατούν ιστορικό.",
  busTitle:"Λεωφορεία: χρόνος διέλευσης (από τις θέσεις τους ανά 30 δευτερόλεπτα)", btTitle:"Αυτοκίνητα: χρόνος διαδρομής (αισθητήρες Bluetooth, Τμήμα Δημοσίων Έργων)",
  liveTitle:"Waze και κοινόχρηστα ποδήλατα", liveSub:"Ανά ημέρα, από τις 17 Δεκ. 2026.",
  wazeTitle:"Ειδοποιήσεις Waze σε ακτίνα 1 χλμ.", jam:"Μποτιλιαρίσματα", closed:"Κλειστοί δρόμοι", other:"Ατυχήματα και κίνδυνοι",
  streets:"Δρόμοι με τις περισσότερες ειδοποιήσεις", bikeTitle:"nextbike: κινήσεις ποδηλάτων στους σταθμούς κοντά στη Μακαρίου", bikeMeta:"{s} σταθμοί σε ακτίνα 800 μ. · τώρα διαθέσιμα: {n}",
  moves:"Κινήσεις (εκτίμηση: αλλαγές στον αριθμό ποδηλάτων)", alerts:"ειδοποιήσεις",
  airTitle:"Ποιότητα αέρα", airSub:"Τμήμα Επιθεώρησης Εργασίας. Ο πλησιέστερος σταθμός είναι ~2 χλμ. από τη Μακαρίου: δείχνει την εικόνα της πόλης, όχι της λεωφόρου. Μέσοι όροι 09:00–17:00.",
  weatherTitle:"Καιρός", weatherSub:"Open-Meteo, στη Μακαρίου. Ο καιρός εξηγεί πολλές αλλαγές στους πεζούς και τα ποδήλατα.",
  temp:"Θερμοκρασία 09–17 (°C)", rain:"Βροχή, σύνολο εβδομάδας (mm)", tyear:"Φέτος", lyear:"Πέρσι",
  qualityTitle:"Πληρότητα δεδομένων", qualitySub:"Πόσο πλήρη είναι τα δεδομένα. Χαμηλή πληρότητα σημαίνει ότι οι αριθμοί εκείνης της περιόδου θέλουν προσοχή.",
  compTitle:"Κάμερες: ώρες με δεδομένα, καθημερινές 09–17 (%)", recTitle:"Καταγραφή ζωντανών δεδομένων: ώρες ανά ημέρα", recMeta:"Αναμενόμενο: ~16 ώρες τις καθημερινές, ~9 τα Σαββατοκύριακα.", hours:"Ώρες",
  notesTitle:"Σημειώσεις, διακοπές και έργα", roadworks:"Οδικά έργα σε ακτίνα 2 χλμ.", km:"χλμ.",
  dlTitle:"Κατεβάστε τα δεδομένα", dl1:"Ημερήσια (Excel)", dl2:"Εβδομαδιαία (Excel)", dl3:"Εβδομαδιαία αναφορά", dl4:"Όλα τα δεδομένα, μέθοδος και πηγές",
  neutral:"Το έργο δεν παίρνει θέση για την πιλοτική εφαρμογή και δεν συνδέεται με τον Δήμο Λευκωσίας ή άλλη αρχή. Οι δείκτες ορίστηκαν πριν από την έναρξή της.",
  sources:"Πηγές: Smart Nicosia, Δήμος Λευκωσίας (καταμετρήσεις) · Τμήμα Δημοσίων Έργων / Εθνικό Σημείο Πρόσβασης (θέσεις λεωφορείων, Bluetooth, Waze· CC BY 4.0) · Τμήμα Επιθεώρησης Εργασίας (αέρας· CC BY-SA 4.0) · nextbike · Open-Meteo (CC BY 4.0) · © OpenStreetMap.",
  updated:"Ενημερώθηκε: {d}", sec:"δευτ.", median:"Διάμεσος", n:"Μετρήσεις", none:"Δεν υπάρχουν ακόμη δεδομένα."},
 en:{  profTitle:"Occupancy by hour of day", profSub:"Average share of spaces occupied in each hour. The last 8 weeks compared with the 8 weeks before and with the same 8 weeks last year. Choose Monday–Friday (excluding holidays), Saturday or Sunday. Updated every morning.",
  prof_w8:"Last 8 weeks", prof_p8:"Previous 8 weeks", prof_w8ly:"Same 8 weeks last year",
  d_wd:"Mon–Fri", d_sat:"Saturday", d_sun:"Sunday", hour:"Hour",
  parkTitle:"Parking around Makariou", parkSub:"How full on-street parking spaces are, from the Municipality's sensors. Share of time the spaces were occupied, 09:00–17:00, since 2024.",
  parkMeta:"{n} space sensors · share of time occupied", nav_parking:"Parking",
  noiseTitle:"Noise in the centre (Smart Nicosia units)", noiseSub:"Average noise 09:00–17:00 (energy average, dB). From May 2026 only: the sensors were replaced or recalibrated in March–May 2026 and earlier values are not comparable. The same units measure NO₂ and particles, but their readings are not reliable (in summer 2025 they read 3–4 times the official station) and are not shown; the raw data are in the repository.",
  noiseCard:"Noise, {s}", noiseMeta:"Smart Nicosia unit {id} · dB",
  snOpen:"Open Data as stated by the Municipality; credited", nav_map:"Map", mapTitle:"Where we measure", mapSub:"Every camera, sensor and station that feeds this page. Tap or hover over a point to see what it measures.",
  mapNear:"Makariou", mapAll:"All points",
  lg_cam:"Camera (Smart Nicosia)", lg_camApprox:"Camera, approximate position", lg_standby:"On standby / no data", lg_bt:"Bluetooth sensor", lg_det:"Traffic counter (loop)",
  lg_air:"Air quality / noise", lg_bike:"nextbike station", lg_park:"Parking-space sensor", lg_trial:"Trial stretch (648 m)", lg_south:"Makariou south (1,314 m)", lg_waze:"1 km radius for Waze",
  lg_trialShort:"Trial", camN:"Camera {c}", camNoUse:"Not used in the indicators",
  posExact:"Exact position (the provider's coordinates).", posApprox:"Approximate position: {how}.", posExactShort:"exact", posApproxShort:"approximate",
  btSensor:"Bluetooth sensor {id}", btWhat:"Car journey times to neighbouring sensors", aqWhat:"Department of Labour Inspection station: NO₂, PM10, PM2.5",
  ssWhat:"Smart Nicosia unit: NO₂, PM10, PM2.5, O₃, CO, noise (dB)", bikeWhat:"Bikes available",
  mapNote:"Cameras with a dashed outline were placed from their names (a junction or a shop) using OpenStreetMap, because the Municipality does not give their coordinates. All other positions are the providers' own. The {n} small dots are the Municipality's parking-space sensors within 300 m of Makariou; their occupancy is in the \"Parking\" section.",
  mType:"Type", mName:"Name", mWhat:"What it measures", mPos:"Position",
  sbTitle:"Sources on standby", sbMeta:"They exist but give no usable data yet. Checked automatically every day.", sbSrc:"Source", sbGives:"What it would give", sbStatus:"Status", sbChecked:"Checked",
  sb_cam83:"Camera 83, trial entrance from Police St (Smart Nicosia)", sbg_cam83:"Cars entering the trial stretch",
  sbs_cam83_waiting:"Silent; last data {last}", sbs_cam83_active:"Sending data again (last {last})",
  sb_cam121:"Camera 121 \"Archiepiskopou Makariou 2 LPR Outbound\" (Smart Nicosia, new)", sbg_cam121:"Cars, probably on Archiepiskopou Makariou II Street (a different street, ~1.6 km north-east), not on Makariou III Avenue",
  sbs_cam121_active:"Sending data since {first}; kept out of the indicators until its location is known", sbs_cam121_waiting:"No data",
  sb_detector:"Public Works traffic counter (loop), Makariou junction", sbg_detector:"Vehicles at the junction, about 150 m south of the stretch",
  sbs_detector_waiting:"Listed, no values", sbs_detector_active:"Publishing values; stored",
  sb_btpair:"Bluetooth sensor pair 7098 ↔ 1014 (on the stretch itself)", sbg_btpair:"Car journey time within the trial stretch",
  sbs_btpair_waiting:"Not published", sbs_btpair_active:"Published; recorded",
  sb_parking:"Space availability in 4 municipal car parks (data.gov.cy, CC BY 4.0)", sbg_parking:"Occupancy of municipal car parks",
  sbs_parking_broken:"Link broken (redirects to the Municipality home page)", sbs_parking_active:"Working",
  st_waiting:"Waiting", st_active:"Active", st_broken:"Not working",
  sbFoot:"Camera 83 already has its chart above, which fills itself if it comes back. The counter is checked every 5 minutes while the recorder runs and every value is stored from the first moment. For the others, the status here changes as soon as they start giving data.",
  soon:"Recording started on 17 Dec 2026. The chart appears once there are {k} days of data (so far: {n}).", nBus:"Bus crossings", availNow:"Bikes available now",
  srcLabel:"Source", noLic:"no terms stated; credited", ourCopy:"our copy", howCalc:"how it is calculated",
  srcTitle:"Sources and licences", srcSub:"Where every number on this page comes from. Links go to the provider, the licence, our copy of the data and the code that collects it.",
  c_src:"Source", c_what:"What it gives", c_lic:"Licence", c_since:"Since", c_every:"Frequency", c_copy:"Data and code", nav_src:"Sources", srcAll:"All sources and licences ↑",
  camMeta:"Camera {c} · counting line: {l} · type: {ty}", busMeta:"Segment of {len} m along the centreline (OpenStreetMap) · from GTFS-Realtime positions", btMeta:"Bluetooth sensor pair {p}",
  wazeMeta:"Within {km} km of {c}", aqMeta:"Station: {st} · pollutant: {p}", omMeta:"Model point: {c}",
  ty_car:"cars", ty_bus:"buses", ty_bike:"bicycles", ty_motorcycle:"motorcycles", ty_truck:"trucks", ty_people:"pedestrians",
  title:"Makariou Avenue: open data",
  subtitle:"An independent, open record for reading the trial that lets private cars back onto Makariou, week by week.",
  before:"The trial has not started yet. What you see here is the “before” picture. Cars will be allowed on Makariou north, northbound, Monday–Friday 09:00–17:00.",
  started:"The trial started on {d}. Cars are allowed on Makariou north, northbound, Monday–Friday 09:00–17:00.",
  week:"Week {w} · {a} – {b}", perday:"per day", vsly:"vs the same week last year", nodata:"no data",
  days:"{n} of 5 weekdays", noly:"no comparison with last year", last7:"last 7 days, weekdays 09–17 · {n} readings",
  howTitle:"How to read the charts",
  how1:"Blue: weekdays 09:00–17:00, the hours that will have cars. Orange: the same hours at weekends, without cars (the control). Grey: the same weeks a year earlier.",
  how2:"If blue and orange move together, the cause is the season, the weather or a wider trend, not the trial. The trial's effect is the gap between them. A break in a line means no data, not zero. Hover or drag over a chart for the values.",
  s_wd:"Weekdays 09–17", s_we:"Weekends 09–17", s_ly:"Weekdays 09–17, a year earlier",
  s_ev:"Weekdays 19–22", s_days:"Days", wk:"Week", day:"Day",
  r26:"6 months", r52:"1 year", r0:"All", table:"Table", cam:"Camera {c}",
  thisweek:"This week: {v} per day", gap:"Data outage", partial:"day not finished", holiday:"public holiday",
  trialline:"Trial starts",
  nav_counts:"Counts", nav_times:"Journey times", nav_live:"Waze & bikes", nav_air:"Air", nav_weather:"Weather", nav_quality:"Completeness", nav_notes:"Notes", nav_dl:"Download",
  countsTitle:"Counts from the city cameras", countsSub:"Pedestrians, bicycles, cars, buses, motorcycles and trucks from the Municipality's Smart Nicosia cameras. Average per day, per week, since August 2023.",
  timesTitle:"Journey times", timesSub:"Median time per day, 09:00–17:00. Recorded since 17 Dec 2026: these sources keep no history.",
  busTitle:"Buses: time to cross (from their positions every 30 seconds)", btTitle:"Cars: journey time (Public Works Bluetooth sensors)",
  liveTitle:"Waze and shared bikes", liveSub:"Per day, since 17 Dec 2026.",
  wazeTitle:"Waze alerts within 1 km", jam:"Traffic jams", closed:"Road closures", other:"Accidents and hazards",
  streets:"Streets with the most alerts", bikeTitle:"nextbike: bike movements at stations near Makariou", bikeMeta:"{s} stations within 800 m · available now: {n}",
  moves:"Movements (estimate: changes in bike counts)", alerts:"alerts",
  airTitle:"Air quality", airSub:"Department of Labour Inspection. The nearest station is ~2 km from Makariou: it shows the city, not the avenue. Averages 09:00–17:00.",
  weatherTitle:"Weather", weatherSub:"Open-Meteo, at Makariou. Weather explains many changes in walking and cycling.",
  temp:"Temperature 09–17 (°C)", rain:"Rain, weekly total (mm)", tyear:"This year", lyear:"A year earlier",
  qualityTitle:"Data completeness", qualitySub:"How complete the data are. Low completeness means that period's numbers need care.",
  compTitle:"Cameras: hours with data, weekdays 09–17 (%)", recTitle:"Live recording: hours per day", recMeta:"Expected: ~16 hours on weekdays, ~9 at weekends.", hours:"Hours",
  notesTitle:"Notes, outages and roadworks", roadworks:"Roadworks within 2 km", km:"km",
  dlTitle:"Download the data", dl1:"Daily (Excel)", dl2:"Weekly (Excel)", dl3:"Weekly report", dl4:"All data, method and sources",
  neutral:"This project takes no position on the trial and is not affiliated with the Municipality of Nicosia or any other authority. Its indicators were fixed before the trial started.",
  sources:"Sources: Smart Nicosia, City of Nicosia (counts) · Public Works Department / National Access Point (bus positions, Bluetooth, Waze; CC BY 4.0) · Department of Labour Inspection (air; CC BY-SA 4.0) · nextbike · Open-Meteo (CC BY 4.0) · © OpenStreetMap.",
  updated:"Updated: {d}", sec:"s", median:"Median", n:"Readings", none:"No data yet."}
};
let lang = localStorage.getItem("mk-lang") === "en" ? "en" : "el";  // Greek by default; English on the toggle
let range = +(localStorage.getItem("mk-range") || 52);
const t = (k, o) => { let s = T[lang][k] || k; for (const x in (o || {})) s = s.replace("{" + x + "}", o[x]); return s; };
const loc = () => lang === "el" ? "el-GR" : "en-GB";
const num = (v, k) => v == null ? "–" : (+v).toLocaleString(loc(), {maximumFractionDigits: k || 0, minimumFractionDigits: k || 0});
const dfmt = (iso, o) => new Date(iso + "T12:00:00").toLocaleDateString(loc(), o || {day: "numeric", month: "short"});
const addDays = (iso, n) => new Date(new Date(iso + "T12:00:00").getTime() + n * 864e5).toISOString().slice(0, 10);
const el = (tag, attrs, text) => { const e = document.createElement(tag); for (const a in (attrs || {})) e.setAttribute(a, attrs[a]); if (text != null) e.textContent = text; return e; };
const NS = "http://www.w3.org/2000/svg";
const sv = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const a in attrs) e.setAttribute(a, attrs[a]); return e; };
const HOL = new Set(D.holidays);
const ICON = {map: "📍", counts: "📷", parking: "🅿️", times: "⏱️", live: "🚦", air: "🌫️", weather: "🌤️", quality: "🔎", notes: "📝", src: "📚", dl: "⬇️"};
const GH = "https://github.com/" + D.repo, TREE = GH + "/tree/main/", BLOB = GH + "/blob/main/";
const LIC = {by: ["CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"], bysa: ["CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"],
  odbl: ["ODbL", "https://www.openstreetmap.org/copyright"], cc0: ["CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"], snopen: ["@snOpen", "https://smartnicosia.eu/el/command-and-control-room"], none: null};
const licTxt = l => l[0][0] === "@" ? t(l[0].slice(1)) : l[0];
// every source the page uses: provider, where to verify it, licence, our copy, our script
const SRC = {
  sn: {el: "Smart Nicosia, Δήμος Λευκωσίας (κάμερες με ανάλυση βίντεο)", en: "Smart Nicosia, City of Nicosia (video-analytics cameras)", url: "https://nokia.smartnicosia.eu/api-docs/", lic: "snopen",
       what: {el: "Ωριαίες καταμετρήσεις ανά κάμερα, γραμμή μέτρησης και τύπο", en: "Hourly counts per camera, counting line and type"}, since: "2023-08", every: {el: "ωριαία, λήψη κάθε πρωί", en: "hourly, fetched every morning"},
       data: "data/smartnicosia/hourly", script: "collect/smartnicosia.py"},
  rt: {el: "Θέσεις λεωφορείων GTFS-Realtime, Εθνικό Σημείο Πρόσβασης (Τμήμα Δημοσίων Έργων)", en: "Bus positions GTFS-Realtime, National Access Point (Public Works Department)", url: "https://www.traffic4cyprus.org.cy/", lic: "by",
       what: {el: "Θέση κάθε λεωφορείου ανά ~30 δευτ.· από αυτές υπολογίζουμε τον χρόνο διέλευσης", en: "Each bus's position every ~30 s; we derive crossing times"}, since: "2026-12-17", every: {el: "ανά 30 δευτ.", en: "every 30 s"},
       data: "data/bus", script: "collect/bus_traversals.py"},
  bt: {el: "Χρόνοι διαδρομής Bluetooth, Τμήμα Δημοσίων Έργων (Εθνικό Σημείο Πρόσβασης)", en: "Bluetooth journey times, Public Works Department (National Access Point)", url: "https://www.traffic4cyprus.org.cy/", lic: "by",
       what: {el: "Χρόνος διαδρομής μεταξύ ζευγών αισθητήρων", en: "Journey time between sensor pairs"}, since: "2026-12-17", every: {el: "ανά 5 λεπτά", en: "every 5 min"},
       data: "data/bluetooth", script: "collect/live_poller.py"},
  waze: {el: "Ειδοποιήσεις Waze, μέσω του Εθνικού Σημείου Πρόσβασης", en: "Waze alerts, via the National Access Point", url: "https://fixcyprus.cy/gnosis/open/api/nap/datasets/waze_alerts/", lic: "by",
       what: {el: "Μποτιλιαρίσματα, κλειστοί δρόμοι, ατυχήματα, κίνδυνοι", en: "Jams, closures, accidents, hazards"}, since: "2026-12-17", every: {el: "ανά 5 λεπτά", en: "every 5 min"},
       data: "data/waze", script: "collect/live_poller.py"},
  bike: {el: "nextbike Κύπρου, ζωντανή κατάσταση σταθμών", en: "nextbike Cyprus, live station status", url: "https://gbfs.nextbike.net/maps/gbfs/v2/nextbike_cy/el/system_information.json", lic: "cc0",
       what: {el: "Διαθέσιμα ποδήλατα ανά σταθμό", en: "Bikes available per station"}, since: "2026-12-17", every: {el: "ανά 5 λεπτά", en: "every 5 min"},
       data: "data/nextbike", script: "collect/live_poller.py"},
  aq: {el: "Τμήμα Επιθεώρησης Εργασίας, Ποιότητα Αέρα", en: "Department of Labour Inspection, Air Quality", url: "https://www.airquality.dli.mlsi.gov.cy/", lic: "bysa",
       what: {el: "Ωριαίες τιμές NO₂, PM10, PM2.5 ανά σταθμό", en: "Hourly NO₂, PM10, PM2.5 per station"}, since: "2023-08", every: {el: "ωριαία, λήψη κάθε πρωί", en: "hourly, fetched every morning"},
       data: "data/air_quality", script: "collect/air_quality.py"},
  om: {el: "Open-Meteo (μοντέλο καιρού, σημείο στη Μακαρίου)", en: "Open-Meteo (weather model, point on Makariou)", url: "https://open-meteo.com/", lic: "by",
       what: {el: "Ωριαία θερμοκρασία, βροχή, άνεμος", en: "Hourly temperature, rain, wind"}, since: "2023-08", every: {el: "ωριαία, λήψη κάθε πρωί", en: "hourly, fetched every morning"},
       data: "data/weather", script: "collect/weather.py"},
  snp: {el: "Smart Nicosia, αισθητήρες θέσεων στάθμευσης του Δήμου", en: "Smart Nicosia, the Municipality's parking-space sensors", url: "https://nokia.smartnicosia.eu/api-docs/", lic: "snopen",
       what: {el: "Κατάσταση κάθε θέσης (κατειλημμένη/ελεύθερη), 149 θέσεις έως 300 μ. από τη Μακαρίου", en: "Status of each space (occupied/free), 149 spaces within 300 m of Makariou"}, since: "2023-09", every: {el: "σε κάθε αλλαγή, λήψη κάθε πρωί", en: "on every change, fetched each morning"},
       data: "data/smartnicosia/parking_events", script: "collect/smartnicosia_iot.py"},
  sns: {el: "Smart Nicosia, μονάδες ποιότητας αέρα και θορύβου (AirQ#201–205)", en: "Smart Nicosia, air-quality and noise units (AirQ#201–205)", url: "https://smartnicosia.eu/el/air-quality", lic: "snopen",
       what: {el: "Θόρυβος (dB) ανά ώρα· NO₂/PM μόνο ως ακατέργαστα δεδομένα", en: "Noise (dB) hourly; NO₂/PM as raw data only"}, since: "2025-06", every: {el: "ωριαία, λήψη κάθε πρωί", en: "hourly, fetched each morning"},
       data: "data/smartnicosia/air", script: "collect/smartnicosia_iot.py"},
  sit: {el: "Οδικά έργα και συμβάντα, Τμήμα Δημοσίων Έργων (Εθνικό Σημείο Πρόσβασης)", en: "Roadworks and events, Public Works Department (National Access Point)", url: "https://www.traffic4cyprus.org.cy/", lic: "by",
       what: {el: "Έργα σε ακτίνα 2 χλμ.", en: "Works within 2 km"}, since: "2026-12-17", every: {el: "καθημερινά", en: "daily"},
       data: "data/context", script: "collect/context.py"},
  osm: {el: "OpenStreetMap (άξονας της Μακαρίου)", en: "OpenStreetMap (Makariou centreline)", url: "https://www.openstreetmap.org/copyright", lic: "odbl",
       what: {el: "Γεωμετρία των τμημάτων βόρεια (648 μ.) και νότια (1.314 μ.)", en: "Geometry of the north (648 m) and south (1,314 m) segments"}, since: "", every: {el: "μία φορά", en: "once"},
       data: "config/corridor.json", script: "collect/build_corridor.py"},
};
const SEC_SRC = {map: ["sn", "bt", "bike", "aq", "osm"], counts: ["sn"], parking: ["snp", "osm"], times: ["rt", "bt", "osm"], live: ["waze", "bike"], air: ["aq", "sns"], weather: ["om"], quality: ["sn", "rt"], notes: ["sit"]};
function link(text, href) { return el("a", {href, target: "_blank", rel: "noopener"}, text); }
function srcLine(p, keys) {
  p.replaceChildren(el("b", null, t("srcLabel") + ": "));
  keys.forEach((k, n) => { const s = SRC[k]; if (n) p.appendChild(document.createTextNode(" · "));
    p.appendChild(link(s[lang], s.url));
    const lic = LIC[s.lic]; p.appendChild(document.createTextNode(" ("));
    if (lic) p.appendChild(link(licTxt(lic), lic[1])); else p.appendChild(document.createTextNode(t("noLic")));
    p.appendChild(document.createTextNode(", ")); p.appendChild(link(t("ourCopy"), TREE + s.data)); p.appendChild(document.createTextNode(")")); });
  p.appendChild(document.createTextNode(" · ")); p.appendChild(link(t("howCalc"), BLOB + "METHOD.md"));
}
function renderSources() {
  Object.entries(SEC_SRC).forEach(([sec, keys]) => { const p = document.getElementById("src-" + sec); if (p) srcLine(p, keys); });
  const box = document.getElementById("srcTable"); box.replaceChildren();
  const tb = el("table"), hr = el("tr"); [t("c_src"), t("c_what"), t("c_lic"), t("c_since"), t("c_every"), t("c_copy")].forEach(c => hr.appendChild(el("th", null, c))); tb.appendChild(hr);
  Object.values(SRC).forEach(s => { const tr = el("tr");
    const a = el("td"); a.appendChild(link(s[lang], s.url)); tr.appendChild(a);
    tr.appendChild(el("td", null, s.what[lang]));
    const l = el("td"), lic = LIC[s.lic]; if (lic) l.appendChild(link(licTxt(lic), lic[1])); else l.appendChild(document.createTextNode(t("noLic"))); tr.appendChild(l);
    tr.appendChild(el("td", null, s.since ? dfmt(s.since.length === 7 ? s.since + "-01" : s.since, s.since.length === 7 ? {month: "short", year: "numeric"} : {day: "numeric", month: "short", year: "numeric"}) : "–"));
    tr.appendChild(el("td", null, s.every[lang]));
    const c = el("td"); c.appendChild(link(s.data, TREE + s.data)); c.appendChild(el("br")); c.appendChild(link(s.script, BLOB + s.script)); tr.appendChild(c);
    tb.appendChild(tr); });
  box.appendChild(tb);
}

// ---- weekly axis ----
const W = D.weeks, WI = Object.fromEntries(W.map((w, i) => [w.w, i]));
const L = WI[D.last_week] != null ? WI[D.last_week] : W.length - 1;
const lyIdx = i => { const [y, k] = W[i].w.split("-W"); const j = WI[(+y - 1) + "-W" + k]; return j == null ? null : j; };
const lyOf = arr => W.map((_, i) => { const j = lyIdx(i); return j == null ? null : arr[j]; });
const inGap = (a, b) => D.gaps.some(g => b >= g.from && a <= g.to);
function weekAxis(cams = true) {   // cams=false: the Smart Nicosia camera outage band does not apply
  const lo = range ? Math.max(0, L - range + 1) : 0;
  return {lo, hi: L, date: i => W[i].start,
    head: i => t("wk") + " " + W[i].w.split("-W")[1] + " · " + dfmt(W[i].start, {day: "numeric", month: "short", year: "numeric"}),
    gap: i => cams && inGap(W[i].start, addDays(W[i].start, 6)), note: () => null,
    trial: D.trial_start ? W.findIndex(w => addDays(w.start, 6) >= D.trial_start) : -1};
}
// ---- daily axis ----
const DD = D.days;
function dayAxis() {
  const hi = DD.length - 1, lo = range ? Math.max(0, hi - range * 7 + 1) : 0;
  return {lo, hi, daily: true, date: i => DD[i],
    head: i => dfmt(DD[i], {weekday: "short", day: "numeric", month: "short", year: "numeric"}),
    gap: i => inGap(DD[i], DD[i]),
    note: i => DD[i] === D.today ? t("partial") : HOL.has(DD[i]) ? t("holiday") : null,
    trial: D.trial_start ? DD.findIndex(d => d >= D.trial_start) : -1};
}
const isWeekday = iso => { const g = new Date(iso + "T12:00:00").getDay(); return g >= 1 && g <= 5 && !HOL.has(iso); };

function niceMax(v) { if (!(v > 0)) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p; return 10 * p; }

function chart(card, seriesList, opts) {
  // seriesList: [{name, color, vals:[aligned with the axis], unit, connect}] ; opts: {axis, aria, extra(i)}
  const A = opts.axis, lo = A.lo, hi = A.hi, xs = []; for (let i = lo; i <= hi; i++) xs.push(i);
  const width = Math.max(280, card.clientWidth - 24), height = 170, m = {l: 40, r: 10, t: 8, b: 22};
  const pw = width - m.l - m.r, ph = height - m.t - m.b;
  let vmax = 0; seriesList.forEach(s => xs.forEach(i => { if (s.vals[i] != null) vmax = Math.max(vmax, s.vals[i]); }));
  const ymax = opts.ymax || niceMax(vmax * 1.05);
  const X = i => m.l + (hi === lo ? pw / 2 : (i - lo) / (hi - lo) * pw), Y = v => m.t + ph - v / ymax * ph;
  const svg = sv("svg", {viewBox: `0 0 ${width} ${height}`, height, role: "img", tabindex: 0, "aria-label": opts.aria || ""});
  const step = hi > lo ? pw / (hi - lo) : pw;
  xs.forEach(i => { if (A.gap(i)) svg.appendChild(sv("rect", {x: X(i) - step / 2, y: m.t, width: step, height: ph, fill: "var(--gap)"})); });
  for (let k = 0; k <= 3; k++) {
    const v = ymax * k / 3, y = Y(v);
    svg.appendChild(sv("line", {x1: m.l, x2: width - m.r, y1: y, y2: y, stroke: k ? "var(--grid)" : "var(--axis)", "stroke-width": 1}));
    const tx = sv("text", {x: m.l - 6, y: y + 4, "text-anchor": "end", class: "tick"}); tx.textContent = num(v, ymax < 6 ? 1 : 0); svg.appendChild(tx);
  }
  // x ticks
  const ticks = [];
  if (A.hourly) { xs.forEach(i => { if (i % 3 === 0) ticks.push([i, String(i).padStart(2, "0") + ":00"]); }); }
  else if (A.daily) { const every = Math.max(1, Math.ceil(xs.length / 6)); xs.forEach((i, k) => { if (k % every === 0) ticks.push([i, dfmt(A.date(i))]); }); }
  else { const every = xs.length > 80 ? 6 : xs.length > 30 ? 3 : 1; let lastM = null;
    xs.forEach(i => { const d = new Date(A.date(i) + "T12:00:00"), mk = d.getFullYear() * 12 + d.getMonth();
      if (mk !== lastM) { if (lastM !== null && mk % every === 0) ticks.push([i, d.toLocaleDateString(loc(), {month: "short", year: "2-digit"})]); lastM = mk; } }); }
  let lastX = -1e9; ticks.forEach(([i, s]) => { if (X(i) - lastX < 46) return; lastX = X(i);
    const tx = sv("text", {x: X(i), y: height - 6, "text-anchor": "middle", class: "tick"}); tx.textContent = s; svg.appendChild(tx); });
  if (A.trial >= lo && A.trial <= hi) {
    svg.appendChild(sv("line", {x1: X(A.trial), x2: X(A.trial), y1: m.t, y2: m.t + ph, stroke: "var(--ink2)", "stroke-width": 1.5, "stroke-dasharray": "6 4"}));
    const tx = sv("text", {x: X(A.trial) + 4, y: m.t + 10, class: "tick"}); tx.textContent = t("trialline"); svg.appendChild(tx);
  }
  const fewPoints = xs.length <= 45 && !A.hourly;   // hourly profiles: plain lines
  seriesList.slice().reverse().forEach(s => {
    let d = "", pen = false;
    xs.forEach(i => { const v = s.vals[i]; if (v == null) { if (!s.connect) pen = false; return; } d += (pen ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1); pen = true; });
    if (d) svg.appendChild(sv("path", {d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round"}));
    xs.forEach(i => { const v = s.vals[i]; if (v == null) return;
      const iso = (s.connect || fewPoints) || ((s.vals[i - 1] == null || i === lo) && (s.vals[i + 1] == null || i === hi));
      if (iso && (fewPoints || !s.connect)) svg.appendChild(sv("circle", {cx: X(i), cy: Y(v), r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2})); });
  });
  const cross = sv("line", {y1: m.t, y2: m.t + ph, stroke: "var(--axis)", "stroke-width": 1, visibility: "hidden"}); svg.appendChild(cross);
  const dots = seriesList.map(s => { const c = sv("circle", {r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2, visibility: "hidden"}); svg.appendChild(c); return c; });
  const hit = sv("rect", {x: m.l - 6, y: 0, width: pw + 12, height, fill: "transparent"}); svg.appendChild(hit);
  const tip = el("div", {class: "tip"}); card.appendChild(tip);
  let cur = null;
  function show(i) {
    cur = i; cross.setAttribute("x1", X(i)); cross.setAttribute("x2", X(i)); cross.setAttribute("visibility", "visible");
    seriesList.forEach((s, k) => { const v = s.vals[i]; if (v == null) dots[k].setAttribute("visibility", "hidden"); else { dots[k].setAttribute("cx", X(i)); dots[k].setAttribute("cy", Y(v)); dots[k].setAttribute("visibility", "visible"); } });
    tip.replaceChildren(el("div", {class: "t"}, A.head(i)));
    seriesList.forEach(s => { const r = el("div", {class: "r"}); const k = el("span", {class: "key"}); k.style.borderColor = s.color; r.appendChild(k);
      r.appendChild(el("b", null, s.vals[i] == null ? "–" : num(s.vals[i], s.digits) + (s.unit ? " " + s.unit : ""))); r.appendChild(el("span", null, s.name)); tip.appendChild(r); });
    (opts.extra ? opts.extra(i) : []).forEach(x => tip.appendChild(el("div", {class: "t"}, x)));
    const note = A.note(i); if (note) tip.appendChild(el("div", {class: "t"}, note));
    if (A.gap(i)) tip.appendChild(el("div", {class: "t"}, t("gap")));
    tip.style.display = "block";
    const tw = tip.offsetWidth, x = X(i) + 12;
    tip.style.left = Math.min(Math.max(4, x + 12 + tw > card.clientWidth ? x - tw - 24 : x), card.clientWidth - tw - 4) + "px";
    tip.style.top = (svg.offsetTop + 6) + "px";
  }
  function hide() { cur = null; cross.setAttribute("visibility", "hidden"); dots.forEach(d => d.setAttribute("visibility", "hidden")); tip.style.display = "none"; }
  hit.addEventListener("pointermove", e => { const r = svg.getBoundingClientRect(); const px = (e.clientX - r.left) * width / r.width;
    show(Math.min(hi, Math.max(lo, Math.round(lo + (px - m.l) / pw * (hi - lo))))); });
  hit.addEventListener("pointerleave", hide);
  svg.addEventListener("keydown", e => { if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); show(Math.min(hi, Math.max(lo, (cur == null ? hi : cur) + (e.key === "ArrowRight" ? 1 : -1)))); } if (e.key === "Escape") hide(); });
  svg.addEventListener("blur", hide);
  return svg;
}

function tableView(cols, rows) {
  const det = el("details"); det.appendChild(el("summary", null, t("table")));
  const wrap = el("div", {class: "tablewrap"}), tb = el("table"), hr = el("tr");
  cols.forEach(c => hr.appendChild(el("th", null, c))); tb.appendChild(hr);
  rows.forEach(r => { const tr = el("tr"); r.forEach(c => tr.appendChild(el("td", null, c))); tb.appendChild(tr); });
  wrap.appendChild(tb); det.appendChild(wrap); return det;
}
function miniLegend(items) { const lg = el("div", {class: "legend"}); items.forEach(([name, c]) => { const s = el("span"); const k = el("span", {class: "key"}); k.style.borderColor = c; s.appendChild(k); s.appendChild(document.createTextNode(name)); lg.appendChild(s); }); return lg; }
function card(box, title, meta) { const c = el("div", {class: "card"}); box.appendChild(c); c.appendChild(el("h4", null, title)); if (meta) c.appendChild(el("div", {class: "meta"}, meta)); return c; }
function nowLine(c, label, v, unit) { const p = el("p", {class: "now"}); p.appendChild(document.createTextNode(label + ": ")); p.appendChild(el("b", null, v)); if (unit) p.appendChild(document.createTextNode(" " + unit)); c.appendChild(p); }

// weekly "window vs control vs last year" card: cameras and air
function controlCard(box, title, meta, wd, we, ev, days, unit, digits, cams = true) {
  const c = card(box, title, meta), ly = lyOf(wd), A = weekAxis(cams);
  nowLine(c, t("thisweek", {v: ""}).replace(/[:：].*$/, ""), num(wd[L], digits), unit || t("perday"));
  const ss = [{name: t("s_wd"), color: "var(--s1)", vals: wd, unit, digits}, {name: t("s_we"), color: "var(--s2)", vals: we, unit, digits}, {name: t("s_ly"), color: "var(--ly)", vals: ly, unit, digits}];
  c.appendChild(chart(c, ss, {axis: A, aria: title, extra: i => { const x = []; if (days && days[i] != null) x.push(t("s_days") + ": " + days[i] + "/5"); if (ev && ev[i] != null) x.push(t("s_ev") + ": " + num(ev[i], digits)); return x; }}));
  const rows = []; for (let i = L; i >= A.lo; i--) rows.push([W[i].w, num(wd[i], digits), num(we[i], digits), ev ? num(ev[i], digits) : "", num(ly[i], digits), days && days[i] != null ? String(days[i]) : "–"]);
  c.appendChild(tableView([t("wk"), t("s_wd"), t("s_we"), ev ? t("s_ev") : "", t("s_ly"), t("s_days")], rows));
}

function renderTiles() {
  const box = document.getElementById("tiles"); box.replaceChildren();
  const all = D.groups.flatMap(g => g.measures);
  D.tiles.forEach(id => { const mm = all.find(x => x.id === id); if (!mm) return;
    const v = mm.wd[L], j = lyIdx(L), ly = j == null ? null : mm.wd[j];
    const tile = el("div", {class: "tile", "data-sec": "counts"}); tile.appendChild(el("div", {class: "l", "data-ico": ICON.counts}, mm[lang]));
    const vv = el("div", {class: "v"}, num(v)); vv.appendChild(el("span", {class: "u"}, " " + t("perday"))); tile.appendChild(vv);
    let d; if (v == null) d = t("nodata"); else if (ly == null) d = t("noly");
    else { const p = (v / ly - 1) * 100; d = (p >= 0 ? "▲ +" : "▼ −") + Math.abs(p).toFixed(0) + "% " + t("vsly"); }
    tile.appendChild(el("div", {class: "d"}, d));
    if (mm.days[L] != null && mm.days[L] < 5) tile.appendChild(el("div", {class: "d"}, t("days", {n: mm.days[L]})));
    box.appendChild(tile); });
  const lb = document.getElementById("liveTiles"); lb.replaceChildren();
  const air = D.air[0]; if (air) { const v = air.wd[L], j = lyIdx(L), ly = j == null ? null : air.wd[j];
    const tile = el("div", {class: "tile", "data-sec": "air"}); tile.appendChild(el("div", {class: "l", "data-ico": ICON.air}, air[lang]));
    const vv = el("div", {class: "v"}, num(v)); vv.appendChild(el("span", {class: "u"}, " µg/m³")); tile.appendChild(vv);
    tile.appendChild(el("div", {class: "d"}, v == null || ly == null ? t("noly") : ((v / ly - 1) * 100 >= 0 ? "▲ +" : "▼ −") + Math.abs((v / ly - 1) * 100).toFixed(0) + "% " + t("vsly")));
    lb.appendChild(tile); }
  D.live_tiles.forEach(x => { const tile = el("div", {class: "tile", "data-sec": "times"}); tile.appendChild(el("div", {class: "l", "data-ico": ICON.times}, x[lang]));
    const vv = el("div", {class: "v"}, num(x.v)); vv.appendChild(el("span", {class: "u"}, " " + t("sec"))); tile.appendChild(vv);
    tile.appendChild(el("div", {class: "d"}, t("last7", {n: num(x.n)}))); lb.appendChild(tile); });
}

function renderCounts() {
  const box = document.getElementById("groups"); box.replaceChildren();
  D.groups.forEach(g => { box.appendChild(el("h3", {class: "group"}, g[lang])); const grid = el("div", {class: "grid"}); box.appendChild(grid);
    g.measures.forEach(mm => controlCard(grid, mm[lang], t("camMeta", {c: mm.cam, l: mm.lines.join(" + "), ty: t("ty_" + mm.type)}), mm.wd, mm.we, mm.ev, mm.days, "", 0)); });
}

const MIN_DAYS = 3;  // a daily chart needs at least this many days; before that, show the figures
function daysWith(arrs, A) { let n = 0; for (let i = A.lo; i <= A.hi; i++) if (arrs.some(a => a[i] != null)) n++; return n; }
function lastIdx(arrs, A) { for (let i = A.hi; i >= A.lo; i--) if (arrs.some(a => a[i] != null)) return i; return null; }
function dayLabel(i) { return dfmt(DD[i], {weekday: "short", day: "numeric", month: "short"}) + (DD[i] === D.today ? " · " + t("partial") : ""); }
function statBlock(c, i, items, have) {
  if (i != null) c.appendChild(el("div", {class: "meta"}, dayLabel(i)));
  const w = el("div", {class: "stat"});
  items.forEach(([k, v, u]) => { const b = el("div"); const vv = el("div", {class: "v"}, v); if (u) vv.appendChild(el("span", {class: "u"}, " " + u)); b.appendChild(vv); b.appendChild(el("div", {class: "k"}, k)); w.appendChild(b); });
  c.appendChild(w);
  c.appendChild(el("p", {class: "soon"}, t("soon", {k: MIN_DAYS, n: have})));
}

function renderTimes() {
  const A = dayAxis();
  [["bus", "timesBus"], ["bt", "timesBt"]].forEach(([kind, id]) => {
    const box = document.getElementById(id); box.replaceChildren();
    const list = D.times.filter(s => s.kind === kind);
    if (!list.length || !DD.length) { box.appendChild(el("p", {class: "empty"}, t("none"))); return; }
    list.forEach(s => {
      const c = card(box, s[lang], s.kind === "bus" ? t("busMeta", {len: num(s.len_m)}) : t("btMeta", {p: s.pair.replace("->", " → ")}));
      const wd = s.v.map((v, i) => isWeekday(DD[i]) ? v : null), we = s.v.map((v, i) => isWeekday(DD[i]) ? null : v);
      const have = daysWith([s.v], A);
      if (have < MIN_DAYS) { const i = lastIdx([s.v], A);
        statBlock(c, i, [[t("median") + " 09–17", i == null ? "–" : num(s.v[i]), t("sec")], [t(s.kind === "bus" ? "nBus" : "n"), i == null ? "–" : num(s.n[i])]], have);
      } else {
      const lastWd = [...wd].reverse().find(v => v != null);
      nowLine(c, t("median") + " (" + t("s_wd").toLowerCase() + ")", num(lastWd), t("sec"));
      c.appendChild(chart(c, [{name: t("s_wd"), color: "var(--s1)", vals: wd, unit: t("sec"), connect: true}, {name: t("s_we"), color: "var(--s2)", vals: we, unit: t("sec"), connect: true}],
        {axis: A, aria: s[lang], extra: i => s.n[i] != null ? [t("n") + ": " + num(s.n[i])] : []}));
      }
      const rows = []; for (let i = A.hi; i >= A.lo; i--) if (s.v[i] != null) rows.push([dfmt(DD[i], {weekday: "short", day: "numeric", month: "short"}), num(s.v[i]), num(s.n[i])]);
      c.appendChild(tableView([t("day"), t("median") + " (" + t("sec") + ")", t("n")], rows));
    });
  });
}

function renderLive() {
  const box = document.getElementById("live"); box.replaceChildren(); const A = dayAxis();
  if (!DD.length) { box.appendChild(el("p", {class: "empty"}, t("none"))); return; }
  const z = D.waze;
  if (z.jam) { const c = card(box, t("wazeTitle"), t("wazeMeta", {km: num(D.waze_km, 1), c: D.centre.join(", ")}));
    const have = daysWith([z.jam], A);
    if (have < MIN_DAYS) { const i = lastIdx([z.jam], A);
      statBlock(c, i, [[t("jam"), i == null ? "–" : num(z.jam[i])], [t("closed"), i == null ? "–" : num(z.closed[i])], [t("other"), i == null ? "–" : num(z.other[i])]], have);
    } else {
    c.appendChild(miniLegend([[t("jam"), "var(--s1)"], [t("closed"), "var(--s2)"], [t("other"), "var(--s3)"]]));
    c.appendChild(chart(c, [{name: t("jam"), color: "var(--s1)", vals: z.jam}, {name: t("closed"), color: "var(--s2)", vals: z.closed}, {name: t("other"), color: "var(--s3)", vals: z.other}], {axis: A, aria: t("wazeTitle")}));
    }
    const rows = (z.streets || []).map(([s, n]) => [s, num(n)]);
    const det = tableView([t("streets"), t("alerts")], rows); det.querySelector("summary").textContent = t("streets"); c.appendChild(det); }
  const b = D.bike;
  if (b.moves) { const c = card(box, t("bikeTitle"), t("bikeMeta", {s: b.stations, n: num(b.now)}));
    const have = daysWith([b.moves], A);
    if (have < MIN_DAYS) { const i = lastIdx([b.moves], A);
      statBlock(c, i, [[t("moves"), i == null ? "–" : num(b.moves[i])], [t("availNow"), num(b.now)]], have);
    } else c.appendChild(chart(c, [{name: t("moves"), color: "var(--s1)", vals: b.moves}], {axis: A, aria: t("bikeTitle")}));
    const rows = []; for (let i = A.hi; i >= A.lo; i--) if (b.moves[i] != null) rows.push([dfmt(DD[i], {weekday: "short", day: "numeric", month: "short"}), num(b.moves[i])]);
    c.appendChild(tableView([t("day"), t("moves")], rows)); }
}

function renderAir() {
  const box = document.getElementById("air"); box.replaceChildren();
  if (!D.air.length) { box.appendChild(el("p", {class: "empty"}, t("none"))); return; }
  D.air.forEach(a => controlCard(box, a[lang], t("aqMeta", {st: a.station, p: a.pollutant}), a.wd, a.we, null, null, "µg/m³", 1, false));
}

function renderParking() {
  const box = document.getElementById("parking"); if (!box) return; box.replaceChildren();
  if (!D.parking || !D.parking.length) { box.appendChild(el("p", {class: "empty"}, t("none"))); return; }
  D.parking.forEach(p => controlCard(box, p[lang], t("parkMeta", {n: p.sensors}), p.wd, p.we, p.ev, p.days, "%", 0, false));
}
let profDay = localStorage.getItem("mk-parkday") || "wd";
function renderParkProfile() {
  const box = document.getElementById("parkprof"); if (!box) return; box.replaceChildren();
  const P = D.park_profile; if (!P || !P.periods || !P.periods.w8) { box.appendChild(el("p", {class: "empty"}, t("none"))); return; }
  const PER = [["w8", "var(--s1)"], ["p8", "var(--s2)"], ["w8ly", "var(--ly)"]].filter(([k]) => P.periods[k]);
  const f = d => dfmt(d, {day: "numeric", month: "short", year: "numeric"});
  const bar = el("div", {class: "mapbar"}); box.appendChild(bar);
  const lg = el("div", {class: "meta"}); bar.appendChild(lg);
  PER.forEach(([k]) => lg.appendChild(el("div", null, t("prof_" + k) + ": " + f(P.periods[k].from) + " – " + f(P.periods[k].to))));
  const tg = el("div", {class: "range", role: "group", "aria-label": t("profTitle")}); bar.appendChild(tg);
  [["wd", t("d_wd")], ["sat", t("d_sat")], ["sun", t("d_sun")]].forEach(([k, txt]) => { const b = el("button", {"aria-pressed": profDay === k}, txt);
    b.addEventListener("click", () => { profDay = k; localStorage.setItem("mk-parkday", k); renderParkProfile(); }); tg.appendChild(b); });
  const grid = el("div", {class: "grid"}); box.appendChild(grid);
  const hh = i => String(i).padStart(2, "0") + ":00–" + String(i + 1).padStart(2, "0") + ":00";
  const A = {lo: 0, hi: 23, hourly: true, date: i => i, head: hh, gap: () => false, note: () => null, trial: -1};
  P.zones.forEach(zn => {
    const c = card(grid, zn[lang], t("parkMeta", {n: zn.sensors}) + " · " + t("d_" + profDay));
    const ss = PER.map(([k, col]) => ({name: t("prof_" + k), color: col, vals: (P.periods[k].zones[zn.z] || {})[profDay] || [], unit: "%", digits: 0}));
    c.appendChild(miniLegend(ss.map(s => [s.name, s.color])));
    c.appendChild(chart(c, ss, {axis: A, aria: zn[lang] + " · " + t("profTitle") + " · " + t("d_" + profDay), ymax: 100}));
    const rows = []; for (let i = 0; i < 24; i++) rows.push([hh(i), ...ss.map(s => num(s.vals[i], 0))]);
    c.appendChild(tableView([t("hour"), ...ss.map(s => s.name)], rows)); });
}
function renderNoise() {
  const box = document.getElementById("noise"); if (!box) return; box.replaceChildren();
  if (!D.noise || !D.noise.length) { box.appendChild(el("p", {class: "empty"}, t("none"))); return; }
  D.noise.forEach(p => controlCard(box, t("noiseCard", {s: p[lang]}), t("noiseMeta", {id: p.station.replace("AirQ", "")}), p.wd, p.we, p.ev, p.days, "dB", 1, false));
}

function renderWeather() {
  const box = document.getElementById("weather"); box.replaceChildren(); const A = weekAxis(false);
  [["temp", "°C", 1], ["rain", "mm", 1]].forEach(([k, unit, dg]) => { const v = D.weather[k]; if (!v) return;
    const c = card(box, t(k), t("omMeta", {c: D.centre.join(", ")})); c.appendChild(miniLegend([[t("tyear"), "var(--s1)"], [t("lyear"), "var(--ly)"]]));
    const ly = lyOf(v);
    c.appendChild(chart(c, [{name: t("tyear"), color: "var(--s1)", vals: v, unit, digits: dg}, {name: t("lyear"), color: "var(--ly)", vals: ly, unit, digits: dg}], {axis: A, aria: t(k)}));
    const rows = []; for (let i = L; i >= A.lo; i--) rows.push([W[i].w, num(v[i], dg), num(ly[i], dg)]);
    c.appendChild(tableView([t("wk"), t("tyear"), t("lyear")], rows)); });
}

let mapView = localStorage.getItem("mk-map") === "all" ? "all" : "near";
function mkShape(kind, size, o) {
  // kind: cam | bt | det | air | bike | park ; o: {hollow, dashed}
  const r = size, g = sv("g", {});
  const col = {cam: "var(--s1)", bt: "var(--s2)", det: "var(--s3)", air: "var(--ink2)", bike: "var(--ink2)", park: "var(--ink2)"}[kind];
  const fill = o.hollow ? "var(--surface)" : col, sw = o.sw || Math.max(r * 0.28, 0.1);
  let e;
  if (kind === "bt") e = sv("path", {d: `M0,${-r * 1.25}L${r * 1.25},0L0,${r * 1.25}L${-r * 1.25},0Z`});
  else if (kind === "det") e = sv("rect", {x: -r, y: -r, width: 2 * r, height: 2 * r});
  else if (kind === "air") e = sv("path", {d: `M0,${-r * 1.3}L${r * 1.2},${r * 0.9}L${-r * 1.2},${r * 0.9}Z`});
  else e = sv("circle", {r});
  e.setAttribute("fill", kind === "bike" ? "var(--surface)" : fill);
  e.setAttribute("stroke", kind === "park" ? "none" : (kind === "bike" ? col : (o.hollow ? col : "var(--surface)")));
  e.setAttribute("stroke-width", kind === "bike" ? sw * 1.4 : sw);
  if (o.dashed) e.setAttribute("stroke-dasharray", `${r * 0.5} ${r * 0.35}`);
  if (o.dashed && !o.hollow) { e.setAttribute("stroke", "var(--ink)"); e.setAttribute("fill-opacity", "0.55"); }
  e.classList.add("hit"); g.appendChild(e); return g;
}
function swatch(kind, o) { const s = sv("svg", {width: 16, height: 16, viewBox: "-8 -8 16 16", "aria-hidden": "true"}); s.appendChild(mkShape(kind, kind === "park" ? 2.5 : 5, Object.assign({sw: 1.4}, o || {}))); return s; }
function lineSwatch(color, w, dash) { const s = sv("svg", {width: 22, height: 10, "aria-hidden": "true"}); s.appendChild(sv("line", Object.assign({x1: 1, y1: 5, x2: 21, y2: 5, stroke: color, "stroke-width": w, "stroke-linecap": "round"}, dash ? {"stroke-dasharray": dash} : {}))); return s; }

function renderMap() {
  const box = document.getElementById("map"); if (!box) return; box.replaceChildren();
  const M = D.map; if (!M) { box.appendChild(el("p", {class: "empty"}, t("none"))); return; }
  const L_ = M.loc;
  const bar = el("div", {class: "mapbar"}); box.appendChild(bar);
  const lg = el("div", {class: "maplg"}); bar.appendChild(lg);
  [[swatch("cam"), t("lg_cam")], [swatch("cam", {dashed: true}), t("lg_camApprox")], [swatch("cam", {hollow: true}), t("lg_standby")],
   [swatch("bt"), t("lg_bt")], [swatch("det", {hollow: true}), t("lg_det")], [swatch("air"), t("lg_air")],
   [swatch("bike"), t("lg_bike")], [swatch("park"), t("lg_park")],
   [lineSwatch("var(--seg)", 5), t("lg_trial")], [lineSwatch("var(--seg2)", 4), t("lg_south")], [lineSwatch("var(--ink2)", 1.5, "4 3"), t("lg_waze")]]
    .forEach(([sw, txt]) => { const sp = el("span"); sp.appendChild(sw); sp.appendChild(document.createTextNode(txt)); lg.appendChild(sp); });
  const tg = el("div", {class: "range", role: "group", "aria-label": t("mapTitle")}); bar.appendChild(tg);
  [["near", t("mapNear")], ["all", t("mapAll")]].forEach(([k, txt]) => { const b = el("button", {"aria-pressed": mapView === k}, txt);
    b.addEventListener("click", () => { mapView = k; localStorage.setItem("mk-map", k); renderMap(); }); tg.appendChild(b); });

  const V = mapView === "near" ? [-1000, -820, 1000, 1020] : [-2150, -1800, 1900, 1700];   // x0, y0, x1, y1 (metres)
  const Wm = V[2] - V[0], Hm = V[3] - V[1];
  const wrap = el("div", {class: "mapwrap"}); box.appendChild(wrap);
  const k = Math.min(wrap.clientWidth || 900, 980) / Wm;            // px per metre
  const P = px => px / k;                                             // px -> metres
  const svg = sv("svg", {viewBox: `${V[0]} ${-V[3]} ${Wm} ${Hm}`, role: "img", "aria-label": t("mapTitle")});
  wrap.appendChild(svg);
  const inView = (x, y, pad) => x >= V[0] - pad && x <= V[2] + pad && y >= V[1] - pad && y <= V[3] + pad;
  const path = pts => "M" + pts.map(([x, y]) => x + "," + (-y)).join("L");
  // streets
  const cls = [["var(--road0)", 4], ["var(--road1)", 2.6], ["var(--road2)", 1.6], ["var(--road1)", 2]];
  [2, 1, 3, 0].forEach(ci => { const d = M.roads[ci].map(path).join(""); if (!d) return;
    svg.appendChild(sv("path", Object.assign({d, fill: "none", stroke: cls[ci][0], "stroke-width": P(cls[ci][1]), "stroke-linecap": "round", "stroke-linejoin": "round"}, ci === 3 ? {"stroke-dasharray": `${P(3)} ${P(2)}`} : {}))); });
  M.walls.forEach(w => svg.appendChild(sv("path", {d: path(w), fill: "none", stroke: "var(--wall)", "stroke-width": P(7), "stroke-linecap": "round"})));
  // Waze radius
  svg.appendChild(sv("circle", {cx: 0, cy: 0, r: L_.waze_radius_m, fill: "none", stroke: "var(--ink2)", "stroke-width": P(1.2), "stroke-dasharray": `${P(5)} ${P(4)}`, opacity: 0.7}));
  // Makariou segments
  if (M.segs.makariou_south) svg.appendChild(sv("path", {d: path(M.segs.makariou_south), fill: "none", stroke: "var(--seg2)", "stroke-width": P(5), "stroke-linecap": "round"}));
  if (M.segs.makariou_north) svg.appendChild(sv("path", {d: path(M.segs.makariou_north), fill: "none", stroke: "var(--seg)", "stroke-width": P(7), "stroke-linecap": "round"}));
  // street labels
  const fs = P(11);
  M.labels.forEach(l => { if (!inView(l.x, l.y, 0)) return;
    const tx = sv("text", {x: l.x, y: -l.y, "font-size": fs, "text-anchor": "middle", "dominant-baseline": "middle", fill: "var(--ink2)",
      transform: `rotate(${l.a} ${l.x} ${-l.y})`, "paint-order": "stroke", stroke: "var(--surface)", "stroke-width": P(3), "stroke-linejoin": "round"});
    tx.textContent = l.t; svg.appendChild(tx); });
  const trialLbl = M.segs.makariou_north ? M.segs.makariou_north[Math.floor(M.segs.makariou_north.length / 2)] : null;

  // points: build a list, then cluster cameras that overlap at this scale
  const tip = el("div", {class: "tip"}); wrap.appendChild(tip);
  const pts = [];
  (L_.parking || []).forEach(p => pts.push({kind: "park", x: p.x, y: p.y, title: t("lg_park"), lines: [p.id], quiet: true}));
  (L_.bikes || []).forEach(p => pts.push({kind: "bike", x: p.x, y: p.y, title: "nextbike: " + p.name, lines: [t("bikeWhat")]}));
  (L_.air || []).forEach(p => pts.push({kind: "air", x: p.x, y: p.y, title: p[lang] || p.en, lines: [t("aqWhat"), t("posExact")]}));
  (L_.smartsense || []).forEach(p => pts.push({kind: "air", x: p.x, y: p.y, title: "Smart Nicosia " + (p.station || p.id), lines: [t("ssWhat"), t("posExact")]}));
  (L_.bluetooth || []).forEach(p => pts.push({kind: "bt", x: p.x, y: p.y, title: t("btSensor", {id: p.id}) + " · " + (lang === "el" ? p.el : p.en), lines: [t("btWhat"), t("posExact")]}));
  if (L_.detector) pts.push({kind: "det", x: L_.detector.x, y: L_.detector.y, hollow: M.standby.detector !== "active", title: t("sb_detector"),
    lines: [t("sbg_detector"), M.standby.detector === "active" ? t("st_active") : t("sbs_detector_waiting"), t("posExact")]});
  const cams = L_.cameras.map(c => ({kind: "cam", x: c.x, y: c.y, ids: c.cams, c}));
  const R = P(7), used = new Set(), clusters = [];
  cams.forEach((a, i) => { if (used.has(i)) return; const cl = [a]; used.add(i);
    cams.forEach((b, j) => { if (!used.has(j) && Math.hypot(a.x - b.x, a.y - b.y) < R * 2.2) { cl.push(b); used.add(j); } }); clusters.push(cl); });
  clusters.forEach(cl => {
    const x = cl.reduce((s_, q) => s_ + q.x, 0) / cl.length, y = cl.reduce((s_, q) => s_ + q.y, 0) / cl.length;
    const allExact = cl.every(q => q.c.exact);
    const stand = cl.every(q => q.c.cams[0] === 83 ? D.map.standby.cam83 !== "active" : q.c.cams[0] === 121);
    const lines = [];
    cl.forEach(q => { const c = q.c, id = c.cams[0];
      lines.push("▸ " + t("camN", {c: id}) + " · " + c.name);
      (c.uses.length ? c.uses : [{el: t("camNoUse"), en: t("camNoUse")}]).forEach(u => lines.push("   " + u[lang]));
      if (id === 83 && D.map.standby.cam83 !== "active") lines.push("   ⏸ " + t("sbs_cam83_waiting", {last: "22 Οκτ 2026"}).split("·")[0]);
      lines.push("   " + (c.exact ? t("posExact") : t("posApprox", {how: lang === "el" ? c.how_el : c.how_en}))); });
    pts.push({kind: "cam", x, y, dashed: !allExact && !stand, hollow: stand, label: cl.map(q => q.c.cams[0]).sort((a, b) => a - b).join(", "),
              title: lang === "el" ? cl[0].c.where_el : cl[0].c.where_en, lines});
  });
  const order = {park: 0, bike: 1, air: 2, bt: 3, det: 4, cam: 5};
  pts.sort((a, b) => order[a.kind] - order[b.kind]);
  const show = (p, gx, gy) => {
    tip.replaceChildren(el("div", {class: "t"}, p.title));
    p.lines.forEach(l => tip.appendChild(el("div", {style: "white-space:pre-wrap"}, l)));
    tip.style.display = "block";
    const W_ = wrap.clientWidth, sx = (gx - V[0]) * (W_ / Wm), sy = (V[3] - gy) * (W_ / Wm);
    tip.style.left = Math.max(4, Math.min(W_ - tip.offsetWidth - 4, sx + 12)) + "px";
    tip.style.top = Math.max(4, sy - tip.offsetHeight - 10) + "px";
  };
  const hide = () => { tip.style.display = "none"; };
  pts.forEach(p => { if (!inView(p.x, p.y, P(10))) return;
    const size = p.kind === "park" ? P(1.8) : p.kind === "bike" ? P(3.6) : P(6);
    const g = mkShape(p.kind, size, {hollow: p.hollow, dashed: p.dashed});
    g.setAttribute("transform", `translate(${p.x} ${-p.y})`);
    if (!p.quiet) { g.classList.add("mk"); g.setAttribute("tabindex", "0"); g.setAttribute("role", "button"); g.setAttribute("aria-label", p.title + ". " + p.lines.join(". "));
      g.appendChild(sv("circle", {r: Math.max(size * 1.8, P(11)), fill: "transparent"}));
      g.addEventListener("mouseenter", () => show(p, p.x, p.y)); g.addEventListener("mouseleave", hide);
      g.addEventListener("focus", () => show(p, p.x, p.y)); g.addEventListener("blur", hide);
      g.addEventListener("click", ev => { ev.stopPropagation(); tip.style.display === "block" && tip.firstChild && tip.firstChild.textContent === p.title ? hide() : show(p, p.x, p.y); }); }
    svg.appendChild(g);
    if (p.label && mapView === "near") { const tx = sv("text", {x: p.x + P(9), y: -p.y + P(4), "font-size": P(11.5), "font-weight": 600, fill: "var(--ink)",
        "paint-order": "stroke", stroke: "var(--surface)", "stroke-width": P(3), "stroke-linejoin": "round"}); tx.textContent = p.label; svg.appendChild(tx); }
  });
  if (trialLbl && inView(trialLbl[0], trialLbl[1], 0)) { const tx = sv("text", {x: trialLbl[0] + P(14), y: -trialLbl[1] - P(14), "font-size": P(12.5), "font-weight": 700, fill: "var(--ink)",
      "paint-order": "stroke", stroke: "var(--surface)", "stroke-width": P(3.5), "stroke-linejoin": "round"}); tx.textContent = t("lg_trialShort"); svg.appendChild(tx); }
  svg.addEventListener("click", hide);
  // scale bar + attribution
  const sb_ = sv("g", {}), x0 = V[0] + P(14), y0 = -V[1] - P(16), len = mapView === "near" ? 200 : 500;
  sb_.appendChild(sv("line", {x1: x0, y1: y0, x2: x0 + len, y2: y0, stroke: "var(--ink2)", "stroke-width": P(2)}));
  const st_ = sv("text", {x: x0, y: y0 - P(5), "font-size": P(10.5), fill: "var(--ink2)"}); st_.textContent = len + " μ."; sb_.appendChild(st_); svg.appendChild(sb_);
  const at = sv("text", {x: V[2] - P(8), y: -V[1] - P(8), "font-size": P(10), fill: "var(--ink2)", "text-anchor": "end"}); at.textContent = "© OpenStreetMap contributors"; svg.appendChild(at);
  box.appendChild(el("p", {class: "mapnote"}, t("mapNote", {n: (L_.parking || []).length})));
  // table view
  const rows = [];
  L_.cameras.forEach(c => rows.push([t("lg_cam"), t("camN", {c: c.cams[0]}) + " · " + c.name, (c.uses.map(u => u[lang]).join("; ") || t("camNoUse")), c.exact ? t("posExactShort") : t("posApproxShort")]));
  (L_.bluetooth || []).forEach(p => rows.push([t("lg_bt"), p.id + " · " + (lang === "el" ? p.el : p.en), t("btWhat"), t("posExactShort")]));
  if (L_.detector) rows.push([t("lg_det"), t("sb_detector"), t("sbg_detector"), t("posExactShort")]);
  (L_.air || []).forEach(p => rows.push([t("lg_air"), p[lang] || p.en, t("aqWhat"), t("posExactShort")]));
  (L_.smartsense || []).forEach(p => rows.push([t("lg_air"), "Smart Nicosia " + (p.station || p.id), t("ssWhat"), t("posExactShort")]));
  (L_.bikes || []).forEach(p => rows.push([t("lg_bike"), p.name, t("bikeWhat"), t("posExactShort")]));
  const tv = tableView([t("mType"), t("mName"), t("mWhat"), t("mPos")], rows); box.appendChild(tv);
  tv.querySelectorAll("td").forEach(td => td.classList.add("txt"));
}

function renderStandby(box) {
  if (!D.standby || !D.standby.length) return;
  const c = card(box, t("sbTitle"), t("sbMeta")); c.classList.add("wide");
  const tb = el("table", {class: "sbt"}), hr = el("tr");
  [t("sbSrc"), t("sbGives"), t("sbStatus"), t("sbChecked")].forEach(h => hr.appendChild(el("th", {}, h)));
  tb.appendChild(hr);
  const ICO = {waiting: "⏸ ", active: "▶ ", broken: "⚠ "};
  D.standby.forEach(s => {
    const tr = el("tr");
    tr.appendChild(el("td", {}, t("sb_" + s.id)));
    tr.appendChild(el("td", {}, t("sbg_" + s.id)));
    let st = t("sbs_" + s.id + "_" + s.status, {last: s.last ? dfmt(s.last, {day: "numeric", month: "short", year: "numeric"}) : "–",
                                               first: s.first ? dfmt(s.first, {day: "numeric", month: "short", year: "numeric"}) : "–"});
    if (st.startsWith("sbs_")) st = t("st_" + s.status);
    tr.appendChild(el("td", {}, ICO[s.status] + st));
    tr.appendChild(el("td", {}, dfmt(s.checked, {day: "numeric", month: "short"})));
    tb.appendChild(tr);
  });
  const wrap = el("div", {class: "tablewrap", style: "max-height:none"}); wrap.appendChild(tb); c.appendChild(wrap);
  c.appendChild(el("p", {class: "soon"}, t("sbFoot")));
}

function renderQuality() {
  const box = document.getElementById("quality"); box.replaceChildren();
  let A = weekAxis(), c = card(box, t("compTitle"));
  c.appendChild(chart(c, [{name: t("compTitle"), color: "var(--s1)", vals: D.comp, unit: "%"}], {axis: A, aria: t("compTitle"), ymax: 100}));
  let rows = []; for (let i = L; i >= A.lo; i--) rows.push([W[i].w, num(D.comp[i])]);
  c.appendChild(tableView([t("wk"), "%"], rows));
  if (DD.length) { A = dayAxis(); c = card(box, t("recTitle"), t("recMeta"));
    const have = daysWith([D.rec], A);
    if (have < MIN_DAYS) { const i = lastIdx([D.rec], A); statBlock(c, i, [[t("hours"), i == null ? "–" : num(D.rec[i])]], have); }
    else c.appendChild(chart(c, [{name: t("hours"), color: "var(--s1)", vals: D.rec}], {axis: A, aria: t("recTitle")}));
    rows = []; for (let i = A.hi; i >= A.lo; i--) rows.push([dfmt(DD[i], {weekday: "short", day: "numeric", month: "short"}), num(D.rec[i])]);
    c.appendChild(tableView([t("day"), t("hours")], rows)); }
  renderStandby(box);
}

function renderNotes() {
  const box = document.getElementById("notes"); box.replaceChildren();
  D.notes.slice().sort((a, b) => b.from.localeCompare(a.from)).forEach(n => { const p = el("p");
    p.appendChild(el("span", {class: "when"}, dfmt(n.from, {day: "numeric", month: "short", year: "numeric"}) + (n.to && n.to !== n.from ? " – " + dfmt(n.to, {day: "numeric", month: "short", year: "numeric"}) : "") + " · " + n.src));
    p.appendChild(document.createTextNode(lang === "el" && n.text_el ? n.text_el : n.text)); box.appendChild(p); });
  D.roadworks.forEach(r => { const p = el("p");
    p.appendChild(el("span", {class: "when"}, t("roadworks") + " · " + dfmt(r.start, {day: "numeric", month: "short"}) + " – " + dfmt(r.end, {day: "numeric", month: "short", year: "numeric"})));
    p.appendChild(document.createTextNode(r.type.replace(/([a-z])([A-Z])/g, "$1 $2") + " · " + num(r.km, 1) + " " + t("km"))); box.appendChild(p); });
}

function render() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach(e => e.textContent = t(e.dataset.t));
  document.querySelectorAll("[data-lang]").forEach(b => b.setAttribute("aria-pressed", b.dataset.lang === lang));
  document.querySelectorAll("[data-range]").forEach(b => { b.textContent = t("r" + b.dataset.range); b.setAttribute("aria-pressed", +b.dataset.range === range); });
  document.getElementById("status").textContent = D.trial_start ? t("started", {d: dfmt(D.trial_start, {day: "numeric", month: "long", year: "numeric"})}) : t("before");
  const nav = document.getElementById("nav"); nav.replaceChildren();
  Object.entries(ICON).forEach(([k, ic]) => nav.appendChild(el("a", {href: "#s-" + k, "data-sec": k}, ic + " " + t("nav_" + k))));
  const a = W[L].start;
  document.getElementById("weekTitle").textContent = t("week", {w: W[L].w.split("-W")[1], a: dfmt(a), b: dfmt(addDays(a, 6), {day: "numeric", month: "short", year: "numeric"})});
  const lg = document.getElementById("legend"); lg.replaceChildren(...miniLegend([[t("s_wd"), "var(--s1)"], [t("s_we"), "var(--s2)"], [t("s_ly"), "var(--ly)"]]).childNodes);
  const base = "https://github.com/" + D.repo, dl = document.getElementById("dl"); dl.replaceChildren();
  [["dl1", base + "/raw/main/downloads/daily.csv"], ["dl2", base + "/raw/main/downloads/weekly.csv"], ["dl3", base + "/blob/main/reports/latest.md"], ["dl4", base + "#readme"]]
    .forEach(([k, h]) => dl.appendChild(el("a", {href: h}, t(k))));
  document.getElementById("updated").textContent = t("updated", {d: D.generated});
  renderSources(); renderTiles(); renderMap(); renderCounts(); renderParking(); renderParkProfile(); renderTimes(); renderLive(); renderAir(); renderNoise(); renderWeather(); renderQuality(); renderNotes();
}
document.querySelectorAll("[data-lang]").forEach(b => b.addEventListener("click", () => { lang = b.dataset.lang; localStorage.setItem("mk-lang", lang); render(); }));
document.querySelectorAll("[data-range]").forEach(b => b.addEventListener("click", () => { range = +b.dataset.range; localStorage.setItem("mk-range", range); render(); }));
let rt, lastW = innerWidth; window.addEventListener("resize", () => { if (innerWidth === lastW) return; lastW = innerWidth; clearTimeout(rt); rt = setTimeout(render, 150); });
render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
