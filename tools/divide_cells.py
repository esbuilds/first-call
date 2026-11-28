"""Write web/data/divide.json: the grid cells near the basin divide where a stream not in the store's river network
is closer than any reach that is, for the pin's warning (web/snap.js divideWarning).

    .venv/bin/python tools/divide_cells.py

Inputs: data/raw's NHDPlus flowlines for the store's bounding box (every reach in the box, whatever basin) and
web/data/rivers.geojson (the basin reaches the store keeps). A reach in the box but not in rivers.geojson counts
as outside the network. Coastline features are not streams and are left out.

A marked cell means exactly this: from the cell's centre, the nearest NHDPlus flowline in the box is one whose
COMID is not in rivers.geojson, and some rivers.geojson reach lies within 2.2 km. It does not say which basin that
flowline drains to: no basin code is on hand, so a Cape Fear creek the store leaves out would mark cells too.

ponytail: one test per cell, at its centre, so a pin up to about 180 m from the centre gets its cell's answer.
Finer cells (CELL below) if a pin near the line between two cells ever reads wrong; the file grows with 1/CELL.
Not caught by this: a point whose nearest mapped reach really is a basin reach though DEQ indexes it to another
basin (DEQ report 202601702, Kernersville: Reedy Fork is 118 m away; only DEQ's stream index 12- says Yadkin).
Also not covered: past the box's edges there are no outside reaches to compare, so no warning there.
tests/web/snap.test.mjs fails if this file is stale against rivers.geojson.
"""
import hashlib
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson")
RIVERS = os.path.join(ROOT, "web", "data", "rivers.geojson")
OUT = os.path.join(ROOT, "web", "data", "divide.json")
CELL = 0.0025  # degrees: about 280 m north-south, 225 m east-west here
# snap.js's search radius plus a cell's half-diagonal, so a pin under 2 km from its stream whose cell centre is a
# little past 2 km still gets its cell tested (DEQ report 202601763 is 1,951 m from Sandy Creek).
MAX_KM = 2 + 0.2
KM_PER_DEG = 111.195
BUCKET = 0.02


def pieces(coords):
    lines = [coords] if coords and isinstance(coords[0][0], (int, float)) else coords
    for line in lines:
        yield from zip(line, line[1:])


def dist_km(lat, lon, a, b):
    kx = KM_PER_DEG * math.cos(math.radians(lat))
    ax, ay = (a[0] - lon) * kx, (a[1] - lat) * KM_PER_DEG
    bx, by = (b[0] - lon) * kx, (b[1] - lat) * KM_PER_DEG
    dx, dy = bx - ax, by - ay
    n = dx * dx + dy * dy
    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / n)) if n else 0.0
    return math.hypot(ax + t * dx, ay + t * dy)


def main():
    rivers_bytes = open(RIVERS, "rb").read()
    basin = {c for f in json.loads(rivers_bytes)["features"] for c in f["properties"]["comids"]}
    buckets = {}  # (i, j) -> [(inside, a, b)]
    outside_cells = set()
    for f in json.load(open(RAW))["features"]:
        p = f["properties"]
        if p.get("FTYPE") == "Coastline" or not f["geometry"]:
            continue
        inside = p["COMID"] in basin
        for a, b in pieces(f["geometry"]["coordinates"]):
            for i in range(math.floor(min(a[0], b[0]) / BUCKET), math.floor(max(a[0], b[0]) / BUCKET) + 1):
                for j in range(math.floor(min(a[1], b[1]) / BUCKET), math.floor(max(a[1], b[1]) / BUCKET) + 1):
                    buckets.setdefault((i, j), []).append((inside, a, b))
                    if not inside:
                        outside_cells.add((i, j))

    # Only cells in reach of an outside piece can be marked: walk those buckets' neighbourhoods cell by cell.
    per = round(BUCKET / CELL)
    reach = 2  # buckets: 2 x 0.02 degrees covers 2 km of longitude at 33.7 N and above
    todo = {(bi + di, bj + dj) for bi, bj in outside_cells for di in range(-1, 2) for dj in range(-1, 2)}
    marked = []
    for bi, bj in sorted(todo):
        near = [x for di in range(-reach, reach + 1) for dj in range(-reach, reach + 1) for x in buckets.get((bi + di, bj + dj), ())]
        if not any(inside for inside, _, _ in near) or all(inside for inside, _, _ in near):
            continue
        for ci in range(bi * per, (bi + 1) * per):
            for cj in range(bj * per, (bj + 1) * per):
                lon, lat = (ci + 0.5) * CELL, (cj + 0.5) * CELL
                best_in = best_out = math.inf
                for inside, a, b in near:
                    d = dist_km(lat, lon, a, b)
                    if inside:
                        best_in = min(best_in, d)
                    else:
                        best_out = min(best_out, d)
                if best_in <= MAX_KM and best_out < best_in:
                    marked.append((cj, ci))

    # Rows by latitude index: {j: [i, run, i, run, ...]}, runs of consecutive marked cells.
    rows = {}
    for j, i in sorted(marked):
        r = rows.setdefault(j, [])
        if r and r[-2] + r[-1] == i:
            r[-1] += 1
        else:
            r += [i, 1]
    out = {"cell": CELL, "rivers_sha1": hashlib.sha1(rivers_bytes).hexdigest(), "rows": {str(j): r for j, r in rows.items()}}
    with open(OUT, "w") as fh:
        json.dump(out, fh, separators=(",", ":"))
        fh.write("\n")
    print(f"{len(marked):,} cells marked in {len(rows):,} rows, {os.path.getsize(OUT):,} bytes -> {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
