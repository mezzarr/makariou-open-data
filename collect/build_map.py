"""Build the dashboard map: config/basemap.json (streets and city walls) and config/locations.json
(where every measurement is taken).

Run by hand when a sensor is added or moved:  python collect/build_map.py

Sources and how each point is placed
- Streets, city walls, landmarks: OpenStreetMap contributors (ODbL), via the Overpass API.
- Bluetooth sensors and the loop detector: exact coordinates from the Public Works DATEX II site tables (CC BY 4.0).
- nextbike stations: exact, from nextbike's GBFS station_information (CC0 1.0), stations within 800 m.
- Air-quality stations: exact, from the Department of Labour Inspection feed (CC BY-SA 4.0).
- Smart Nicosia cameras: EXACT where the API's device list (getTenantDevices) gives the camera's coordinates
  (matched by camera name); otherwise APPROXIMATE: the counting API itself carries no real coordinates (all 52
  located cameras share one placeholder point in Ukraine), so the camera is placed at the junction or landmark its
  own name or counting line refers to, found in OSM. The rule used is stored with each point.
  Check on 17 Dec 2026, where both exist: name-based guesses were 4-72 m from the exact point, except camera 44
  (230 m off), which is why exact coordinates always win.
- Smart Nicosia parking-space sensors (within 300 m of the corridor), car parks and "smartsense" air units: exact,
  from the same device list.
"""
from __future__ import annotations

import json
import math
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, session  # noqa: E402

S = session()
CFG = ROOT / "config"
LAT0, LON0 = 35.16456, 33.36394          # corridor centre (Lykavitou junction), same as the dashboard
BBOX = (35.148, 33.340, 35.180, 33.385)  # south, west, north, east
KX = 111_320 * math.cos(math.radians(LAT0))
KY = 110_540
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
PWD = "https://www.traffic4cyprus.org.cy/swarco3/api/Data/"

MAKARIOU = {"Λεωφόρος Αρχιεπισκόπου Μακαρίου Γ'", "Archbishop Makarios III Avenue"}
ROAD_CLASS = {"trunk": 0, "primary": 0, "primary_link": 0, "secondary": 0, "secondary_link": 0,
              "tertiary": 1, "tertiary_link": 1, "unclassified": 1,
              "residential": 2, "living_street": 2, "pedestrian": 3}
LABELS = {  # street label: OSM names it may carry
    "Μακαρίου": MAKARIOU, "Ευαγόρου": {"Evagorou", "Ευαγόρου"}, "Κυριάκου Μάτση": {"Λεωφόρος Κυριάκου Μάτση", "Kyriakou Matsi Avenue"},
    "Στασικράτους": {"Στασικράτους"}, "Λήδρας": {"Λήδρας", "Ledras"}, "Ονασαγόρου": {"Ονασαγόρου"},
    "Μνασιάδου": {"Mnasiadou"}, "Στασάνδρου": {"Stasandrou"}, "Εθνικής Φρουράς": {"Ethnikis Frouras"},
}


def xy(lat, lon):
    return (round((lon - LON0) * KX, 1), round((lat - LAT0) * KY, 1))


def ll(x, y):
    return (round(LAT0 + y / KY, 6), round(LON0 + x / KX, 6))


def overpass(q):
    for attempt in range(6):
        ep = OVERPASS[attempt % len(OVERPASS)]
        try:
            r = S.post(ep, data={"data": q}, timeout=180)
            if r.ok and r.text.lstrip().startswith("{"):
                return r.json()["elements"]
        except Exception:
            pass
        time.sleep(15 * (attempt + 1))
    raise SystemExit("Overpass unavailable; try again later")


def rdp(pts, eps):
    """Ramer-Douglas-Peucker simplification in metres."""
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy) or 1e-9
    d = [abs(dy * (x - x1) - dx * (y - y1)) / n for x, y in pts[1:-1]]
    i = max(range(len(d)), key=d.__getitem__)
    if d[i] > eps:
        return rdp(pts[: i + 2], eps)[:-1] + rdp(pts[i + 1:], eps)
    return [pts[0], pts[-1]]


