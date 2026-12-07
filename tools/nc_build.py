"""Build the statewide graph for web/nc.html from the cached raw files. `make nc` runs it.

Writes web/data/nc/graph.json, rivers.geojson and intakes.geojson. Reads only data/raw/; any network call
fails the build. `python tools/nc_build.py --fetch` range-reads the one extra file it needs,
NPDES_PERM_FEATURE_COORDS.csv from ECHO's npdes_downloads.zip (the zip pipeline/fetch.py reads ICIS_PERMITS
and ICIS_FACILITIES from), into data/raw/NC_NPDES_PERM_FEATURE_COORDS.csv, waiting robots.txt's 10 s between
requests. --fetch also saves two polygon layers, one request each (neither host has a robots.txt):
NC DEQ's 17 major river basins (DEQ_BASINS_URL; Intake.basin, the two_rivers label) and NC's HUC14 hydrologic
units with their HUC8 code from NCDOT's service (HUC8_UNITS_URL; tests/pipeline/test_nc.py checks every intake's
DEQ basin against HUC8_TO_DEQ). USGS's own WBD hosts answer robots.txt with 403, so they were not read.

It reuses pipeline/build_store.py's assemble() unchanged by swapping three of its inputs in this process (the network, the outfall list, the segment breakpoints), so a change C makes to the intake
snap or the sales reaches this graph on the next run.

Choices:
- Every NHDPlus reach in the statewide file except Coastline (it chains every coastal river into one).
  A reach outside NC is kept only when NC water is both upstream and downstream of it (the Dan's loops
  through Virginia). Headwaters in another state and rivers after they leave are cut.
- A reach that starts in NC and ends in a neighbor state ends its segment, and that segment carries
  leaves_nc = the state's name. nc.html adds a state-line row from it.
- Outfalls: the Cape Fear keeps the NLDI index exactly as the main page ships it (placed = "nldi").
  Elsewhere they come from OUTFALL_SOURCES; each source returns outfalls already snapped to a reach within
  1 km and sets placed, which web/nc-list.js turns into a line of text. Only active non-stormwater permits.
  The default, feature, places each numbered outfall (001, 002...) at its own ICIS coordinates, decoded by
  decode_feature (the file mixes DD.MMSS and decimal degrees: read naively, the median Cape Fear outfall is
  33 km from NLDI's point; decoded, 0.09 km). placed = "feature" when the point is within 5 km of the
  facility's ICIS coordinates, else "feature_unchecked". A permit with no feature row falls back to its
  facility's coordinates (placed = "facility", the source the kill test used).
- The graph keeps what call_list_one and the page read: Outfall, Seg, Intake, Utility and their
  relationships. Permits, facilities, gauges and readings stay on the main page.
"""
import argparse
import csv
import gzip
import io
import json
import math
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _no_net(*a, **k):
    raise RuntimeError(f"nc_build reads data/raw only; network call refused: {a[0] if a else k}")


_urlopen = urllib.request.urlopen
if "--fetch" not in sys.argv:
    urllib.request.urlopen = _no_net

from pipeline import build_store as bs  # noqa: E402
from pipeline import fetch  # noqa: E402
from pipeline.nhd import basin, bridge_gaps, downstream_edges, load_reaches  # noqa: E402
from pipeline.permits import _facilities, _latest_permits, is_stormwater, load_outfalls  # noqa: E402

RAW = ROOT / "data" / "raw"
FEATURE_COORDS = RAW / "NC_NPDES_PERM_FEATURE_COORDS.csv"
CRAWL_DELAY = 10  # seconds, echo.epa.gov/robots.txt
OUT = ROOT / "web" / "data" / "nc"
FLOWLINES = RAW / "nhd_flowlines_-84.4_33.8_-75.4_36.6.geojson"
NEIGHBORS = {"SC": "South Carolina", "VA": "Virginia", "TN": "Tennessee", "GA": "Georgia"}
SNAP_KM = 1.0
RIVER_TOLERANCE = 0.002  # degrees, about 200 m; the main page uses 0.001 for one basin
COORD_DECIMALS = 4  # about 10 m
ACTIVE = ("EFF", "ADC", "EXP")  # effective, administratively continued, expired but not terminated
KEEP_NODES = ("Outfall", "Seg", "Intake", "Utility")
KEEP_RELS = ("DISCHARGES_TO", "FLOWS_TO", "DRAWS_FROM", "OPERATES", "BUYS_FROM")
# Relationship properties call_list_one reads. The rest stay on the main page's graph.
REL_PROPS = {"DISCHARGES_TO": ("km", "hours", "tidal", "missing_km"),
             "FLOWS_TO": ("km", "hours", "tidal", "pool", "missing_km")}
