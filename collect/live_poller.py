"""Live poller: the sources that keep no history, so we must record them ourselves.

  every 30 s   bus positions (national GTFS-RT feed, CC BY 4.0), vehicles near the corridor only
  every 5 min  Bluetooth journey times (Public Works, CC BY 4.0), sensor pairs around Makariou
  every 5 min  Waze alerts (via the National Access Point, CC BY 4.0) within 2 km
  every 5 min  nextbike stations within 0.8 km (bikes available)

Normally runs on GitHub Actions (.github/workflows/recorder.yml) in back-to-back runs of ~5.5 h
inside the recording windows (collect/windows.py). It can also run on any always-on machine.
  python collect/live_poller.py                          # run forever (own machine)
  python collect/live_poller.py --minutes 10             # test run
  python collect/live_poller.py --window --minutes 330   # GitHub Actions mode

Bulky bus positions go to raw/ (git-ignored); the rest goes to data/ and is committed nightly
(by the workflow, or by poller/nightly.sh on an own machine). Privacy: bus plate-like labels and nextbike bike numbers are never stored.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, RAW, TZ, km, session  # noqa: E402
from windows import window_end  # noqa: E402

GTFS_RT = "http://20.19.98.194:8328/Api/api/gtfs-realtime"
BT_DATA = "https://www.traffic4cyprus.org.cy/swarco3/api/Data/PredefinedLocationDataPublication"
WAZE = "https://fixcyprus.cy/gnosis/open/api/nap/datasets/waze_alerts/"
NEXTBIKE = "https://api.nextbike.net/maps/nextbike-live.json?city=206"
DETECTORS = "https://www.traffic4cyprus.org.cy/swarco3/api/Data/MeasuredDataPublication"
# Public Works loop detector on Makariou (junction 1011, 35.16346, 33.36485, ~140 m south of the trial
# stretch): measurement sites 23 "Makariou (ACC)" and 24 "Makariou (TCC)" in the site table.
# On 17 Dec 2026 the feed lists 92 sites and publishes no values; we record any that appear.
DETECTOR_SITES = {"23": "Makariou (ACC)", "24": "Makariou (TCC)"}

# Bluetooth sensor sites within ~1.5 km of the corridor (see METHOD.md)
BT_SITES = {"1003", "1011", "1012", "1014", "7098", "7099", "7100", "1400", "1008", "1013"}
BUS_RADIUS_KM = 1.3
WAZE_RADIUS_KM = 2.0
BIKE_RADIUS_KM = 0.8

S = session()
_seen_bus: set[tuple] = set()
_seen_bt: set[tuple] = set()
_seen_day = None


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def append(path: Path, row: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new:
            w.writeheader()
        w.writerow(row)


def heartbeat(source: str, ok: bool, n: int = 0, msg: str = ""):
    t = now_utc()
    append(DATA / "poller" / f"heartbeat_{t.astimezone(TZ):%Y-%m}.csv",
           {"ts_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "source": source, "ok": int(ok), "n": n, "msg": msg[:120]})


# ------------------------------------------------------------------ bus
def poll_bus():
    from google.transit import gtfs_realtime_pb2 as g
    global _seen_day
    r = S.get(GTFS_RT, timeout=25)
    r.raise_for_status()
    feed = g.FeedMessage()
    feed.ParseFromString(r.content)
    day = dt.datetime.now(TZ).strftime("%Y-%m-%d")
    if day != _seen_day:
        _seen_bus.clear()
        _seen_day = day
    n = 0
    for e in feed.entity:
        if not e.HasField("vehicle"):
            continue
        v = e.vehicle
        lat, lon = v.position.latitude, v.position.longitude
        if not lat or km(lat, lon) > BUS_RADIUS_KM:
            continue
        key = (v.vehicle.id, v.timestamp)
        if key in _seen_bus:
            continue
        _seen_bus.add(key)
        append(RAW / "bus" / f"{day}.csv", {
            "feed_ts_utc": feed.header.timestamp, "veh_ts_utc": v.timestamp, "vehicle_id": v.vehicle.id,
            "trip_id": v.trip.trip_id, "route_id": v.trip.route_id,
            "direction_id": v.trip.direction_id if v.trip.HasField("direction_id") else "",
            "lat": round(lat, 6), "lon": round(lon, 6),
            "bearing": round(v.position.bearing, 1), "speed_ms": round(v.position.speed, 2)})
        n += 1
    return n


# ------------------------------------------------------------------ bluetooth
def poll_bt():
    root = ET.fromstring(S.get(BT_DATA, timeout=60).content)
    tag = lambda e: e.tag.split("}")[-1]
    n = 0
    for r in root.iter():
        if tag(r) != "predefinedLocationReference":
            continue
        name = next((x.text for x in r.iter() if tag(x) == "value"), "") or ""
        a, _, b = name.partition("->")
        if a not in BT_SITES and b not in BT_SITES:
            continue
        ext = {tag(x): x.text for x in r.iter() if tag(x) in ("obs_t_time", "obs_speed", "measurement_timestamp")}
        ts = (ext.get("measurement_timestamp") or "")[:19] + "Z"
        key = (name, ts)
        if key in _seen_bt:
            continue
        _seen_bt.add(key)
        tt = float(ext.get("obs_t_time") or -1)
        sp = float(ext.get("obs_speed") or -1)
        local = dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).astimezone(TZ)
        append(DATA / "bluetooth" / f"{local:%Y-%m}.csv", {
            "ts_utc": ts, "ts_local": local.strftime("%Y-%m-%d %H:%M"), "pair": name, "pair_id": r.get("id"),
            "travel_time_s": "" if tt < 0 else round(tt, 1), "speed_kmh": "" if sp < 0 else round(sp, 1)})
        n += 1
    if len(_seen_bt) > 50_000:
        _seen_bt.clear()
    return n


# ------------------------------------------------------------------ loop detectors (dormant watch)
def poll_detectors():
    """Store every numeric value published for the Makariou detector; return how many numeric values
    the whole feed carries (0 = the feed is still empty)."""
    root = ET.fromstring(S.get(DETECTORS, timeout=60).content)
    tag = lambda e: e.tag.split("}")[-1]
    total = 0
    now = now_utc()
    for sm in root.iter():
        if tag(sm) != "siteMeasurements":
            continue
        ref = next((x.get("id") for x in sm.iter() if tag(x) == "measurementSiteReference"), None)
        when = next((x.text for x in sm.iter() if tag(x) == "measurementTimeDefault"), None)
        for parent in sm.iter():
            for leaf in list(parent):
                if len(leaf) or leaf.text is None:
                    continue
                try:
                    v = float(leaf.text)
                except ValueError:
                    continue
                total += 1
                if ref in DETECTOR_SITES:
                    append(DATA / "detectors" / f"{now.astimezone(TZ):%Y-%m}.csv", {
                        "polled_utc": now.strftime("%Y-%m-%dT%H:%MZ"), "measured": when or "", "site_ref": ref,
                        "site": DETECTOR_SITES[ref], "quantity": f"{tag(parent)}/{tag(leaf)}", "value": v})
    return total


# ------------------------------------------------------------------ waze
def poll_waze():
    root = ET.fromstring(S.get(WAZE, timeout=60).content)
    tag = lambda e: e.tag.split("}")[-1]
    t = now_utc()
    n = 0
    for el in root.iter():
        if tag(el) != "trafficElement":
            continue
        lat = next((float(x.text) for x in el.iter() if tag(x) == "latitude"), None)
        lon = next((float(x.text) for x in el.iter() if tag(x) == "longitude"), None)
        if lat is None or km(lat, lon) > WAZE_RADIUS_KM:
            continue
        cm, ct = {}, None
        for x in el.iter():
            if tag(x) == "commentType":
                ct = x.text
            elif tag(x) == "value" and ct:
                cm[ct] = x.text
                ct = None
        ident = next((x.text for x in el.iter() if tag(x) == "id"), "")
        append(DATA / "waze" / f"sightings_{t.astimezone(TZ):%Y-%m}.csv", {
            "seen_utc": t.strftime("%Y-%m-%dT%H:%MZ"), "alert_id": ident, "type": cm.get("type", ""),
            "subtype": cm.get("subtype", ""), "street": cm.get("street", ""), "report_time": cm.get("report_time", ""),
            "lat": round(lat, 5), "lon": round(lon, 5), "dist_km": round(km(lat, lon), 2)})
        n += 1
    return n


# ------------------------------------------------------------------ nextbike
def poll_bike():
    js = S.get(NEXTBIKE, timeout=60).json()
    t = now_utc()
    n = 0
    for co in js.get("countries", []):
        for c in co.get("cities", []):
            for p in c.get("places", []):
                if km(p["lat"], p["lng"]) > BIKE_RADIUS_KM:
                    continue
                append(DATA / "nextbike" / f"{t.astimezone(TZ):%Y-%m}.csv", {
                    "ts_utc": t.strftime("%Y-%m-%dT%H:%MZ"), "station_uid": p.get("uid"), "name": p.get("name"),
                    "bikes": p.get("bikes"), "bikes_available": p.get("bikes_available_to_rent"),
                    "dist_km": round(km(p["lat"], p["lng"]), 2)})
                n += 1
    return n


JOBS = [("bus", poll_bus, 30), ("bluetooth", poll_bt, 300), ("waze", poll_waze, 300), ("nextbike", poll_bike, 300),
        ("detectors", poll_detectors, 300)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=0, help="stop after N minutes (0 = forever)")
    ap.add_argument("--window", action="store_true",
                    help="GitHub Actions mode: record only inside the recording windows, at most --minutes")
    a = ap.parse_args()
    stop = time.time() + a.minutes * 60 if a.minutes else None
    if a.window:
        end = window_end()
        if end is None:
            print("outside recording window, nothing to do")
            return
        stop = min(stop or float("inf"), end.timestamp())
        print("recording until", dt.datetime.fromtimestamp(stop, TZ).strftime("%H:%M"), flush=True)
    nxt = {name: 0.0 for name, _, _ in JOBS}
    while stop is None or time.time() < stop:
        for name, fn, every in JOBS:
            if time.time() >= nxt[name]:
                nxt[name] = time.time() + every
                try:
                    heartbeat(name, True, fn())
                except Exception as e:  # keep running whatever happens
                    heartbeat(name, False, 0, f"{type(e).__name__}: {e}")
                    traceback.print_exc()
        time.sleep(1)


if __name__ == "__main__":
    main()