def names(t):
    return {t.get("name", ""), t.get("name:en", ""), t.get("name:el", "")} - {""}


def main():
    s, w, n, e = BBOX
    q = f"""[out:json][timeout:120];
(way["highway"~"^({'|'.join(ROAD_CLASS)})$"]({s},{w},{n},{e});
 way["historic"="citywalls"]({s},{w},{n},{e});
 nwr["name"~"iStorm|Beer & Beer|The Junior School"]({s},{w},{n},{e});
 nwr["amenity"="police"]({s},{w},{n},{e}););
out geom tags;"""
    els = overpass(q)
    roads, walls, ways_by_name, pois = [[], [], [], []], [], {}, {}
    for el in els:
        t = el.get("tags", {})
        if el["type"] == "way" and "geometry" in el and (t.get("highway") in ROAD_CLASS or t.get("historic") == "citywalls"):
            pts = [xy(p["lat"], p["lon"]) for p in el["geometry"]]
            simple = [[round(x), round(y)] for x, y in rdp(pts, 2.5)]
            if t.get("historic") == "citywalls":
                walls.append(simple)
            else:
                roads[ROAD_CLASS[t["highway"]]].append(simple)
                for nm in names(t):
                    ways_by_name.setdefault(nm, []).append(pts)
        if t.get("name") and (t.get("amenity") == "police" or t.get("name") in ("iStorm", "Beer & Beer", "The Junior School")):
            if "lat" in el:
                pois[t["name"]] = xy(el["lat"], el["lon"])
            elif "geometry" in el:
                g = el["geometry"]
                pois[t["name"]] = xy(sum(p["lat"] for p in g) / len(g), sum(p["lon"] for p in g) / len(g))
            elif "bounds" in el:
                b = el["bounds"]
                pois[t["name"]] = xy((b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2)

    def nodes(nameset):
        return [p for nm in nameset for way in ways_by_name.get(nm, []) for p in way]

    def junction(a, b):
        A, B = nodes(a), nodes(b)
        best = min(((math.dist(p, q_), p, q_) for p in A for q_ in B), key=lambda z: z[0])
        d, p, q_ = best
        return ((p[0] + q_[0]) / 2, (p[1] + q_[1]) / 2), round(d)

    def nearest(nameset, pt):
        p = min(nodes(nameset), key=lambda z: math.dist(z, pt))
        return p, round(math.dist(p, pt))

    def south_end(nameset):
        return min(nodes(nameset), key=lambda z: z[1])

    def mid(nameset):
        pts = nodes(nameset)
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

    police = next((v for k, v in pois.items() if "Κεντρικός Αστυνομικός" in k or "Central Police" in k), None)
    if police is None:
        police = next(v for k, v in pois.items() if "Αστυνομικός Σταθμός Λευκωσίας" in k)

    cams = []

    def cam(ids, where, how_el, how_en, pt, check=None):
        cams.append({"cams": ids, "where_el": where[0], "where_en": where[1], "how_el": how_el, "how_en": how_en,
                     "x": round(pt[0]), "y": round(pt[1]), "check_m": check})

    j, d = junction(MAKARIOU, {"Evagorou"})
    cam([86, 48, 45], ("Μακαρίου × Ευαγόρου (iStorm)", "Makariou × Evagorou (iStorm)"),
        "το κατάστημα iStorm στη διασταύρωση Μακαρίου–Ευαγόρου (OSM)", "the iStorm shop at the Makariou–Evagorou junction (OSM)",
        pois.get("iStorm", j), d)
    j, d = junction(MAKARIOU, {"Arnaldas"})
    cam([44], ("Μακαρίου × Αρνάλδα", "Makariou × Arnaldas"), "διασταύρωση Μακαρίου–Αρνάλδα (OSM)", "Makariou–Arnaldas junction (OSM)", j, d)
    j, d = junction(MAKARIOU, {"Stasandrou"})
    cam([43], ("Μακαρίου × Στασάνδρου", "Makariou × Stasandrou"), "διασταύρωση Μακαρίου–Στασάνδρου (OSM)", "Makariou–Stasandrou junction (OSM)", j, d)
    j, d = junction(MAKARIOU, {"Mnasiadou"})
    cam([67], ("Μακαρίου × Μνασιάδου", "Makariou × Mnasiadou"), "διασταύρωση Μακαρίου–Μνασιάδου (OSM)", "Makariou–Mnasiadou junction (OSM)", j, d)
    p, d = nearest(MAKARIOU, pois["Beer & Beer"])
    cam([46], ("Μακαρίου, Beer & Beer", "Makariou, Beer & Beer"), "το κατάστημα Beer & Beer, πάνω στη Μακαρίου (OSM)", "the Beer & Beer shop, on Makariou (OSM)", pois["Beer & Beer"], d)
    p, d = nearest(MAKARIOU, police)
    cam([83], ("Μακαρίου, Κεντρικός Αστυνομικός Σταθμός", "Makariou, Central Police Station"),
        "το σημείο της Μακαρίου απέναντι από τον Κεντρικό Αστυνομικό Σταθμό («From Police St.»)", "the point on Makariou by the Central Police Station (\"From Police St.\")", p, d)
    j, d = junction(MAKARIOU, {"Ethnikis Frouras"})
    cam([107], ("Μακαρίου × Εθνικής Φρουράς", "Makariou × Ethnikis Frouras"), "διασταύρωση Μακαρίου–Εθνικής Φρουράς (OSM)", "Makariou–Ethnikis Frouras junction (OSM)", j, d)
    j, d = junction({"Στασικράτους"}, {"Mnasiadou"})
    cam([117], ("Στασικράτους × Μνασιάδου", "Stasikratous × Mnasiadou"), "διασταύρωση Στασικράτους–Μνασιάδου (OSM)", "Stasikratous–Mnasiadou junction (OSM)", j, d)
    j, d = junction({"Στασικράτους"}, {"Spyrou Kyprianou", "Λεωφόρος Σπύρου Κυπριανού"})
    cam([55], ("Στασικράτους × Σπύρου Κυπριανού", "Stasikratous × Spyrou Kyprianou"), "διασταύρωση Στασικράτους–Σπύρου Κυπριανού (OSM)", "Stasikratous–Spyrou Kyprianou junction (OSM)", j, d)
    cam([102], ("Αρχή της Λήδρας (πλατεία Ελευθερίας)", "Start of Ledras (Eleftheria Square)"), "το νότιο άκρο της οδού Λήδρας (OSM)", "the south end of Ledras Street (OSM)", south_end({"Λήδρας", "Ledras"}), None)
    cam([109], ("Αρχή της Ονασαγόρου", "Start of Onasagorou"), "το νότιο άκρο της οδού Ονασαγόρου (OSM)", "the south end of Onasagorou Street (OSM)", south_end({"Ονασαγόρου"}), None)
    p, d = nearest({"Λεωφόρος Κυριάκου Μάτση", "Kyriakou Matsi Avenue"}, pois["The Junior School"])
    cam([31], ("Κυριάκου Μάτση, The Junior School", "Kyriakou Matsi, The Junior School"), "το σημείο της Κυριάκου Μάτση πλάι στο The Junior School («KM Junior», OSM)", "the point on Kyriakou Matsi by The Junior School (\"KM Junior\", OSM)", p, d)
    cam([121], ("Οδός Αρχιεπισκόπου Μακαρίου Β΄ (πιθανή θέση)", "Archiepiskopou Makariou II Street (probable)"),
        "μόνο από το όνομα «Archiepiskopou Makariou 2»: πρόκειται για άλλο δρόμο από τη Λεωφόρο Μακαρίου Γ΄ (OSM)",
        "from the name \"Archiepiskopou Makariou 2\" only: a different street from Makariou III Avenue (OSM)", mid({"Archiepiskopou Makariou II"}), None)

    # exact coordinates from the Smart Nicosia device list
    import re as _re
    import pandas as pd
    num = lambda v: float(_re.search(r"-?\d+\.\d+", str(v)).group())
    devs = S.get("https://nokia.smartnicosia.eu/backend/openapi/getTenantDevices",
                 params={"entityType": "TENANT", "entityName": "CYTA"}, timeout=90).json()
    dev = {}
    for dv in devs:
        kv = {k["key"]: num(k["value"]) for k in dv.get("device_key_type", []) if k["key"] in ("latitude", "longitude")}
        if len(kv) == 2:
            dev.setdefault(dv["device_type"], {})[dv["device_name"].strip()] = xy(kv["latitude"], kv["longitude"])
    names_by_id = pd.read_csv(ROOT / "data" / "smartnicosia" / "cameras.csv").drop_duplicates("cam_id").set_index("cam_id").cam_name.to_dict()
    cam_dev = {k.lower(): v for k, v in dev.get("Camera", {}).items()}
    per_cam = []
    for c in cams:
        for cid in c["cams"]:
            nm = str(names_by_id.get(cid, "")).strip()
            ex = cam_dev.get(nm.lower())
            pc = dict(c, cams=[cid], name=nm)
            if ex:
                pc.update(x=round(ex[0]), y=round(ex[1]), exact=True, guess_off_m=round(math.dist(ex, (c["x"], c["y"]))),
                          how_el="συντεταγμένες του Δήμου (Smart Nicosia, κατάλογος συσκευών)", how_en="the Municipality's coordinates (Smart Nicosia device list)")
            else:
                pc["exact"] = False
            per_cam.append(pc)
    cams = per_cam
    north = segs_xy = None
    corridor_ = json.loads((CFG / "corridor.json").read_text(encoding="utf-8"))
    line_pts = [xy(*p_) for sg in corridor_["segments"].values() for p_ in sg["coords"]]
    near = lambda pt, r: min(math.dist(pt, q_) for q_ in line_pts) <= r
    parking = [{"id": k, "x": round(v[0]), "y": round(v[1])} for k, v in sorted(dev.get("Parking", {}).items()) if near(v, 300)]
    lots = [{"id": k, "x": round(v[0]), "y": round(v[1])} for k, v in sorted(dev.get("ParkingLot", {}).items()) if near(v, 600)]
    smartsense = [{"id": k, "x": round(v[0]), "y": round(v[1])} for k, v in sorted(dev.get("smartsense", {}).items())]

    # Public Works: Bluetooth sensors and the loop detector (exact)
    tag = lambda e_: e_.tag.split("}")[-1]

    def sites(pub):
        root = ET.fromstring(S.get(PWD + pub, timeout=60).content)
        out = {}
        for ms in root.iter():
            if tag(ms) != "measurementSite" or ms.get("id") is None:
                continue
            ident = next((x.text for x in ms.iter() if tag(x) == "measurementSiteIdentification"), None)
            la = next((float(x.text) for x in ms.iter() if tag(x) == "latitude"), None)
            lo = next((float(x.text) for x in ms.iter() if tag(x) == "longitude"), None)
            nm = " ".join(v.text.strip() for x in ms if tag(x) == "measurementSiteName" for v in x.iter() if tag(v) == "value" and v.text)
            out[ms.get("id")] = {"ident": ident, "lat": la, "lon": lo, "name": nm}
        return out

    bt = {v["ident"]: v for v in sites("BTMeasurementSiteTablePublication").values()}
    BT_USED = {"7098": "Λυκαβηττού", "7099": "Γρίβα Διγενή ΙΙ", "1012": "Λεμεσού/Κέννεντυ", "1014": "Μακαρίου/Ευαγόρου",
               "1011": "Γρίβα/Σεβέρη", "1003": "Νίκης/Γρίβα/Δ. Ακρίτα"}
    bts = [{"id": k, "el": BT_USED[k], "en": bt[k]["name"], "x": xy(bt[k]["lat"], bt[k]["lon"])[0], "y": xy(bt[k]["lat"], bt[k]["lon"])[1]}
           for k in BT_USED if k in bt]
    det = sites("TrafficMeasurementSiteTablePublication")
    d23 = det["23"]
    detector = {"id": "1011", "sites": "23/24", "x": xy(d23["lat"], d23["lon"])[0], "y": xy(d23["lat"], d23["lon"])[1]}

    # nextbike stations within 800 m (exact; CC0)
    gb = S.get("https://gbfs.nextbike.net/maps/gbfs/v2/nextbike_cy/el/station_information.json", timeout=60).json()["data"]["stations"]
    bikes = []
    for st in gb:
        x, y = xy(st["lat"], st["lon"])
        if math.hypot(x, y) <= 800:
            bikes.append({"name": st.get("name", ""), "x": round(x), "y": round(y)})

    # air-quality stations (exact)
    aq = S.get("https://www.airquality.dli.mlsi.gov.cy/all_stations_data_range_PM/2026-12-16%2000:00/2026-12-16%2001:00", timeout=60).json()["data"]
    air = []
    for sid, lab in (("station_1", "traffic"), ("station_2", "residential")):
        st = aq.get(sid) or {}
        if st.get("latitude"):
            x, y = xy(float(st["latitude"]), float(st["longitude"]))
            air.append({"id": sid, "kind": lab, "el": st.get("name_el", ""), "en": st.get("name_en", ""), "x": round(x), "y": round(y)})

    corridor = json.loads((CFG / "corridor.json").read_text(encoding="utf-8"))
    segs = {k: [[round(c) for c in xy(*p)] for p in v["coords"]] for k, v in corridor["segments"].items()}

    labels = []
    for lab, nm in LABELS.items():
        ways = [w_ for n_ in nm for w_ in ways_by_name.get(n_, [])]
        if not ways:
            continue
        w_ = max(ways, key=lambda z: sum(math.dist(z[i], z[i + 1]) for i in range(len(z) - 1)))
        i = len(w_) // 2
        a, b = w_[max(i - 1, 0)], w_[min(i + 1, len(w_) - 1)]
        ang = math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
        ang = ang + 180 if ang > 90 else ang - 180 if ang < -90 else ang
        labels.append({"t": lab, "x": round(w_[i][0]), "y": round(w_[i][1]), "a": round(ang)})

    basemap = {"source": "© OpenStreetMap contributors (ODbL), Overpass API; built by collect/build_map.py",
               "origin": [LAT0, LON0], "units": "metres east (x) / north (y) of origin",
               "roads": roads, "walls": walls, "labels": labels, "segments": segs}
    locations = {"source": "collect/build_map.py: cameras approximate (from their names, placed with OSM); "
                           "Bluetooth, detector, nextbike and air stations exact (from the providers' own coordinates)",
                 "origin": [LAT0, LON0], "cameras": cams, "bluetooth": bts, "detector": detector, "bikes": bikes,
                 "air": air, "waze_radius_m": 1000,
                 "parking": parking, "parking_lots": lots, "smartsense": smartsense}
    (CFG / "basemap.json").write_text(json.dumps(basemap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    (CFG / "locations.json").write_text(json.dumps(locations, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    npts = sum(len(w_) for cls in roads for w_ in cls)
    print(f"basemap: {sum(len(c) for c in roads)} streets, {npts} points, {(CFG / 'basemap.json').stat().st_size // 1024} KB")
    for c in cams:
        print(f"  cam {c['cams'][0]:>3} {c['name'][:34]:34s} {'EXACT' if c['exact'] else 'approx'}  {c.get('guess_off_m', '')}  -> {ll(c['x'], c['y'])}")
    print(f"  parking sensors within 300 m: {len(parking)}; car parks: {len(lots)}; smartsense: {len(smartsense)}")
    print(f"  bluetooth {len(bts)}, detector {detector}, bikes {len(bikes)}, air {[(a_['kind'], a_['x'], a_['y']) for a_ in air]}")


if __name__ == "__main__":
    main()
