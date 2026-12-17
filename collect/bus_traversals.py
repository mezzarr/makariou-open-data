"""Bus traversal times along Makariou north / south, from the live bus positions in raw/bus/.

For every vehicle trip we project each position onto the segment centreline (config/corridor.json),
giving distance-along-segment s (0 = north end) and offset from the line. A traversal is counted when
a trip's positions bracket both ends of the segment; the crossing times are interpolated linearly
between the bracketing positions. Northbound = s decreasing (south end -> north end).

Quality rule: both bracketing gaps must be <= 120 s, otherwise the traversal is dropped
(it would be mostly interpolation). The worst gap is kept in max_gap_s.

  python collect/bus_traversals.py --date 2026-12-17      # one day
  python collect/bus_traversals.py --all                  # every day in raw/bus/
Output: data/bus/traversals_YYYY-MM.csv
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, RAW, TZ, load_json, upsert  # noqa: E402

MAX_OFFSET_M = 40      # on the segment, a position must lie within 40 m of the centreline
OUTSIDE_OFFSET_M = 200 # beyond the segment ends
MARGIN_M = 400         # keep positions up to 400 m beyond each end (needed to bracket the ends)
MAX_GAP_S = 120


def project(coords):
    lat0 = coords[0][0]
    kx, ky = 111_320 * math.cos(math.radians(lat0)), 111_320
    pts = [((lon - coords[0][1]) * kx, (lat - coords[0][0]) * ky) for lat, lon in coords]
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.dist(pts[i - 1], pts[i]))

    def f(lat, lon):
        x, y = (lon - coords[0][1]) * kx, (lat - coords[0][0]) * ky
        best = (1e18, 0.0)
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy or 1e-9
            t = ((x - x1) * dx + (y - y1) * dy) / L2
            tc = min(1.0, max(0.0, t))
            px, py = x1 + tc * dx, y1 + tc * dy
            d = math.hypot(x - px, y - py)
            # allow extrapolation beyond the two ends of the line
            s = cum[i] + t * math.sqrt(L2) if (i == 0 and t < 0) or (i == len(pts) - 2 and t > 1) else cum[i] + tc * math.sqrt(L2)
            if (i == 0 and t < 0) or (i == len(pts) - 2 and t > 1):
                d = abs((x - x1) * dy - (y - y1) * dx) / math.sqrt(L2)
            if d < best[0]:
                best = (d, s)
        return best
    return f, cum[-1]


def crossings(ts, ss, mark):
    """Times when the track s(t) crosses s = mark, with the gap of the bracketing pings."""
    out = []
    for i in range(len(ss) - 1):
        a, b = ss[i] - mark, ss[i + 1] - mark
        if a == 0:
            out.append((ts[i], 0.0, i))
        elif a * b < 0:
            frac = a / (a - b)
            out.append((ts[i] + frac * (ts[i + 1] - ts[i]), ts[i + 1] - ts[i], i))
    return out


def day_traversals(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"vehicle_id": str, "trip_id": str, "route_id": str})
    corridor = load_json("corridor.json")["segments"]
    rows = []
    for seg, info in corridor.items():
        f, L = project(info["coords"])
        pr = df.apply(lambda r: f(r.lat, r.lon), axis=1, result_type="expand")
        d = df.assign(offset=pr[0], s=pr[1])
        inside_seg = (d.s >= 0) & (d.s <= L)
        # on the segment: must hug the centreline; beyond the ends a bus may already be turning
        # into a side street, so allow a wider offset there (only its distance-along matters)
        d = d[(inside_seg & (d.offset <= MAX_OFFSET_M)) |
              (~inside_seg & (d.offset <= OUTSIDE_OFFSET_M) & (d.s >= -MARGIN_M) & (d.s <= L + MARGIN_M))]
        for (veh, trip), g in d.sort_values("veh_ts_utc").groupby(["vehicle_id", "trip_id"]):
            ts, ss = g.veh_ts_utc.tolist(), g.s.tolist()
            c0, cL = crossings(ts, ss, 0.0), crossings(ts, ss, L)
            for t_north, gap_n, _ in c0:
                for t_south, gap_s, _ in cL:
                    nb = t_south < t_north          # south end first -> northbound
                    t_in, t_out = (t_south, t_north) if nb else (t_north, t_south)
                    secs = t_out - t_in
                    if not (0 < secs < 3600):
                        continue
                    # positions between the two crossings must be monotonic enough (no turn-backs)
                    inside = g[(g.veh_ts_utc >= t_in) & (g.veh_ts_utc <= t_out)]
                    gap_in = inside.veh_ts_utc.diff().max() if len(inside) > 1 else 0
                    max_gap = max(gap_n, gap_s, gap_in or 0)
                    if max(gap_n, gap_s) > MAX_GAP_S:
                        continue
                    tin = dt.datetime.fromtimestamp(t_in, dt.timezone.utc).astimezone(TZ)
                    rows.append({
                        "date_local": tin.strftime("%Y-%m-%d"), "enter_local": tin.strftime("%Y-%m-%d %H:%M:%S"),
                        "segment": seg, "direction": "NB" if nb else "SB",
                        "vehicle_id": veh, "trip_id": trip, "route_id": g.route_id.iloc[0],
                        "travel_s": round(secs, 1), "speed_kmh": round(L / secs * 3.6, 1),
                        "pings_inside": len(inside), "max_gap_s": round(max_gap, 1)})
    out = pd.DataFrame(rows)
    if len(out):  # one traversal per vehicle/trip/segment/direction: keep the shortest plausible
        out = out.sort_values("travel_s").drop_duplicates(["vehicle_id", "trip_id", "segment", "direction"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    if a.all:
        files = sorted((RAW / "bus").glob("*.csv"))
    else:
        day = a.date or (dt.datetime.now(TZ) - dt.timedelta(days=1)).strftime("%Y-%m-%d")
        files = [RAW / "bus" / f"{day}.csv"]
    for p in files:
        if not p.exists():
            print("missing", p)
            continue
        t = day_traversals(p)
        if len(t):
            upsert(DATA / "bus" / f"traversals_{p.stem[:7]}.csv", t,
                   ["date_local", "segment", "direction", "vehicle_id", "trip_id"])
        print(p.stem, len(t), "traversals")


if __name__ == "__main__":
    main()
