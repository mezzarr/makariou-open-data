"""Smart Nicosia IoT devices: air-quality/noise units ("smartsense") and on-street parking-space sensors.

Same open API as the camera counts (https://nokia.smartnicosia.eu/api-docs/), no login. Without login the
history endpoint returns at most 1000 records per call, so long windows are split until they fit.

  python collect/smartnicosia_iot.py devices                 -> data/smartnicosia/devices.csv
  python collect/smartnicosia_iot.py air --days-back 3       -> data/smartnicosia/air/YYYY-MM.csv.gz
  python collect/smartnicosia_iot.py parking --days-back 3   -> data/smartnicosia/parking_events/YYYY-MM.csv.gz
  (both also take --start YYYY-MM-DD --end YYYY-MM-DD for backfill)

Air: one row per hour, station and quantity (NO2, NO, PM10, PM2.5, PM1, O3, CO, SO2 in ug/m3 as published;
Sound_level in dB; T in C; RH in %). Station #205 (Agios Antonios market) changed device in Mar/Apr 2026;
both devices are stored under the station name.
Parking: one row per status message of each sensor within 300 m of the Makariou corridor (config/locations.json):
status 1 / 0 as published (1 = occupied is checked against the daily pattern in METHOD.md).
Data history: air from July 2025; parking from at least June 2024.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, ROOT, TZ, session, upsert  # noqa: E402

S = session()
B = "https://nokia.smartnicosia.eu/backend/openapi"
OUT = DATA / "smartnicosia"
AIR_KEYS = ["NO2", "NO", "PM10", "PM2.5", "PM1", "O3", "CO", "SO2", "Sound_level", "T", "RH"]
KEEP_TYPES = {"Camera", "Parking", "ParkingLot", "smartsense"}
LIMIT = 1000


def get(path, **params):
    for attempt in range(5):
        try:
            r = S.get(f"{B}/{path}", params=params, timeout=120)
            r.encoding = "utf-8"
            if r.ok:
                return r.json()
        except Exception:
            pass
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"{path} failed: {params.get('entityName')}")


def ms(d: dt.datetime) -> int:
    return int(d.timestamp() * 1000)


def tenant_devices():
    num = lambda v: float(re.search(r"-?\d+\.\d+", str(v)).group())
    rows = []
    for d in get("getTenantDevices", entityType="TENANT", entityName="CYTA"):
        if d.get("device_type") not in KEEP_TYPES:
            continue
        kv = {k["key"]: k["value"] for k in d.get("device_key_type", [])}
        try:
            la, lo = num(kv.get("latitude")), num(kv.get("longitude"))
        except Exception:
            la = lo = None
        rows.append({"device_type": d["device_type"], "device_name": d["device_name"].strip(), "lat": la, "lon": lo})
    return pd.DataFrame(rows).sort_values(["device_type", "device_name"])


def devices():
    df = tenant_devices()
    names = {}
    for n in df[df.device_type == "smartsense"].device_name:
        a = {x["key"]: x["value"] for x in get("getLatestAttribute", entityType="DEVICE", entityName=n)}
        names[n] = a.get("name", "")
        time.sleep(0.3)
    df["station"] = df.device_name.map(names).fillna("")
    (OUT).mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "devices.csv", index=False, lineterminator="\n")
    return df


def telemetry(name, keys, a: dt.datetime, b: dt.datetime):
    """All records in [a, b), splitting the window while a call hits the 1000-record limit."""
    js = get("getTelemetryRange", entityType="DEVICE", entityName=name, startTs=ms(a), endTs=ms(b) - 1, keys=",".join(keys))
    time.sleep(0.25)
    if len(js) >= LIMIT and (b - a) > dt.timedelta(minutes=30):
        m = a + (b - a) / 2
        return telemetry(name, keys, a, m) + telemetry(name, keys, m, b)
    return js


def window(args):
    if args.start:
        a = dt.datetime.fromisoformat(args.start).replace(tzinfo=TZ)
        b = (dt.datetime.fromisoformat(args.end).replace(tzinfo=TZ) if args.end else dt.datetime.now(TZ)) + dt.timedelta(days=1 if args.end else 0)
    else:
        b = dt.datetime.now(TZ)
        a = (b - dt.timedelta(days=args.days_back)).replace(hour=0, minute=0, second=0, microsecond=0)
    return a, b


def chunks(a, b, days):
    while a < b:
        c = min(a + dt.timedelta(days=days), b)
        yield a, c
        a = c


def save_monthly(rows, folder, key):
    if not rows:
        return 0
    df = pd.DataFrame(rows)
    df["m"] = df[key[0]].str[:7]
    for m, g in df.groupby("m"):
        upsert(OUT / folder / f"{m}.csv.gz", g.drop(columns="m"), key)
    return len(df)


def air(args):
    dev = devices()
    ss = dev[dev.device_type == "smartsense"]
    a, b = window(args)
    total = 0
    for c0, c1 in chunks(a, b, 30):
        rows = []
        for r in ss.itertuples():
            for x in telemetry(r.device_name, AIR_KEYS, c0, c1):
                try:
                    v = float(x["value"])
                except (TypeError, ValueError):
                    continue
                t = dt.datetime.fromtimestamp(int(x["timestamp"]) / 1000, dt.timezone.utc)
                rows.append({"hour_local": t.astimezone(TZ).strftime("%Y-%m-%d %H:%M"), "hour_utc": t.strftime("%Y-%m-%dT%H:%MZ"),
                             "station": r.station or r.device_name, "device": r.device_name, "key": x["key"], "value": v})
        n = save_monthly(rows, "air", ["hour_local", "device", "key"])
        total += n
        print(f"air {c0:%Y-%m-%d} -> {c1:%Y-%m-%d}: {n} rows", flush=True)
    return total


def parking(args):
    loc = json.loads((ROOT / "config" / "locations.json").read_text(encoding="utf-8"))
    sensors = [p["id"] for p in loc.get("parking", [])]
    a, b = window(args)
    total = 0
    for c0, c1 in chunks(a, b, 30):
        rows = []
        for sid in sensors:
            for x in telemetry(sid, ["status"], c0, c1):
                if x.get("value") not in ("0", "1"):
                    continue
                t = dt.datetime.fromtimestamp(int(x["timestamp"]) / 1000, dt.timezone.utc)
                rows.append({"ts_local": t.astimezone(TZ).strftime("%Y-%m-%d %H:%M:%S"), "ts_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "sensor": sid, "status": int(x["value"])})
        n = save_monthly(rows, "parking_events", ["ts_utc", "sensor"])
        total += n
        print(f"parking {c0:%Y-%m-%d} -> {c1:%Y-%m-%d}: {n} events from {len(sensors)} sensors", flush=True)
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["devices", "air", "parking"])
    ap.add_argument("--days-back", type=int, default=3)
    ap.add_argument("--start")
    ap.add_argument("--end")
    args = ap.parse_args()
    if args.what == "devices":
        print(devices().device_type.value_counts().to_dict())
    elif args.what == "air":
        print("air rows:", air(args))
    else:
        print("parking events:", parking(args))
