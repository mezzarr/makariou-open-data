"""Build config/corridor.json: the Makariou centreline from OpenStreetMap, split at the
Lykavitou / Digeni Akrita / Spyrou Kyprianou junction into
  north = shared space (living_street), Evagorou junction -> Lykavitou  (the trial stretch)
  south = four-lane primary road, Lykavitou -> Lemesou / Kennedy junction.
Map data (c) OpenStreetMap contributors, ODbL.  Run once; commit the output.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, session  # noqa: E402

QUERY = """[out:json][timeout:60];
way(35.150,33.350,35.175,33.380)["highway"]["name:en"="Archbishop Makarios III Avenue"];
out geom tags;"""
NORTH_END = (35.16882, 33.35921)   # Evagorou junction
SPLIT = (35.16456, 33.36394)       # Lykavitou / Digeni Akrita junction (BT site 7098 is here)


def dist_m(a, b):
    dy = (a[0] - b[0]) * 111_320
    dx = (a[1] - b[1]) * 111_320 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def stitch(ways):
    """Chain ways end-to-end starting at NORTH_END (reversing where needed)."""
    segs = [[(p["lat"], p["lon"]) for p in w["geometry"]] for w in ways]
    line = [NORTH_END]
    used = set()
    while True:
        tail = line[-1]
        best = None
        for i, s in enumerate(segs):
            if i in used:
                continue
            for cand, rev in ((s, False), (s[::-1], True)):
                d = dist_m(tail, cand[0])
                if d < 15 and (best is None or d < best[0]):
                    best = (d, i, cand)
        if best is None:
            break
        used.add(best[1])
        line += best[2][1:]
    return line


def main():
    js = session().post("https://overpass-api.de/api/interpreter", data={"data": QUERY}, timeout=120).json()
    ways = js["elements"]
    line = stitch(ways)
    k = min(range(len(line)), key=lambda i: dist_m(line[i], SPLIT))
    north, south = line[: k + 1], line[k:]
    length = lambda pts: round(sum(dist_m(pts[i], pts[i + 1]) for i in range(len(pts) - 1)))
    out = {
        "source": "OpenStreetMap contributors (ODbL), Overpass query in collect/build_corridor.py",
        "segments": {
            "makariou_north": {"desc": "Shared space, Evagorou junction -> Lykavitou junction (trial stretch)",
                               "length_m": length(north), "coords": [[round(a, 6), round(b, 6)] for a, b in north]},
            "makariou_south": {"desc": "Four-lane road, Lykavitou junction -> Lemesou/Kennedy junction",
                               "length_m": length(south), "coords": [[round(a, 6), round(b, 6)] for a, b in south]},
        },
    }
    (CONFIG / "corridor.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print({k: v["length_m"] for k, v in out["segments"].items()}, "points", len(north), len(south))


if __name__ == "__main__":
    main()
