"""One-page public dashboard: site/index.html (self-contained, data inlined; deployed to GitHub Pages).

  python analysis/dashboard.py            # reads downloads/weekly.csv, data/bus, data/bluetooth

Shows, for the last complete ISO week and the weeks before it:
  - headline tiles (weekday 09-17 per day vs the same week a year earlier)
  - every panel camera indicator as a small chart: weekdays 09-17 (car hours in the trial) against
    weekends 09-17 (control, no cars) and the same weeks a year earlier
  - bus travel time and car journey time (weekly medians, weekdays 09-17), once recorded
Greek first, English on a toggle. Definitions are those of downloads.py / scorecard.py / METHOD.md.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collect"))
from common import DATA, TZ, load_json  # noqa: E402

SITE = ROOT / "site"
REPO = os.environ.get("GITHUB_REPOSITORY", "mezzarr/makariou-open-data")
WINDOW_H = range(9, 17)
MIN_WEEKDAYS = 3  # a weekday average from fewer days is not shown

EL = {
    "N_cars_in_lpr": "Αυτοκίνητα που μπαίνουν (κάμερα πινακίδων, i-storm)",
    "N_cars_out_lpr": "Αυτοκίνητα που βγαίνουν (κάμερα πινακίδων, i-storm)",
    "N_cars_police": "Αυτοκίνητα στην είσοδο της πιλοτικής, από Αστυνομία (κάμερα 83, χωρίς δεδομένα από τα τέλη Οκτ. 2026)",
    "N_cars_mid": "Αυτοκίνητα, μέσο του τμήματος (Beer & Beer, και οι δύο κατευθύνσεις)",
    "N_buses_mid": "Λεωφορεία, μέσο του τμήματος (Beer & Beer)",
    "N_bikes_mid": "Ποδήλατα, μέσο του τμήματος (Beer & Beer)",
    "N_peds_istorm": "Πεζοί, πεζοδρόμιο i-storm (βόρειο άκρο)",
    "N_peds_arnaldas": "Πεζοί, πεζοδρόμιο Arnaldas",
    "N_peds_stasandrou": "Πεζοί, πεζοδρόμιο Στασάνδρου",
    "S_cars_ethnikis": "Αυτοκίνητα, Μακαρίου στην Εθνικής Φρουράς",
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
TILES = ["N_cars_in_lpr", "N_cars_mid", "N_peds_istorm", "N_bikes_mid"]


def week_label(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def weekday_window(df: pd.DataFrame, ts_col: str, hol: set) -> pd.DataFrame:
    ts = pd.to_datetime(df[ts_col])
    keep = (ts.dt.weekday < 5) & ts.dt.hour.isin(WINDOW_H) & ~ts.dt.date.isin(hol)
    out = df[keep].copy()
    out["week"] = ts[keep].dt.strftime("%G-W%V")
    return out


def main():
    panel = load_json(ROOT / "config" / "panel.json")
    cal = pd.read_csv(DATA / "context" / "calendar.csv", parse_dates=["date"])
    hol = set(cal.date.dt.date)
    today = dt.datetime.now(TZ).date()
    last_sunday = today - dt.timedelta(days=today.weekday() + 1)
    last_week = week_label(last_sunday)

    wk = pd.read_csv(ROOT / "downloads" / "weekly.csv", encoding="utf-8-sig")
    first = pd.to_datetime(wk.week_starts).min().date()
    weeks, d = [], first
    while d <= last_sunday:
        weeks.append({"w": week_label(d), "start": d.isoformat()})
        d += dt.timedelta(days=7)
    idx = {w["w"]: i for i, w in enumerate(weeks)}
    n = len(weeks)

    def series(x: pd.DataFrame, col: str, days_col: str | None = None, min_days: int = 1):
        out = [None] * n
        for r in x.itertuples():
            i = idx.get(r.week)
            v = getattr(r, col)
            if i is None or pd.isna(v):
                continue
            if days_col and getattr(r, days_col) < min_days:
                continue
            out[i] = round(float(v), 1)
        return out

    groups = []
    for ind in panel["camera_indicators"]:
        x = wk[wk.measure == ind["label"]]
        days = [None] * n
        for r in x.itertuples():
            if r.week in idx and not pd.isna(r.weekday_09_17_days_with_data):
                days[idx[r.week]] = int(r.weekday_09_17_days_with_data)
        m = {"id": ind["id"], "cam": ind["cam_id"], "el": EL.get(ind["id"], ind["label"]), "en": ind["label"],
             "wd": series(x, "weekday_09_17_avg_per_day", "weekday_09_17_days_with_data", MIN_WEEKDAYS),
             "we": series(x, "weekend_09_17_avg_per_day"),
             "ev": series(x, "weekday_19_22_avg_per_day", "weekday_19_22_days_with_data", MIN_WEEKDAYS),
             "days": days}
        g = next((g for g in groups if g["en"] == ind["group"]), None)
        if g is None:
            g = {"en": ind["group"], "el": GROUP_EL.get(ind["group"], ind["group"]), "measures": []}
            groups.append(g)
        g["measures"].append(m)

    times = []
    parts = [pd.read_csv(p) for p in (DATA / "bus").glob("traversals_*.csv")]
    if parts:
        t = weekday_window(pd.concat(parts, ignore_index=True), "enter_local", hol)
        for (seg, dr), lab in SEG.items():
            x = t[(t.segment == seg) & (t.direction == dr)].groupby("week").travel_s.agg(["median", "size"]).reset_index()
            times.append({"kind": "bus", "el": "Λεωφορεία: " + lab[0], "en": "Buses: " + lab[1],
                          "v": series(x, "median"), "n": series(x, "size")})
    parts = [pd.read_csv(p) for p in (DATA / "bluetooth").glob("*.csv")]
    if parts:
        b = pd.concat(parts, ignore_index=True)
        b = weekday_window(b[b.travel_time_s.notna()], "ts_local", hol)
        for pair, lab in panel["bluetooth_pairs"].items():
            x = b[b.pair == pair].groupby("week").travel_time_s.agg(["median", "size"]).reset_index()
            times.append({"kind": "bt", "el": "Αυτοκίνητα: " + BT_EL.get(pair, lab), "en": "Cars: " + lab,
                          "v": series(x, "median"), "n": series(x, "size")})

    gaps = []
    notes_p = DATA / "context" / "notes.csv"
    if notes_p.exists():
        for r in pd.read_csv(notes_p).itertuples():
            if r.type == "data_gap":
                gaps.append({"from": r.date_from, "to": r.date_to, "note": str(r.note).split(";")[0]})

    data = {"generated": dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M"), "last_week": last_week,
            "trial_start": panel.get("trial", {}).get("start_date"), "repo": REPO,
            "weeks": weeks, "groups": groups, "times": times, "gaps": gaps, "tiles": TILES}
    SITE.mkdir(exist_ok=True)
    html = TEMPLATE.replace("/*DATA*/", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    (SITE / "index.html").write_text(html, encoding="utf-8")
    print("wrote", SITE / "index.html", f"{len(html) / 1024:.0f} KB,", n, "weeks, last", last_week)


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
 --s1:#257de0;--s2:#f47230;--ly:#9c9c9c;--gap:#f1f1f1;--ring:rgba(11,11,11,.10);--tip:#ffffff;}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;
 --page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;
 --s1:#338ced;--s2:#e76624;--ly:#7a7a7a;--gap:#232323;--ring:rgba(255,255,255,.10);--tip:#232323;}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:16px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
h1{font-size:22px;margin:0 0 4px;font-weight:650}
h2{font-size:17px;margin:28px 0 10px;font-weight:650}
.sub{color:var(--ink2);margin:0}
.status{margin:14px 0 0;padding:10px 12px;border-radius:8px;background:var(--surface);box-shadow:0 0 0 1px var(--ring)}
.langs button,.range button{font:inherit;font-size:13px;padding:5px 10px;border:0;border-radius:6px;background:transparent;color:var(--ink2);cursor:pointer}
.langs,.range{display:inline-flex;gap:2px;padding:2px;border-radius:8px;background:var(--surface);box-shadow:0 0 0 1px var(--ring)}
.langs button[aria-pressed=true],.range button[aria-pressed=true]{background:var(--page);color:var(--ink);font-weight:600}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-top:14px}
.tile{background:var(--surface);border-radius:10px;padding:12px;box-shadow:0 0 0 1px var(--ring)}
.tile .l{font-size:13px;color:var(--ink2);min-height:2.6em}
.tile .v{font-size:28px;font-weight:600;margin-top:4px}
.tile .u{font-size:13px;color:var(--ink2);font-weight:400}
.tile .d{font-size:13px;color:var(--ink2);margin-top:2px}
.how{background:var(--surface);border-radius:10px;padding:12px 14px;box-shadow:0 0 0 1px var(--ring);margin-top:14px}
.how p{margin:4px 0}
.controls{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-top:24px;position:sticky;top:0;background:var(--page);padding:8px 0;z-index:5}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:13px;color:var(--ink2)}
.key{display:inline-block;width:16px;height:0;border-top:2px solid;vertical-align:middle;margin-right:6px}
.grid{display:grid;grid-template-columns:1fr;gap:10px}
@media (min-width:760px){.grid{grid-template-columns:1fr 1fr}}
.card{background:var(--surface);border-radius:10px;padding:12px 12px 6px;box-shadow:0 0 0 1px var(--ring);position:relative;min-width:0}
.card h3{font-size:14px;font-weight:600;margin:0}
.card .meta{font-size:12px;color:var(--ink2);margin:2px 0 4px}
.card .now{font-size:13px;color:var(--ink2);margin:0 0 2px}
.card .now b{color:var(--ink);font-size:15px}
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
.tablewrap{max-height:260px;overflow:auto}
.empty{color:var(--ink2);font-size:13px;padding:18px 0}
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

<h2 id="weekTitle"></h2>
<div class="tiles" id="tiles"></div>

<div class="how">
 <p><b data-t="howTitle"></b></p>
 <p data-t="how1"></p>
 <p data-t="how2"></p>
</div>

<div class="controls">
 <div class="legend" id="legend"></div>
 <div class="range" role="group" aria-label="Range">
  <button data-range="26"></button><button data-range="52"></button><button data-range="0"></button>
 </div>
</div>
<div id="groups"></div>

<h2 data-t="timesTitle"></h2>
<p class="sub" data-t="timesSub"></p>
<div class="grid" id="times" style="margin-top:10px"></div>

<h2 data-t="dlTitle"></h2>
<div class="dl" id="dl"></div>

<footer>
 <p data-t="neutral"></p>
 <p data-t="sources"></p>
 <p id="updated"></p>
</footer>
</div>
<script id="data" type="application/json">/*DATA*/</script>
<script>
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const T = {
 el:{title:"Λεωφόρος Μακαρίου: ανοικτά δεδομένα",
  subtitle:"Ανεξάρτητη, ανοικτή καταγραφή για να διαβάζουμε την πιλοτική επαναλειτουργία της Μακαρίου για ιδιωτικά αυτοκίνητα, εβδομάδα με εβδομάδα.",
  before:"Η πιλοτική εφαρμογή δεν έχει ξεκινήσει. Ό,τι βλέπετε εδώ είναι η εικόνα «πριν». Αυτοκίνητα θα επιτρέπονται στη Μακαρίου βόρεια, προς βορρά, Δευτέρα–Παρασκευή 09:00–17:00.",
  started:"Η πιλοτική εφαρμογή ξεκίνησε στις {d}. Αυτοκίνητα επιτρέπονται στη Μακαρίου βόρεια, προς βορρά, Δευτέρα–Παρασκευή 09:00–17:00.",
  week:"Εβδομάδα {w} · {a} – {b}", perday:"ανά ημέρα", vsly:"σε σχέση με την ίδια εβδομάδα πέρσι", nodata:"χωρίς δεδομένα",
  days:"{n} από 5 καθημερινές", noly:"χωρίς σύγκριση με πέρσι",
  howTitle:"Πώς διαβάζονται τα διαγράμματα",
  how1:"Η μπλε γραμμή είναι οι καθημερινές 09:00–17:00, δηλαδή οι ώρες που θα έχει αυτοκίνητα. Η πορτοκαλί είναι οι ίδιες ώρες τα Σαββατοκύριακα, χωρίς αυτοκίνητα: είναι η ομάδα ελέγχου. Η γκρι είναι οι ίδιες εβδομάδες πέρσι.",
  how2:"Αν η μπλε και η πορτοκαλί αλλάζουν μαζί, η αιτία είναι η εποχή, ο καιρός ή γενικότερη τάση, όχι η πιλοτική. Η επίδραση της πιλοτικής είναι η διαφορά ανάμεσά τους. Τα σημεία είναι μέσοι όροι ανά ημέρα, ανά εβδομάδα. Κενό στη γραμμή σημαίνει ότι η κάμερα δεν έστειλε δεδομένα.",
  s_wd:"Καθημερινές 09–17 (ώρες με αυτοκίνητα)", s_we:"Σαββατοκύριακο 09–17 (χωρίς αυτοκίνητα)", s_ly:"Καθημερινές 09–17, πέρσι",
  s_ev:"Καθημερινές 19–22", s_days:"Ημέρες", wk:"Εβδομάδα",
  r26:"6 μήνες", r52:"1 χρόνος", r0:"Όλα", table:"Πίνακας", cam:"Κάμερα {c}",
  thisweek:"Αυτή την εβδομάδα: {v} ανά ημέρα", gap:"Διακοπή δεδομένων",
  trialline:"Έναρξη πιλοτικής",
  timesTitle:"Χρόνοι διαδρομής", timesSub:"Διάμεσος χρόνος, καθημερινές 09–17. Λεωφορεία: από τις θέσεις τους ανά 30 δευτερόλεπτα. Αυτοκίνητα: αισθητήρες Bluetooth του Τμήματος Δημοσίων Έργων. Καταγράφονται από τις 17 Δεκ. 2026.",
  sec:"δευτ.", median:"Διάμεσος", n:"Μετρήσεις", collecting:"Η καταγραφή ξεκίνησε στις 17 Δεκ. 2026. Τα πρώτα εβδομαδιαία στοιχεία εμφανίζονται μόλις κλείσει η πρώτη πλήρης εβδομάδα.",
  dlTitle:"Κατεβάστε τα δεδομένα", dl1:"Ημερήσια (Excel)", dl2:"Εβδομαδιαία (Excel)", dl3:"Εβδομαδιαία αναφορά", dl4:"Μέθοδος και πηγές",
  neutral:"Το έργο δεν παίρνει θέση για την πιλοτική εφαρμογή και δεν συνδέεται με τον Δήμο Λευκωσίας ή άλλη αρχή. Οι δείκτες ορίστηκαν πριν από την έναρξή της.",
  sources:"Πηγές: Smart Nicosia, Δήμος Λευκωσίας (καταμετρήσεις καμερών) · Τμήμα Δημοσίων Έργων / Εθνικό Σημείο Πρόσβασης (θέσεις λεωφορείων, Bluetooth· CC BY 4.0) · Open-Meteo · © OpenStreetMap.",
  updated:"Ενημερώθηκε: {d}"},
 en:{title:"Makariou Avenue: open data",
  subtitle:"An independent, open record for reading the trial that lets private cars back onto Makariou, week by week.",
  before:"The trial has not started yet. What you see here is the “before” picture. Cars will be allowed on Makariou north, northbound, Monday–Friday 09:00–17:00.",
  started:"The trial started on {d}. Cars are allowed on Makariou north, northbound, Monday–Friday 09:00–17:00.",
  week:"Week {w} · {a} – {b}", perday:"per day", vsly:"vs the same week last year", nodata:"no data",
  days:"{n} of 5 weekdays", noly:"no comparison with last year",
  howTitle:"How to read the charts",
  how1:"The blue line is weekdays 09:00–17:00, the hours that will have cars. The orange line is the same hours at weekends, without cars: the control. The grey line is the same weeks a year earlier.",
  how2:"If blue and orange move together, the cause is the season, the weather or a wider trend, not the trial. The trial's effect is the gap between them. Points are averages per day, per week. A break in a line means the camera sent no data.",
  s_wd:"Weekdays 09–17 (hours with cars)", s_we:"Weekends 09–17 (no cars)", s_ly:"Weekdays 09–17, a year earlier",
  s_ev:"Weekdays 19–22", s_days:"Days", wk:"Week",
  r26:"6 months", r52:"1 year", r0:"All", table:"Table", cam:"Camera {c}",
  thisweek:"This week: {v} per day", gap:"Data outage",
  trialline:"Trial starts",
  timesTitle:"Journey times", timesSub:"Median time, weekdays 09–17. Buses: from their positions every 30 seconds. Cars: Public Works Bluetooth sensors. Recorded since 17 Dec 2026.",
  sec:"s", median:"Median", n:"Readings", collecting:"Recording started on 17 Dec 2026. The first weekly figures appear once the first full week has closed.",
  dlTitle:"Download the data", dl1:"Daily (Excel)", dl2:"Weekly (Excel)", dl3:"Weekly report", dl4:"Method and sources",
  neutral:"This project takes no position on the trial and is not affiliated with the Municipality of Nicosia or any other authority. Its indicators were fixed before the trial started.",
  sources:"Sources: Smart Nicosia, City of Nicosia (camera counts) · Public Works Department / National Access Point (bus positions, Bluetooth; CC BY 4.0) · Open-Meteo · © OpenStreetMap.",
  updated:"Updated: {d}"}
};
let lang = (localStorage.getItem("mk-lang") || (navigator.language || "el").slice(0, 2)) === "en" ? "en" : "el";
let range = +(localStorage.getItem("mk-range") || 52);
const t = (k, o) => { let s = T[lang][k] || k; for (const x in (o || {})) s = s.replace("{" + x + "}", o[x]); return s; };
const loc = () => lang === "el" ? "el-GR" : "en-GB";
const num = v => v == null ? "–" : Math.round(v).toLocaleString(loc());
const dfmt = (iso, o) => new Date(iso + "T12:00:00").toLocaleDateString(loc(), o || {day: "numeric", month: "short"});
const W = D.weeks, WI = Object.fromEntries(W.map((w, i) => [w.w, i]));
const lyIdx = i => { const [y, k] = W[i].w.split("-W"); const j = WI[(+y - 1) + "-W" + k]; return j == null ? null : j; };
const L = WI[D.last_week] != null ? WI[D.last_week] : W.length - 1;
const el = (tag, attrs, text) => { const e = document.createElement(tag); for (const a in (attrs || {})) e.setAttribute(a, attrs[a]); if (text != null) e.textContent = text; return e; };
const NS = "http://www.w3.org/2000/svg";
const sv = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const a in attrs) e.setAttribute(a, attrs[a]); return e; };
const gapWeeks = new Set();
D.gaps.forEach(g => W.forEach((w, i) => { const s = w.start, e = new Date(new Date(s).getTime() + 6 * 864e5).toISOString().slice(0, 10); if (e >= g.from && s <= g.to) gapWeeks.add(i); }));
const trialIdx = D.trial_start ? W.findIndex(w => { const e = new Date(new Date(w.start).getTime() + 6 * 864e5).toISOString().slice(0, 10); return e >= D.trial_start; }) : -1;

function niceMax(v) { if (!(v > 0)) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p; return 10 * p; }

function chart(card, seriesList, opts) {
  // seriesList: [{name, color, vals:[...aligned with W], unit}]
  const lo = range ? Math.max(0, L - range + 1) : 0, hi = L;
  const xs = []; for (let i = lo; i <= hi; i++) xs.push(i);
  const width = Math.max(280, card.clientWidth - 24), height = 170, m = {l: 40, r: 10, t: 8, b: 22};
  const pw = width - m.l - m.r, ph = height - m.t - m.b;
  let vmax = 0; seriesList.forEach(s => xs.forEach(i => { if (s.vals[i] != null) vmax = Math.max(vmax, s.vals[i]); }));
  const ymax = niceMax(vmax * 1.05);
  const X = i => m.l + (xs.length < 2 ? pw / 2 : (i - lo) / (hi - lo) * pw), Y = v => m.t + ph - v / ymax * ph;
  const svg = sv("svg", {viewBox: `0 0 ${width} ${height}`, height, role: "img", tabindex: 0,
    "aria-label": opts.aria});
  // outage bands
  const step = xs.length > 1 ? pw / (hi - lo) : pw;
  xs.forEach(i => { if (gapWeeks.has(i)) svg.appendChild(sv("rect", {x: X(i) - step / 2, y: m.t, width: step, height: ph, fill: "var(--gap)"})); });
  // grid + y labels
  for (let k = 0; k <= 3; k++) {
    const v = ymax * k / 3, y = Y(v);
    svg.appendChild(sv("line", {x1: m.l, x2: width - m.r, y1: y, y2: y, stroke: k ? "var(--grid)" : "var(--axis)", "stroke-width": 1}));
    const tx = sv("text", {x: m.l - 6, y: y + 4, "text-anchor": "end", class: "tick"}); tx.textContent = num(v); svg.appendChild(tx);
  }
  // x labels: first week of a month, thinned
  const monthsEvery = xs.length > 80 ? 6 : xs.length > 30 ? 3 : 1; let lastM = null, cnt = 0;
  xs.forEach(i => { const d = new Date(W[i].start + "T12:00:00"); const mk = d.getFullYear() * 12 + d.getMonth();
    if (mk !== lastM) { if (lastM !== null && (mk % monthsEvery === 0)) { const tx = sv("text", {x: X(i), y: height - 6, "text-anchor": "middle", class: "tick"});
      tx.textContent = d.toLocaleDateString(loc(), d.getMonth() === 0 || monthsEvery > 1 ? {month: "short", year: "2-digit"} : {month: "short"}); svg.appendChild(tx); cnt++; } lastM = mk; } });
  // trial start
  if (trialIdx >= lo && trialIdx <= hi) {
    svg.appendChild(sv("line", {x1: X(trialIdx), x2: X(trialIdx), y1: m.t, y2: m.t + ph, stroke: "var(--ink2)", "stroke-width": 1.5, "stroke-dasharray": "6 4"}));
    const tx = sv("text", {x: X(trialIdx) + 4, y: m.t + 10, class: "tick"}); tx.textContent = t("trialline"); svg.appendChild(tx);
  }
  // lines (last-year first, so it sits underneath)
  seriesList.slice().reverse().forEach(s => {
    let d = "", pen = false;
    xs.forEach(i => { const v = s.vals[i]; if (v == null) { pen = false; return; } d += (pen ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1); pen = true; });
    if (d) svg.appendChild(sv("path", {d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round"}));
    // isolated points get a dot
    xs.forEach(i => { const v = s.vals[i]; if (v == null) return; const p = s.vals[i - 1], n = s.vals[i + 1];
      if ((p == null || i === lo) && (n == null || i === hi)) svg.appendChild(sv("circle", {cx: X(i), cy: Y(v), r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2})); });
  });
  // end dot on the lead series
  const lead = seriesList[0]; if (lead.vals[hi] != null) svg.appendChild(sv("circle", {cx: X(hi), cy: Y(lead.vals[hi]), r: 4, fill: lead.color, stroke: "var(--surface)", "stroke-width": 2}));
  // hover layer
  const cross = sv("line", {y1: m.t, y2: m.t + ph, stroke: "var(--axis)", "stroke-width": 1, visibility: "hidden"}); svg.appendChild(cross);
  const dots = seriesList.map(s => { const c = sv("circle", {r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2, visibility: "hidden"}); svg.appendChild(c); return c; });
  const hit = sv("rect", {x: m.l, y: 0, width: pw, height, fill: "transparent"}); svg.appendChild(hit);
  const tip = el("div", {class: "tip"}); card.appendChild(tip);
  let cur = null;
  function show(i) {
    cur = i; cross.setAttribute("x1", X(i)); cross.setAttribute("x2", X(i)); cross.setAttribute("visibility", "visible");
    seriesList.forEach((s, k) => { const v = s.vals[i]; if (v == null) dots[k].setAttribute("visibility", "hidden"); else { dots[k].setAttribute("cx", X(i)); dots[k].setAttribute("cy", Y(v)); dots[k].setAttribute("visibility", "visible"); } });
    tip.replaceChildren();
    tip.appendChild(el("div", {class: "t"}, t("wk") + " " + W[i].w.split("-W")[1] + " · " + dfmt(W[i].start, {day: "numeric", month: "short", year: "numeric"})));
    seriesList.forEach(s => { const r = el("div", {class: "r"}); const k = el("span", {class: "key"}); k.style.borderColor = s.color; r.appendChild(k);
      r.appendChild(el("b", null, s.vals[i] == null ? "–" : num(s.vals[i]) + (s.unit ? " " + s.unit : ""))); r.appendChild(el("span", null, s.name)); tip.appendChild(r); });
    if (opts.extra) opts.extra(i).forEach(x => tip.appendChild(el("div", {class: "t"}, x)));
    if (gapWeeks.has(i)) tip.appendChild(el("div", {class: "t"}, t("gap")));
    tip.style.display = "block";
    const tw = tip.offsetWidth, x = X(i) + 12; tip.style.left = Math.min(Math.max(4, x + 12 + tw > card.clientWidth ? x - tw - 24 : x), card.clientWidth - tw - 4) + "px";
    tip.style.top = (svg.offsetTop + 6) + "px";
  }
  function hide() { cur = null; cross.setAttribute("visibility", "hidden"); dots.forEach(d => d.setAttribute("visibility", "hidden")); tip.style.display = "none"; }
  hit.addEventListener("pointermove", e => { const r = svg.getBoundingClientRect(); const px = (e.clientX - r.left) * width / r.width;
    const i = Math.round(lo + (px - m.l) / pw * (hi - lo)); show(Math.min(hi, Math.max(lo, i))); });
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

function camSeries(mm) {
  return [{name: t("s_wd"), color: "var(--s1)", vals: mm.wd},
          {name: t("s_we"), color: "var(--s2)", vals: mm.we},
          {name: t("s_ly"), color: "var(--ly)", vals: W.map((_, i) => { const j = lyIdx(i); return j == null ? null : mm.wd[j]; })}];
}

function renderTiles() {
  const box = document.getElementById("tiles"); box.replaceChildren();
  const all = D.groups.flatMap(g => g.measures);
  D.tiles.forEach(id => { const mm = all.find(x => x.id === id); if (!mm) return;
    const v = mm.wd[L], j = lyIdx(L), ly = j == null ? null : mm.wd[j];
    const tile = el("div", {class: "tile"}); tile.appendChild(el("div", {class: "l"}, mm[lang]));
    const vv = el("div", {class: "v"}, v == null ? "–" : num(v)); vv.appendChild(el("span", {class: "u"}, " " + t("perday"))); tile.appendChild(vv);
    let d;
    if (v == null) d = t("nodata");
    else if (ly == null) d = t("noly");
    else { const p = (v / ly - 1) * 100; d = (p >= 0 ? "▲ +" : "▼ −") + Math.abs(p).toFixed(0) + "% " + t("vsly"); }
    tile.appendChild(el("div", {class: "d"}, d));
    if (mm.days[L] != null && mm.days[L] < 5) tile.appendChild(el("div", {class: "d"}, t("days", {n: mm.days[L]})));
    box.appendChild(tile); });
}

function renderGroups() {
  const box = document.getElementById("groups"); box.replaceChildren();
  D.groups.forEach(g => {
    box.appendChild(el("h2", null, g[lang]));
    const grid = el("div", {class: "grid"}); box.appendChild(grid);
    g.measures.forEach(mm => {
      const card = el("div", {class: "card"}); grid.appendChild(card);
      card.appendChild(el("h3", null, mm[lang]));
      card.appendChild(el("div", {class: "meta"}, t("cam", {c: mm.cam})));
      const now = el("p", {class: "now"}); now.appendChild(document.createTextNode(t("thisweek", {v: ""}).split("{v}")[0]));
      const parts = t("thisweek", {v: "\u0000"}).split("\u0000"); now.replaceChildren(document.createTextNode(parts[0]), el("b", null, num(mm.wd[L])), document.createTextNode(parts[1] || ""));
      card.appendChild(now);
      const ss = camSeries(mm);
      card.appendChild(chart(card, ss, {aria: mm[lang] + ". " + t("s_wd") + ": " + num(mm.wd[L]),
        extra: i => mm.days[i] != null ? [t("s_days") + ": " + mm.days[i] + "/5 · " + t("s_ev") + ": " + num(mm.ev[i])] : []}));
      const lo = range ? Math.max(0, L - range + 1) : 0, rows = [];
      for (let i = L; i >= lo; i--) rows.push([W[i].w, num(mm.wd[i]), num(mm.we[i]), num(mm.ev[i]), num(ss[2].vals[i]), mm.days[i] == null ? "–" : String(mm.days[i])]);
      card.appendChild(tableView([t("wk"), t("s_wd"), t("s_we"), t("s_ev"), t("s_ly"), t("s_days")], rows));
    });
  });
}

function renderTimes() {
  const box = document.getElementById("times"); box.replaceChildren();
  const have = D.times.filter(s => s.v.some(v => v != null));
  if (!have.length) { box.appendChild(el("p", {class: "empty"}, t("collecting"))); return; }
  have.forEach(s => {
    const card = el("div", {class: "card"}); box.appendChild(card);
    card.appendChild(el("h3", null, s[lang]));
    card.appendChild(el("p", {class: "now"}, t("median") + ": " + num(s.v[L]) + " " + t("sec")));
    card.appendChild(chart(card, [{name: t("median"), color: "var(--s1)", vals: s.v, unit: t("sec")}],
      {aria: s[lang], extra: i => s.n[i] != null ? [t("n") + ": " + num(s.n[i])] : []}));
    const rows = []; for (let i = L; i >= 0; i--) if (s.v[i] != null) rows.push([W[i].w, num(s.v[i]), num(s.n[i])]);
    card.appendChild(tableView([t("wk"), t("median") + " (" + t("sec") + ")", t("n")], rows));
  });
}

function render() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach(e => e.textContent = t(e.dataset.t));
  document.querySelectorAll("[data-lang]").forEach(b => b.setAttribute("aria-pressed", b.dataset.lang === lang));
  document.querySelectorAll("[data-range]").forEach(b => { b.textContent = t("r" + b.dataset.range); b.setAttribute("aria-pressed", +b.dataset.range === range); });
  document.getElementById("status").textContent = D.trial_start ? t("started", {d: dfmt(D.trial_start, {day: "numeric", month: "long", year: "numeric"})}) : t("before");
  const a = W[L].start, b = new Date(new Date(a).getTime() + 6 * 864e5).toISOString().slice(0, 10);
  document.getElementById("weekTitle").textContent = t("week", {w: W[L].w.split("-W")[1], a: dfmt(a), b: dfmt(b, {day: "numeric", month: "short", year: "numeric"})});
  const lg = document.getElementById("legend"); lg.replaceChildren();
  [["s_wd", "var(--s1)"], ["s_we", "var(--s2)"], ["s_ly", "var(--ly)"]].forEach(([k, c]) => { const s = el("span"); const key = el("span", {class: "key"}); key.style.borderColor = c; s.appendChild(key); s.appendChild(document.createTextNode(t(k))); lg.appendChild(s); });
  const base = "https://github.com/" + D.repo;
  const dl = document.getElementById("dl"); dl.replaceChildren();
  [["dl1", base + "/raw/main/downloads/daily.csv"], ["dl2", base + "/raw/main/downloads/weekly.csv"], ["dl3", base + "/blob/main/reports/latest.md"], ["dl4", base + "#readme"]]
    .forEach(([k, h]) => dl.appendChild(el("a", {href: h}, t(k))));
  document.getElementById("updated").textContent = t("updated", {d: D.generated});
  renderTiles(); renderGroups(); renderTimes();
}
document.querySelectorAll("[data-lang]").forEach(b => b.addEventListener("click", () => { lang = b.dataset.lang; localStorage.setItem("mk-lang", lang); render(); }));
document.querySelectorAll("[data-range]").forEach(b => b.addEventListener("click", () => { range = +b.dataset.range; localStorage.setItem("mk-range", range); render(); }));
let rt; window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(render, 150); });
render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