# nc.html's own statements, carried in graph.json so the page and tests/pipeline/test_nc.py read one text.
# state_line: the last place the water from a start leaves NC, as river km from the start. $km is the start's
# own reach to the end of $seg_id (DISCHARGES_TO.km for an outfall, the pin offset for a pin), the same
# measure call_list_one uses, so the row sorts in among the list's rows.
NC_QUERIES = {
    "start_seg": "MATCH (o:Outfall {id: $start_id})-[d:DISCHARGES_TO]->(s:Seg) RETURN s.id AS seg, d.km AS km",
    "state_line": (
        "MATCH (s0:Seg {id: $seg_id})\n"
        "MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,400}(x:Seg)\n"
        "WHERE x.leaves_nc IS NOT NULL\n"
        "RETURN x.id AS seg, x.name AS river, x.leaves_nc AS state, [n IN nodes(p) | n.id] AS segs,\n"
        "       $km + reduce(k = 0.0, f IN relationships(p) | k + f.km) AS river_km\n"
        "ORDER BY river_km DESC, seg LIMIT 1"),
    # two_rivers (B4): water systems that permanent sales, up to three deep through active systems, connect to
    # permanent intakes in two different NC DEQ river basins (Intake.basin, from DEQ's basin polygons). Each source
    # carries its basin, the state its water leaves NC for, if any, and the seller it is bought from.
    "two_rivers": (
        "MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)\n"
        "WHERE i.availability = 'Permanent' AND i.basin IS NOT NULL\n"
        "MATCH ANY SHORTEST (s)-[:FLOWS_TO]->{0,400}(m:Seg)\n"
        "WITH i, collect(m.leaves_nc)[0] AS leaves\n"
        "MATCH (u:Utility)-[:OPERATES]->(i)\n"
        "MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)\n"
        "WHERE all(l IN relationships(chain) WHERE l.availability = 'P')\n"
        "  AND all(x IN nodes(chain)[1..] WHERE x.active)\n"
        "WITH b, i, leaves, chain\n"
        "ORDER BY size(relationships(chain)), [n IN nodes(chain) | n.pwsid]\n"
        "WITH b, i, leaves, collect(chain)[0] AS chain\n"
        "ORDER BY b.pwsid, i.id\n"
        "WITH b, collect({intake: i.id, basin: i.basin, leaves: leaves,\n"
        "                 seller: CASE WHEN size(relationships(chain)) = 0 THEN null ELSE nodes(chain)[-2].name END}) AS feeds\n"
        "WHERE any(f IN feeds WHERE any(g IN feeds WHERE f.basin <> g.basin))\n"
        "RETURN b.pwsid AS pwsid, b.name AS name, b.population AS people, feeds\n"
        "ORDER BY name, pwsid"),
}


# ---- where a point is: NC, a neighbor state, or neither (the ocean and the sounds)

def state_rings(kml_zip: Path, codes) -> dict[str, list]:
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    with zipfile.ZipFile(kml_zip) as z:
        root = ET.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".kml"))))
    out = {}
    for pm in root.iter(f"{{{ns['k']}}}Placemark"):
        code = pm.find(".//k:SimpleData[@name='STUSPS']", ns).text
        if code in codes:
            out[code] = [[(float(x), float(y)) for x, y, *_ in (p.split(",") for p in c.text.split())]
                         for c in pm.findall(".//k:outerBoundaryIs//k:coordinates", ns)]
    return out


def _inside(x, y, ring) -> bool:
    hit = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


