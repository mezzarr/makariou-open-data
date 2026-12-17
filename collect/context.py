"""Context that explains outliers: public holidays, city events, roadworks, bus route names.

  python collect/context.py
Outputs:
  data/context/calendar.csv     Cyprus public holidays 2023-2027 (computed; Orthodox Easter based)
  data/context/roadworks.csv    Public Works traffic events / roadworks within 2 km (CC BY 4.0), accumulated
  data/gtfs/routes.csv          Nicosia bus routes (NPT GTFS, CC BY 4.0), to name route_ids
Hand-kept file (edit by hand, the scripts never overwrite it): data/context/notes.csv
(The municipality events RSS used to work but redirected to HTML on 17 Dec 2026; add notable events to notes.csv.)
"""
from __future__ import annotations

import datetime as dt
import io
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pandas as pd
from dateutil.easter import EASTER_ORTHODOX, easter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, TZ, km, session, upsert, write_csv_any  # noqa: E402

S = session()


def calendar():
    rows = []
    for y in range(2023, 2028):
        e = easter(y, EASTER_ORTHODOX)
        fixed = [(1, 1, "New Year"), (1, 6, "Epiphany"), (3, 25, "Greek Independence Day"),
                 (4, 1, "Cyprus National Day"), (5, 1, "Labour Day"), (8, 15, "Assumption"),
                 (10, 1, "Cyprus Independence Day"), (10, 28, "Ochi Day"), (12, 24, "Christmas Eve"),
                 (12, 25, "Christmas"), (12, 26, "Boxing Day")]
        for m, d, n in fixed:
            rows.append((dt.date(y, m, d), n))
        for off, n in [(-48, "Green Monday"), (-2, "Orthodox Good Friday"), (0, "Orthodox Easter Sunday"),
                       (1, "Orthodox Easter Monday"), (2, "Orthodox Easter Tuesday"), (50, "Kataklysmos (Pentecost Monday)")]:
            rows.append((e + dt.timedelta(days=off), n))
    df = pd.DataFrame(rows, columns=["date", "name"]).sort_values("date")
    df["type"] = "public_holiday"
    write_csv_any(df, DATA / "context" / "calendar.csv")
    notes = DATA / "context" / "notes.csv"
    if not notes.exists():
        write_csv_any(pd.DataFrame([
            {"date_from": "2026-12-16", "date_to": "2026-12-16", "type": "decision",
             "note": "Nicosia council approves 6-month trial: private cars northbound on Makariou north, Mon-Fri 09-17 (pending Traffic Body and Ministry)",
             "source": "Cyprus Mail 16 Dec 2026"},
            {"date_from": "2026-11-02", "date_to": "2026-11-05", "type": "data_gap",
             "note": "Smart Nicosia cameras: no data at all", "source": "API check 17 Dec 2026"},
        ]), notes)




def roadworks():
    root = ET.fromstring(S.get("https://www.traffic4cyprus.org.cy/swarco3/api/Data/SituationPublication", timeout=60).content)
    tag = lambda e: e.tag.split("}")[-1]
    rows = []
    for r in root.iter():
        if tag(r) != "situationRecord":
            continue
        lat = next((float(x.text) for x in r.iter() if tag(x) == "latitude"), None)
        lon = next((float(x.text) for x in r.iter() if tag(x) == "longitude"), None)
        if lat is None or km(lat, lon) > 2.0:
            continue
        g = lambda name: next((x.text for x in r.iter() if tag(x) == name), "")
        rows.append({"id": r.get("id"), "type": r.get("{http://www.w3.org/2001/XMLSchema-instance}type", ""),
                     "start": g("overallStartTime"), "end": g("overallEndTime"),
                     "description": " ".join((x.text or "").strip() for x in r.iter() if tag(x) == "value")[:300],
                     "lat": round(lat, 5), "lon": round(lon, 5), "dist_km": round(km(lat, lon), 2)})
    if rows:
        upsert(DATA / "context" / "roadworks.csv", pd.DataFrame(rows), ["id"])
    return len(rows)