class Regions:
    """region(x, y): a state code from the rings, or None. A grid answers most points from the cell's
    center; only cells a state border crosses are tested exactly."""

    CELL = 0.02

    def __init__(self, rings: dict[str, list]):
        self.rings = {code: [(r, (min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r)))
                             for r in rs] for code, rs in rings.items()}
        self.border, self.cells = set(), {}
        step = self.CELL / 4
        for rs in rings.values():
            for ring in rs:
                for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
                    n = max(1, int(math.hypot(bx - ax, by - ay) / step))
                    for k in range(n + 1):
                        x, y = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
                        i, j = int(x // self.CELL), int(y // self.CELL)
                        self.border.update((i + di, j + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1))

    def exact(self, x, y):
        for code, rs in self.rings.items():
            if any(b[0] <= x <= b[2] and b[1] <= y <= b[3] and _inside(x, y, r) for r, b in rs):
                return code
        return None

    def __call__(self, x, y):
        cell = (int(x // self.CELL), int(y // self.CELL))
        if cell in self.border:
            return self.exact(x, y)
        if cell not in self.cells:
            self.cells[cell] = self.exact((cell[0] + 0.5) * self.CELL, (cell[1] + 0.5) * self.CELL)
        return self.cells[cell]


# ---- river basins: NC DEQ's 17 (the label), and HUC8 (the check, tests/pipeline/test_nc.py)

DEQ_BASINS = RAW / "nc_deq_river_basins.geojson"
DEQ_BASINS_URL = ("https://maps.deq.nc.gov/arcgis/rest/services/DEQ/ibeamservice/MapServer/1/query"
                  "?where=1%3D1&outFields=NAME&returnGeometry=true&outSR=4326&f=geojson")
HUC8_UNITS = RAW / "nc_ncdot_huc14_hucode8.geojson"
HUC8_UNITS_URL = ("https://gis11.services.ncdot.gov/arcgis/rest/services/NCDOTApp_ESM/NCDOT_HUC14/MapServer/0/query"
                  "?where=1%3D1&outFields=HUCODE8&returnGeometry=true&outSR=4326&maxAllowableOffset=0.001&f=geojson")
# USGS HUC8 subbasins in NC to the DEQ basin they nest in (names after the WBD's). Rows marked JUDGMENT straddle
# two DEQ basins or sit at the edge of one; an intake there is what the test lists for Eric, not a silent pick.
HUC8_TO_DEQ = {
    "03010102": "Roanoke", "03010103": "Roanoke", "03010104": "Roanoke", "03010106": "Roanoke", "03010107": "Roanoke",
    "03010201": "Chowan", "03010202": "Chowan", "03010203": "Chowan", "03010204": "Chowan",
    "03010205": "Pasquotank",
    "03020101": "Tar-Pamlico", "03020102": "Tar-Pamlico", "03020103": "Tar-Pamlico", "03020104": "Tar-Pamlico",
    "03020105": "Tar-Pamlico",  # JUDGMENT: Pamlico Sound, shared with Pasquotank and Neuse along the Outer Banks
    "03020106": "White Oak", "03030001": "White Oak",
    "03020201": "Neuse", "03020202": "Neuse", "03020203": "Neuse", "03020204": "Neuse",
    "03030002": "Cape Fear", "03030003": "Cape Fear", "03030004": "Cape Fear", "03030005": "Cape Fear",
    "03030006": "Cape Fear", "03030007": "Cape Fear",
    "03040101": "Yadkin-PeeDee", "03040102": "Yadkin-PeeDee", "03040103": "Yadkin-PeeDee", "03040104": "Yadkin-PeeDee",
    "03040105": "Yadkin-PeeDee", "03040201": "Yadkin-PeeDee",
    "03040202": "Yadkin-PeeDee",  # JUDGMENT: Lynches, SC-bound creeks in Union County at the Catawba line
    "03040203": "Lumber", "03040204": "Lumber", "03040206": "Lumber",
    "03040207": "Lumber",  # JUDGMENT: Carolina Coastal-Sampit, Brunswick County's coastal streams
    "03050101": "Catawba", "03050102": "Catawba", "03050103": "Catawba",
    "03050105": "Broad",  # JUDGMENT: Upper Broad, SC-bound creeks in Cleveland and Gaston at the Catawba line
    "03060101": "Savannah", "03060102": "Savannah",
    "05050001": "New", "06010103": "Watauga",
    "06010105": "French Broad", "06010106": "French Broad", "06010108": "French Broad",
    "06010202": "Little Tennessee", "06010203": "Little Tennessee", "06010204": "Little Tennessee",
    "06020002": "Hiwassee", "06020003": "Hiwassee",
}


class Polygons:
    """Point in polygon over a GeoJSON FeatureCollection: which(lon, lat) is the first feature's prop that holds it."""

    def __init__(self, path: Path, prop: str):
        self.items = []
        for f in json.loads(path.read_text())["features"]:
            g = f["geometry"]
            for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
                rings = [[tuple(p[:2]) for p in r] for r in poly]
                xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
                self.items.append((f["properties"][prop], (min(xs), min(ys), max(xs), max(ys)), rings))

    def which(self, x, y):
        for value, (x0, y0, x1, y1), rings in self.items:
            if x0 <= x <= x1 and y0 <= y <= y1 and _inside(x, y, rings[0]) and not any(_inside(x, y, h) for h in rings[1:]):
                return value
        return None


def deq_basins(intakes) -> dict[str, str | None]:
    """Intake id to its NC DEQ river basin, by the intake's own point."""
    polys = Polygons(DEQ_BASINS, "NAME")
    return {i["id"]: polys.which(i["lon"], i["lat"]) for i in intakes}


# ---- the network

def network(log):
    reaches = load_reaches(FLOWLINES)
    coast = {f["properties"]["COMID"] for f in json.loads(FLOWLINES.read_text())["features"]
             if f["properties"].get("FTYPE") == "Coastline"}
    reaches = {c: r for c, r in reaches.items() if c not in coast}
    edges = downstream_edges(reaches)
    edges += bridge_gaps(reaches, edges)
    # The main page's network is the Cape Fear basin alone, so a Cape Fear reach never flows to a reach outside it.
    # Here 44 do (38 into a canal or ditch that drains elsewhere, such as ditch 8830918 into 8830912). Dropping
    # those edges keeps every Cape Fear segment, and so every Cape Fear path, the same as the main page's.
    cape_fear = basin(edges, bs.CAPE_FEAR_MOUTH)
    leaving = [(a, b) for a, b in edges if a in cape_fear and b not in cape_fear]
    edges = [(a, b) for a, b in edges if not (a in cape_fear and b not in cape_fear)]
    region = Regions(state_rings(bs.fetch_state_outlines(), {"NC", *NEIGHBORS}))
    ours = lambda pt: region(*pt) in ("NC", None)  # noqa: E731
    touches = {c for c, r in reaches.items() if ours(r["from_node"]) or ours(r["to_node"])}
    down, up = defaultdict(list), defaultdict(list)
    for a, b in edges:
        down[a].append(b)
        up[b].append(a)

    def closure(seeds, nxt):
        seen, stack = set(seeds), list(seeds)
        while stack:
            for n in nxt[stack.pop()]:
                if n not in seen:
                    seen.add(n)
                    stack.append(n)
        return seen

    keep = closure(touches, up) & closure(touches, down)  # NC water upstream and downstream (or itself)
    exits = {}
    for c in keep:
        r = reaches[c]
        to = region(*r["to_node"])
        if ours(r["from_node"]) and to in NEIGHBORS:
            exits[c] = NEIGHBORS[to]
    log("reaches", len(reaches), "kept", len(keep), "leaving NC", len(exits), dict(Counter(exits.values())),
        "edges out of the Cape Fear dropped", len(leaving))
    reaches = {c: r for c, r in reaches.items() if c in keep}
    edges = [(a, b) for a, b in edges if a in keep and b in keep]
    return reaches, edges, exits


# ---- outfall sources outside the Cape Fear. Each takes (reaches, skip) and returns (outfalls, counts).

def _snapper(reaches, cell=0.02):
    grid = defaultdict(list)
    lines = {}
    for c, r in reaches.items():
        g = r["geometry"]
        lines[c] = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        xs = [p[0] for ln in lines[c] for p in ln]
        ys = [p[1] for ln in lines[c] for p in ln]
        for i in range(int(min(xs) // cell), int(max(xs) // cell) + 1):
            for j in range(int(min(ys) // cell), int(max(ys) // cell) + 1):
                grid[(i, j)].append(c)

    def snap(lon, lat, tol_km):
        kx, ky = 111.32 * math.cos(math.radians(lat)), 110.57
        best, seen = None, set()
        ci, cj = int(lon // cell), int(lat // cell)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for c in grid.get((ci + i, cj + j), ()):
                    if c in seen:
                        continue
                    seen.add(c)
                    for ln in lines[c]:
                        for a, b in zip(ln, ln[1:]):
                            ax, ay, bx, by = (a[0] - lon) * kx, (a[1] - lat) * ky, (b[0] - lon) * kx, (b[1] - lat) * ky
                            dx, dy = bx - ax, by - ay
                            n = dx * dx + dy * dy
                            t = 0.0 if n == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / n))
                            d = math.hypot(ax + t * dx, ay + t * dy)
                            if d <= tol_km and (best is None or (d, c) < best):
                                best = (d, c)
        return best
    return snap


def facility_outfalls(reaches, skip, exclude=frozenset()):
    """One outfall per active non-stormwater permit, at its ICIS facility coordinates, on the nearest reach within
    SNAP_KM. skip(npdes_id, comid) is true for permits or reaches another source covers (the Cape Fear)."""
    permits = _latest_permits(RAW / "NC_ICIS_PERMITS.csv")
    snap = _snapper(reaches)
    out, counts = [], Counter()
    for npdes_id, f in sorted(_facilities(RAW / "NC_ICIS_FACILITIES.csv").items()):
        p = permits.get(npdes_id)
        if npdes_id in exclude:
            continue
        if is_stormwater(npdes_id):
            counts["stormwater"] += 1
        elif not p or p.get("PERMIT_STATUS_CODE") not in ACTIVE:
            counts["not active (" + ((p or {}).get("PERMIT_STATUS_CODE") or "no status") + ")"] += 1
        elif not f["GEOCODE_LATITUDE"] or not f["GEOCODE_LONGITUDE"]:
            counts["no coordinates"] += 1
        else:
            lat, lon = float(f["GEOCODE_LATITUDE"]), float(f["GEOCODE_LONGITUDE"])
            s = snap(lon, lat, SNAP_KM)
            if not s:
                counts["no reach within 1 km"] += 1
            elif skip(npdes_id, s[1]):
                counts["in the Cape Fear (NLDI covers it)"] += 1
            else:
                counts["placed"] += 1
                out.append({"id": npdes_id, "npdes_id": npdes_id, "name": f["FACILITY_NAME"] or p.get("PERMIT_NAME") or npdes_id,
                            "comid": s[1], "permit_type": p.get("PERMIT_TYPE_CODE") or None,
                            "major": p.get("MAJOR_MINOR_STATUS_FLAG") == "M", "facility_uin": f.get("FACILITY_UIN") or None,
                            "stormwater": False, "status": p.get("PERMIT_STATUS_CODE"), "terminated": None,
                        "lat": lat, "lon": lon, "placed": "facility"})
    return out, counts


class _PoliteRange(fetch._RangeFile):
    """fetch._RangeFile with echo.epa.gov's Crawl-delay between requests."""

    def _fetch(self, start):
        time.sleep(CRAWL_DELAY)
        return super()._fetch(start)


def fetch_feature_coords() -> Path:
    """NC rows of NPDES_PERM_FEATURE_COORDS.csv (one latitude and longitude per permitted feature, such as
    outfall 001) from ECHO's npdes_downloads.zip, range-read like pipeline/fetch.py's other ECHO members.
    Runs only with --fetch; a cached file is reused."""
    if FEATURE_COORDS.exists():
        return FEATURE_COORDS
    urllib.request.urlopen = _urlopen
    time.sleep(CRAWL_DELAY)
    z = zipfile.ZipFile(_PoliteRange(fetch.NPDES_ZIP, chunk=32 * 1024 * 1024))
    info = next(i for i in z.infolist() if i.filename.endswith("NPDES_PERM_FEATURE_COORDS.csv"))
    print("range-reading", info.filename, f"{info.compress_size / 1e6:.1f} MB compressed", flush=True)
    tmp = FEATURE_COORDS.with_suffix(".tmp")
    with z.open(info) as f, tmp.open("w", newline="", encoding="utf-8") as out:
        rows = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
        w = csv.writer(out)
        header = next(rows)
        w.writerow(header)
        i = header.index("EXTERNAL_PERMIT_NMBR")
        w.writerows(r for r in rows if r[i].startswith("NC"))
    tmp.replace(FEATURE_COORDS)
    return FEATURE_COORDS


def _dms(v):
    """DD.MMSS as decimal degrees, or None when the minutes or seconds are not a valid angle."""
    d = int(v)
    m = int(round((v - d) * 100, 6))
    s = ((v - d) * 100 - m) * 100
    return None if m >= 60 or s >= 60 else d + m / 60 + s / 3600


def decode_feature(lat_text: str, lon_text: str):
    """(lat, lon) in decimal degrees from one NPDES_PERM_FEATURE_COORDS row, or None when a field is blank.

    The file mixes two encodings and no column says which. Read as decimal degrees, the median Cape Fear
    outfall lands 33 km from NLDI's point for it. The longitude's sign tells them apart:
    - a negative longitude is DD.MMSS (degrees, minutes, seconds packed into one number): 192 of the 193
      such Cape Fear rows sit nearest NLDI's point this way, and 10,436 of 10,620 statewide sit nearest
      their own facility's ICIS coordinates. Median distance to NLDI's point: 0.09 km.
    - a positive longitude is decimal degrees with the west sign dropped: 40 of 40 Cape Fear rows and
      249 of 249 statewide.
    A negative longitude whose DD.MMSS reading is not a valid angle (minutes or seconds of 60 or more)
    is read as decimal. checked_feature() then compares the result with the facility's coordinates.
    """
    try:
        lat, lon = float(lat_text), float(lon_text)
    except ValueError:
        return None
    if lon > 0:
        return lat, -lon
    dl, dn = _dms(lat), _dms(-lon)
    return (dl, -dn) if dl and dn else (lat, lon)


FEATURE_CHECK_KM = 5.0


def checked_feature(lat, lon, facility: dict) -> bool:
    """True when the decoded point is within FEATURE_CHECK_KM of the facility's own ICIS coordinates. A
    row that fails or has nothing to check against is placed as feature_unchecked and shown with A's line."""
    try:
        fy, fx = float(facility["GEOCODE_LATITUDE"]), float(facility["GEOCODE_LONGITUDE"])
    except (KeyError, TypeError, ValueError):
        return False
    return math.hypot((lat - fy) * 110.6, (lon - fx) * 111.32 * math.cos(math.radians(lat))) <= FEATURE_CHECK_KM


def feature_outfalls(reaches, skip):
    """One outfall per permitted feature with its own coordinates in ICIS (NPDES_PERM_FEATURE_COORDS), id
    <permit><feature number> like NLDI's, on the nearest reach within SNAP_KM. A permit with no feature
    coordinates falls back to facility_outfalls."""
    permits = _latest_permits(RAW / "NC_ICIS_PERMITS.csv")
    snap = _snapper(reaches)
    facs = _facilities(RAW / "NC_ICIS_FACILITIES.csv")
    out, counts, covered = [], Counter(), set()
    with FEATURE_COORDS.open(newline="", encoding="utf-8") as f:
        rows = sorted(csv.DictReader(f), key=lambda r: (r["EXTERNAL_PERMIT_NMBR"], r["PERM_FEATURE_NMBR"]))
    for r in rows:
        npdes_id, nmbr = r["EXTERNAL_PERMIT_NMBR"], r["PERM_FEATURE_NMBR"].strip()
        p = permits.get(npdes_id)
        if is_stormwater(npdes_id) or not p or p.get("PERMIT_STATUS_CODE") not in ACTIVE:
            continue
        if not (len(nmbr) == 3 and nmbr.isdigit()):  # 001, 002...; lettered features (SDO1, 001P, 001A) are not the outfall itself
            counts["feature: not a numbered outfall"] += 1
            continue
        fac = facs.get(npdes_id, {})
        pt = decode_feature(r["LATITUDE_MEASURE"], r["LONGITUDE_MEASURE"])
        if pt is None:
            continue
        lat, lon = pt
        placed = "feature" if checked_feature(lat, lon, fac) else "feature_unchecked"
        if not (33.7 < lat < 36.7 and -84.5 < lon < -75.3):
            counts["feature: coordinates outside NC"] += 1
            continue
        covered.add(npdes_id)
        s = snap(lon, lat, SNAP_KM)
        if not s:
            counts["feature: no reach within 1 km"] += 1
        elif skip(npdes_id, s[1]):
            counts["feature: in the Cape Fear (NLDI covers it)"] += 1
        else:
            counts["feature: placed " + placed] += 1
            out.append({"id": npdes_id + nmbr, "npdes_id": npdes_id, "name": fac.get("FACILITY_NAME") or p.get("PERMIT_NAME") or npdes_id,
                        "comid": s[1], "permit_type": p.get("PERMIT_TYPE_CODE") or None,
                        "major": p.get("MAJOR_MINOR_STATUS_FLAG") == "M", "facility_uin": fac.get("FACILITY_UIN") or None,
                        "stormwater": False, "status": p.get("PERMIT_STATUS_CODE"), "terminated": None,
                        "lat": lat, "lon": lon, "placed": placed})
    rest, more = facility_outfalls(reaches, skip, exclude=covered)
    return out + rest, counts + more


# Each source sets placed on its outfalls; nc.js turns placed into the line the page shows.
OUTFALL_SOURCES = {"facility": facility_outfalls, "feature": feature_outfalls}


# ---- build

def _round(geom_lines):
    out = []
    for line in geom_lines:
        pts = []
        for x, y in line:
            pt = [round(x, COORD_DECIMALS), round(y, COORD_DECIMALS)]
            if not pts or pts[-1] != pt:
                pts.append(pt)
        if len(pts) == 1:
            pts.append(pts[0])
        out.append(pts)
    return out


def build(source="feature", log=print):
    for path in ([FEATURE_COORDS] if source == "feature" else []) + [DEQ_BASINS]:
        if not path.exists():
            raise SystemExit(f"{path.relative_to(ROOT)} is missing: run python tools/nc_build.py --fetch once.")
    reaches, edges, exits = network(log)
    cape_fear = basin(edges, bs.CAPE_FEAR_MOUTH)
    nldi = [{**o, "placed": "nldi"} for o in load_outfalls(bs.fetch_nldi_npdes(bs.CAPE_FEAR_MOUTH), *bs.fetch_icis_nc())]
    nldi_permits = {o["npdes_id"] for o in nldi}
    others, counts = OUTFALL_SOURCES[source](reaches, lambda npdes_id, c: npdes_id in nldi_permits or c in cape_fear)
    log("outfalls outside the Cape Fear:", dict(counts))
    outfalls = sorted(nldi + others, key=lambda o: o["id"])
    placed = {o["id"]: o["placed"] for o in outfalls}

    merge = bs.merge_segments
    bs.cape_fear_network = lambda bbox=None: (reaches, edges, {"bbox_reaches": len(reaches), "basin_reaches": len(reaches), "bridged": []})
    bs.load_outfalls = lambda *a: outfalls
    bs.merge_segments = lambda r, e, b: merge(r, e, b | set(exits))
    bs.RIVER_TOLERANCE = RIVER_TOLERANCE
    graph, files, report = bs.assemble()

    basins = deq_basins(graph["nodes"]["Intake"])
    leaves = {f["properties"]["id"]: exits[f["properties"]["comids"][-1]]
              for f in files["rivers.geojson"]["features"] if f["properties"]["comids"][-1] in exits}
    cf_ids = {o["id"] for o in nldi}
    keep_o = {o["id"] for o in graph["nodes"]["Outfall"] if o["id"] in cf_ids or not o["stormwater"]}
    nodes = {
        "Outfall": [{**o, "lat": round(o["lat"], 5), "lon": round(o["lon"], 5), "placed": placed[o["id"]]}
                    for o in graph["nodes"]["Outfall"] if o["id"] in keep_o],
        "Seg": [{"id": s["id"], "name": s["name"], "leaves_nc": leaves.get(s["id"])} for s in graph["nodes"]["Seg"]],
        "Intake": [{**i, "basin": basins[i["id"]]} for i in graph["nodes"]["Intake"]],
        "Utility": graph["nodes"]["Utility"],
    }
    rels = {}
    for t in KEEP_RELS:
        rows = [r for r in graph["rels"][t] if t != "DISCHARGES_TO" or r["a"] in keep_o]
        if t in REL_PROPS:
            rows = [{**r, "p": {k: r["p"][k] for k in REL_PROPS[t]}} for r in rows]
        rels[t] = rows
    schema = {"nodes": {k: bs.SCHEMA["nodes"][k] for k in KEEP_NODES},
              "rels": {k: bs.SCHEMA["rels"][k] for k in KEEP_RELS},
              "fulltext": {k: v for k, v in bs.SCHEMA["fulltext"].items() if k in KEEP_NODES}}
    with_props = {t for t, rows in rels.items() if rows and "p" in rows[0]}
    counts = {"nodes": sum(map(len, nodes.values())), "relationships": sum(map(len, rels.values()))}
    nc_graph = {"version": 1, "scope": "nc", "outfall_source": source, "schema": schema, "counts": counts,
                "load": bs.load_statements(schema, with_props), "queries": NC_QUERIES, "nodes": nodes, "rels": rels}

    rivers = files["rivers.geojson"]
    for f in rivers["features"]:
        f["geometry"]["coordinates"] = _round(f["geometry"]["coordinates"])
    out = {"graph.json": nc_graph, "rivers.geojson": rivers, "intakes.geojson": files["intakes.geojson"]}
    unsnapped = [i for i in graph["nodes"]["Intake"] if i["comid"] is None]
    return out, {"exits": leaves, "unsnapped": unsnapped, "review": report["review"], "snapped": report["snapped"],
                 "outfalls": counts}


def review_markdown(info, intakes_geo) -> str:
    util = {f["properties"]["id"]: f["properties"] for f in intakes_geo["features"]}
    lines = ["# Statewide intakes to check by hand (tools/nc_build.py)", "",
             f"{info['snapped']} of {len(util)} intakes snap to a reach within 0.3 km (pipeline/intakes.py, the main page's rule).", "",
             f"## Not snapped ({len(info['unsnapped'])})", "", "| Intake | Source name | Utility | People | Lat, lon |", "|---|---|---|---|---|"]
    lines += [f"| {i['id']} | {i['name']} | {util[i['id']]['utility']} | {util[i['id']]['population'] or ''} | {i['lat']:.5f}, {i['lon']:.5f} |"
              for i in info["unsnapped"]]
    lines += ["", f"## Snapped, no name match ({len(info['review'])})", "",
              "The reach's NHDPlus name is not in the intake's source name, so the snap took the nearest reach.", "",
              "| Intake | Source name | Utility | Snapped reach (comid) | Reach name |", "|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['source']} | {util[r['id']]['utility']} | {r['comid']} | {r['reach'] or '(unnamed)'} |"
              for r in info["review"]]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="feature", choices=sorted(OUTFALL_SOURCES))
    ap.add_argument("--review", type=Path, help="write the intake review (markdown) here")
    ap.add_argument("--fetch", action="store_true", help="range-read the ICIS feature coordinates into data/raw, then stop")
    a = ap.parse_args()
    if a.fetch:
        print(fetch_feature_coords())
        for path, url in ((DEQ_BASINS, DEQ_BASINS_URL), (HUC8_UNITS, HUC8_UNITS_URL)):
            if not path.exists():
                with _urlopen(urllib.request.Request(url, headers={"User-Agent": "first-call-build"}), timeout=180) as r:
                    path.write_bytes(r.read())
            print(path)
        return
    files, info = build(a.source)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, obj in files.items():
        text = json.dumps(obj, separators=(",", ":"))
        (OUT / name).write_text(text)
        print(f"web/data/nc/{name:16} {len(text) / 1e6:6.2f} MB, gzip {len(gzip.compress(text.encode(), 6)) / 1e6:5.2f} MB")
    g = files["graph.json"]
    print("nodes", {k: len(v) for k, v in g["nodes"].items()})
    print("rels", {k: len(v) for k, v in g["rels"].items()})
    print("segments that leave NC", len(info["exits"]), "unsnapped intakes", len(info["unsnapped"]),
          "no name match", len(info["review"]))
    if a.review:
        a.review.write_text(review_markdown(info, files["intakes.geojson"]))


if __name__ == "__main__":
    main()