def gtfs_routes():
    # all operators publish to the same realtime feed, so name routes from every operator's GTFS
    parts = []
    for op in (2, 4, 5, 6, 9, 10, 11):
        try:
            z = zipfile.ZipFile(io.BytesIO(S.get(
                f"https://www.motionbuscard.org.cy/opendata/downloadfile?file=GTFS%5C{op}_google_transit.zip&rel=True",
                timeout=180).content))
            r = pd.read_csv(z.open("routes.txt"), dtype=str)
            fi = pd.read_csv(z.open("feed_info.txt"), dtype=str)
            r["feed_version"] = fi["feed_version"].iloc[0]
            r["operator_file"] = str(op)
            parts.append(r)
        except Exception as e:
            print("gtfs", op, "failed:", e)
    r = pd.concat(parts)
    upsert(DATA / "gtfs" / "routes.csv",
           r[["route_id", "route_short_name", "route_long_name", "operator_file", "feed_version"]], ["route_id"])
    return len(r)


def watch():
    """Daily check of sources that exist but publish nothing usable yet. Appends to data/context/watch.csv.
    If one starts publishing, the status changes here and on the dashboard ("Sources on standby")."""
    import xml.etree.ElementTree as ET
    tag = lambda e: e.tag.split("}")[-1]
    today = dt.datetime.now(TZ).date().isoformat()
    rows = []

    def check(item, fn):
        try:
            status, detail = fn()
        except Exception as e:
            status, detail = "error", f"{type(e).__name__}: {str(e)[:100]}"
        rows.append({"date": today, "item": item, "status": status, "detail": detail})

    def detector():
        # Public Works loop detector at the Makariou junction (measurement sites 23 ACC / 24 TCC, id 1011).
        root = ET.fromstring(S.get("https://www.traffic4cyprus.org.cy/swarco3/api/Data/MeasuredDataPublication", timeout=60).content)
        sites, total, mk = 0, 0, 0
        for sm in root.iter():
            if tag(sm) != "siteMeasurements":
                continue
            sites += 1
            ref = next((x.get("id") for x in sm.iter() if tag(x) == "measurementSiteReference"), None)
            for leaf in sm.iter():
                if len(leaf) == 0 and leaf.text and leaf.text.strip().replace(".", "", 1).lstrip("-").isdigit():
                    total += 1
                    mk += ref in ("23", "24")
        return ("publishing" if mk else "no_values"), f"{mk} values for Makariou; {total} numeric values across {sites} listed sites"

    def bt_pair():
        root = ET.fromstring(S.get("https://www.traffic4cyprus.org.cy/swarco3/api/Data/PredefinedLocationDataPublication", timeout=60).content)
        names = {x.text for x in root.iter() if tag(x) == "value" and x.text and "->" in x.text}
        hit = sorted(n for n in names if set(n.split("->")) == {"7098", "1014"})
        return ("publishing" if hit else "not_listed"), (", ".join(hit) if hit else f"no 7098<->1014 pair among {len(names)} pairs")

    def parking():
        # data.gov.cy dataset "Current availability of parking spaces, Municipality of Nicosia" (CC BY 4.0)
        r = S.get("https://www.nicosia.org.cy/el-GR/rss/parkingspaces/", timeout=60)
        ok = r.ok and "xml" in r.headers.get("content-type", "") and b"<html" not in r.content[:500].lower()
        return ("publishing" if ok else "broken_link"), (f"XML {len(r.content)} bytes" if ok else f"redirects to {r.url[:60]}")

    check("detector_makariou_1011", detector)
    check("bt_pair_7098_1014", bt_pair)
    check("parking_availability_feed", parking)
    upsert(DATA / "context" / "watch.csv", pd.DataFrame(rows), ["date", "item"])
    return "; ".join(f"{r['item']}={r['status']}" for r in rows)

if __name__ == "__main__":
    calendar()
    for name, fn in [("roadworks", roadworks), ("gtfs_routes", gtfs_routes), ("watch", watch)]:
        try:
            print(name, fn())
        except Exception as e:
            print(name, "FAILED", e)
