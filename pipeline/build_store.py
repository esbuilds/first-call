"""Build the Cape Fear store and the page's data files from the cached raw sources.

`make store` runs `python -m pipeline.build_store`. It assembles one graph (spec section 5)
from Tasks 2 to 5, writes it as web/data/graph.json, loads that same JSON into
store/first-call.rl with the statements graph.json carries, and writes the map files
(rivers.geojson, intakes.geojson, utilities.json, nc.geojson), agent/queries.json and its copy
web/data/queries.json, web/data/prompt.md (a copy of agent/prompt.md) and
docs/decisions/intake-review.md. Every output is a pure function of data/raw and the repo, so a
rebuild reproduces its contents (the .rl bytes differ per build).

Graph choices:
- The network is the Cape Fear basin, not the bounding box: only reaches with a downstream path
  to CAPE_FEAR_MOUTH are kept (cape_fear_network), after bridging dead ends that stop a metre or
  two short of the next reach. Store, graph.json, rivers.geojson (so the pin snap index) and the
  intake snap are all built from that set, so a pin on the Neuse, Tar, Lumber or Pee Dee finds no
  stream instead of a cut-off river.
- Breakpoints for the segment merge are every outfall comid in the loaded reaches, every
  snapped intake comid and the dams, so an outfall is always the last reach of its segment
  and DISCHARGES_TO {km, hours, tidal, missing_km} is the outfall reach itself (Ruling AC).
  missing_km on DISCHARGES_TO and FLOWS_TO is the km with no NHDPlus velocity, for the clock.
- Outfalls whose NLDI comid is not in the basin reaches are dropped (no DISCHARGES_TO
  is possible). Every intake is kept, snapped or not, so the radius contrast can count
  intakes in a circle; only snapped intakes get DRAWS_FROM.
- One Notice node (the July 22, 2026 DEQ release) names the ten notice systems (NAMED) and the
  Asheboro outfall (ABOUT). graph.json carries counts {nodes, relationships} for the page footer.
- Flow clock (pipeline/flow.py): one Gauge per USGS stream gauge in GAUGES, a Reading per gauge per day
  of flow.WINDOWS (READ), and every segment GAUGED_BY the first gauge downstream of it (else the nearest
  upstream). Seg.gix is that gauge's ix, so a statement can index a list of per-gauge daily factors
  inside a reduce over a path (query clock_at). Gauges do not split segments.
- Sales are loaded with cws_only=False (active buyers of any system type, 879 edges).
  That is the edge set that reproduces the spike's 77 / 114 totals; see
  docs/decisions/numbers.md. Utilities are every PWSID that operates an intake or appears
  in a sale; the 8 out-of-state sellers have no SDWIS NC row and get a stub {pwsid, name}.

Map files:
- rivers.geojson: one feature per segment with per-reach comids, km and hours (hours null
  where NHDPlus has no velocity), so the page can offset a pin start (Ruling AN).
- utilities.json rows add lat, lon: the centroid of the system's service area in US EPA's
  Community Water System Service Area Boundaries layer, where it has one. SDWIS has no
  coordinates (its mailing addresses put some Sanford-area systems in Charlotte), so this is
  where the map draws a buyer; the page says so.
- nc.geojson: the NC outline from the Census 1:5,000,000 cartographic boundary file.
"""
from __future__ import annotations
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import relate

from pipeline.fetch import (fetch_flowlines, fetch_icis_nc, fetch_intakes, fetch_nldi_npdes, fetch_sdwa_nc,
                            fetch_service_areas_nc, fetch_state_outlines)
from pipeline.intakes import UNSNAPPED, load_intakes, snap_intakes
from pipeline.nhd import basin, bridge_gaps, downstream_edges, load_reaches
from pipeline.permits import load_outfalls
from pipeline.queries import QUERIES, pin_offset, radius_contrast
from pipeline.sdwa import load_sales, load_utilities, source_tags
from pipeline.flow import GAUGES, assign as assign_gauges, fetch_gauge, readings
from pipeline.segments import merge_segments

# Ruling Z: the store covers the Cape Fear basin only, and this is the one place its extent lives.
# North 36.4 holds the upper Haw (Burlington, Greensboro); east -77.4 holds basin reaches east of -77.6
# (Northeast Cape Fear, Sandy Run and Juniper swamps). Tests import this constant too.
BBOX = (-80.1, 33.7, -77.4, 36.4)
CAPE_FEAR_MOUTH = 8832748  # outlet comid; NLDI UT npdes from here covers the basin

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "store" / "first-call.rl"
WEB_DATA = ROOT / "web" / "data"
AGENT_QUERIES = ROOT / "agent" / "queries.json"
AGENT_PROMPT = ROOT / "agent" / "prompt.md"
INTAKE_REVIEW = ROOT / "docs" / "decisions" / "intake-review.md"
BATCH = 5000
# The July 22, 2026 NC DEQ release (Asheboro 1,4-dioxane). The ten systems are the ones test_intakes.NOTICE
# names by intake id; test_build_store checks the two lists agree.
NOTICE = {"id": "deq-2026-07-22-asheboro", "date": "2026-07-22",
          "title": "DEQ notifies water systems of elevated 1,4-dioxane levels in Asheboro's wastewater",
          "url": "https://www.deq.nc.gov/news/press-releases/2026/07/22/"
                 "deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater"}
NOTICE_PWSIDS = ["NC0353130", "NC0353010", "NC0343045", "NC0343010", "NC0326010", "NC5009012", "NC0410045",
                 "NC0465010", "NC7071011", "NC0424820"]
NOTICE_OUTFALL = "NC0026123001"  # Asheboro WWTP outfall 001
# Douglas-Peucker tolerance for rivers.geojson, in degrees (about 100 m); see docs/decisions/wasm.md.
RIVER_TOLERANCE = 0.001
# Douglas-Peucker tolerance for nc.geojson, in degrees (about 500 m); the outline is backdrop only.
OUTLINE_TOLERANCE = 0.005
# The relate CLI compacts the store: `relate clone` rewrites it from its checkpoint without the
# load's write-ahead log (about 20 MB down to about 1 MB). The Python package has no clone call.
# The CLI's version must read what the Python package writes: relate-db 1.6.0 writes snapshot version 9, which
# needs CLI 1.6.0 (CLI 1.3.0 fails with "unsupported snapshot version 9"; relate-db 1.1.0 stores needed CLI 1.1.0 or
# later). The committed store was built by relate-db 1.1.0 and CLI 1.3.0, so it opens in CLI 1.1 or later
# (docs/relate.md, "Store versions"). RELATE_CLI in the environment overrides.
RELATE_CLI = os.environ.get("RELATE_CLI") or shutil.which("relate") or str(Path.home() / ".local" / "bin" / "relate")

# Key property of each node label, and (from label, to label) of each relationship type.
SCHEMA = {
    "nodes": {"Facility": "uin", "Permit": "npdes_id", "Outfall": "id", "Seg": "id", "Intake": "id",
              "Utility": "pwsid", "Notice": "id", "Gauge": "site", "Reading": "id"},
    "rels": {"HOLDS": ["Facility", "Permit"], "HAS_OUTFALL": ["Permit", "Outfall"],
             "DISCHARGES_TO": ["Outfall", "Seg"], "FLOWS_TO": ["Seg", "Seg"], "DRAWS_FROM": ["Intake", "Seg"],
             "OPERATES": ["Utility", "Intake"], "BUYS_FROM": ["Utility", "Utility"],
             "NAMED": ["Notice", "Utility"], "ABOUT": ["Notice", "Outfall"],
             "GAUGED_BY": ["Seg", "Gauge"], "READ": ["Gauge", "Reading"]},
    "fulltext": {"Outfall": "name", "Facility": "name", "Utility": "name"},
}


def simplify(line: list[list[float]], tol: float) -> list[list[float]]:
    """Douglas-Peucker: drop points within tol (degrees, planar) of the kept line.

    The first and last points are always kept, so reaches still join end to end.
    """
    if len(line) < 3:
        return line
    keep = {0, len(line) - 1}
    stack = [(0, len(line) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = line[i], line[j]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy)
        best, far = -1.0, -1
        for k in range(i + 1, j):
            px, py = line[k]
            d = abs(dx * (ay - py) - dy * (ax - px)) / norm if norm else math.hypot(px - ax, py - ay)
            if d > best:
                best, far = d, k
        if best > tol:
            keep.add(far)
            stack += [(i, far), (far, j)]
    return [line[k] for k in sorted(keep)]


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(x, nd)


def load_statements(schema: dict, rels_with_props: set[str]) -> dict:
    """Cypher that loads graph.json: constraints and indexes first, then one UNWIND statement per label and type.

    Each node key is a uniqueness constraint, so a duplicated key fails the load instead of doubling
    rows; the engine backs each constraint with a range index of the same name, which the rel
    statements' MATCH on the key uses. Run each node statement with {rows: <a batch of graph.json
    nodes[label]>} and each rel statement with {rows: <a batch of rels[type]>}. Rel rows are {a, b}
    endpoint keys plus p, the property map (absent for types without properties).
    """
    keys = schema["nodes"]
    idx = [f"CREATE CONSTRAINT {label.lower()}_{key} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{key} IS UNIQUE"
           for label, key in keys.items()]
    idx += [f"CREATE FULLTEXT INDEX {label.lower()}_{prop}_ft IF NOT EXISTS FOR (n:{label}) ON EACH [n.{prop}]"
            for label, prop in schema["fulltext"].items()]
    nodes = {label: f"UNWIND $rows AS r CREATE (n:{label}) SET n = r" for label in keys}
    rels = {}
    for t, (la, lb) in schema["rels"].items():
        q = f"UNWIND $rows AS r MATCH (a:{la} {{{keys[la]}: r.a}}) MATCH (b:{lb} {{{keys[lb]}: r.b}}) CREATE (a)-[x:{t}]->(b)"
        rels[t] = q + (" SET x = r.p" if t in rels_with_props else "")
    return {"indexes": idx, "nodes": nodes, "rels": rels}


def nc_outline(kml_zip: Path, tol: float = OUTLINE_TOLERANCE) -> dict:
    """North Carolina's outer rings from the Census states KML, simplified, as a GeoJSON feature."""
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    with zipfile.ZipFile(kml_zip) as z:
        root = ET.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".kml"))))
    for pm in root.iter(f"{{{ns['k']}}}Placemark"):
        if pm.find(".//k:SimpleData[@name='STUSPS']", ns).text != "NC":
            continue
        rings = []
        for c in pm.findall(".//k:outerBoundaryIs//k:coordinates", ns):
            ring = [[round(float(x), 4), round(float(y), 4)] for x, y, *_ in (p.split(",") for p in c.text.split())]
            ring = simplify(ring, tol)
            if len(ring) >= 4:
                rings.append([ring])
        return {"type": "Feature", "properties": {"name": "North Carolina", "source": "US Census cb_2024_us_state_5m"},
                "geometry": {"type": "MultiPolygon", "coordinates": rings}}
    raise SystemExit("NC not found in the Census states file")


def cape_fear_network(bbox=BBOX) -> tuple[dict, list, dict]:
    """The reaches and edges of the Cape Fear basin, and how the bounding box was trimmed to it.

    The bounding box also holds Neuse, Tar, Lumber and Pee Dee reaches. Only reaches with a
    downstream path to CAPE_FEAR_MOUTH are kept, after bridging the few dead ends that stop a
    couple of metres short of the reach they flow into (nhd.bridge_gaps), so a pin or an intake
    outside the basin never lands on a river that cannot reach the Cape Fear.
    """
    reaches = load_reaches(fetch_flowlines(bbox))
    edges = downstream_edges(reaches)
    bridges = bridge_gaps(reaches, edges)
    keep = basin(edges + bridges, CAPE_FEAR_MOUTH)
    edges = [(a, b) for a, b in edges + bridges if a in keep and b in keep]
    stats = {"bbox_reaches": len(reaches), "basin_reaches": len(keep),
             "bridged": [(a, b) for a, b in bridges if a in keep]}
    return {c: r for c, r in reaches.items() if c in keep}, edges, stats


def intake_review(intakes: list, snapped: dict, reaches: dict) -> list[dict]:
    """Snapped intakes whose reach GNIS name does not appear in the intake's source name.

    The snap prefers a reach whose name is in the source name, so these are the snaps that fell
    back to the nearest reach (a lake or reservoir intake on a named creek, or an unnamed reach)
    and are worth a look by hand.
    """
    out = []
    for i in sorted(intakes, key=lambda i: i["id"]):
        if i["id"] not in snapped:
            continue
        gnis = reaches[snapped[i["id"]]]["gnis_name"]
        if not (gnis and gnis.upper() in i["name"].upper()):
            out.append({"id": i["id"], "source": i["name"], "comid": snapped[i["id"]], "reach": gnis})
    return out


def assemble(bbox=BBOX) -> tuple[dict, dict, dict]:
    """Build the graph dict (graph.json) and the map files from the cached raw sources."""
    reaches, edges, network = cape_fear_network(bbox)
    intakes = load_intakes(fetch_intakes())
    snapped = snap_intakes(intakes, reaches)
    pws_csv, fac_csv = fetch_sdwa_nc()
    sdwis = load_utilities(pws_csv)
    sales = load_sales(fac_csv, sdwis, cws_only=False)
    permits_csv, facilities_csv = fetch_icis_nc()
    all_outfalls = load_outfalls(fetch_nldi_npdes(CAPE_FEAR_MOUTH), permits_csv, facilities_csv)
    outfalls = [o for o in all_outfalls if o["comid"] in reaches]
    dropped = [o for o in all_outfalls if o["comid"] not in reaches]

    breakpoints = {o["comid"] for o in outfalls} | set(snapped.values())
    segs, seg_edges = merge_segments(reaches, edges, breakpoints)
    owner = {c: sid for sid, s in segs.items() for c in s["comids"]}
    gauges = [fetch_gauge(site, name) for site, name in GAUGES]
    off_network = [g["site"] for g in gauges if g["comid"] not in owner]
    if off_network:
        raise SystemExit(f"gauges whose NLDI comid is not a basin reach: {off_network}")
    gix = assign_gauges(seg_edges, owner, gauges)

    missing = sorted({i["pwsid"] for i in intakes} - set(sdwis))
    if missing:  # Ruling AD fallback; never fires for the 2026Q3 files, so fail loudly instead of guessing
        raise SystemExit(f"intake PWSIDs not in SDWIS: {missing}")
    pwsids = {i["pwsid"] for i in intakes} | {s["buyer"] for s in sales} | {s["seller"] for s in sales}
    utilities = [sdwis.get(p) or {"pwsid": p, "name": p, "phone": None, "phone_ext": None} for p in sorted(pwsids)]
    tags = source_tags(pws_csv, fac_csv)

    facilities, permits = {}, {}
    for o in outfalls:
        permits[o["npdes_id"]] = {"npdes_id": o["npdes_id"], "name": o["name"], "type": o["permit_type"],
                                  "major": o["major"], "stormwater": o["stormwater"], "status": o["status"],
                                  "terminated": o["terminated"], "uin": o["facility_uin"]}
        if o["facility_uin"]:
            facilities[o["facility_uin"]] = {"uin": o["facility_uin"], "name": o["name"]}

    nodes = {
        "Facility": sorted(facilities.values(), key=lambda f: f["uin"]),
        "Permit": [{k: v for k, v in p.items() if k != "uin"} for _, p in sorted(permits.items())],
        "Outfall": [{"id": o["id"], "name": o["name"], "npdes_id": o["npdes_id"], "comid": o["comid"],
                     "lat": o["lat"], "lon": o["lon"], "major": o["major"], "stormwater": o["stormwater"]}
                    for o in outfalls],
        "Seg": [{"id": sid, "name": s["name"], "river_km_to_mouth": _r(s["km_to_mouth"], 3),
                 "tidal": reaches[s["comids"][0]]["tidal"], "gix": gix.get(sid)} for sid, s in sorted(segs.items())],
        "Intake": [{"id": i["id"], "name": i["name"], "pwsid": i["pwsid"], "lat": i["lat"], "lon": i["lon"],
                    "availability": i["availability"], "comid": snapped.get(i["id"])}
                   for i in sorted(intakes, key=lambda i: i["id"])],
        # own_source and primary_source (pipeline/sdwa.py source_tags) ride on the nodes only; utilities.json keeps its fields.
        "Utility": [{**u, **tags.get(u["pwsid"], {})} for u in utilities],
        "Gauge": [{"site": g["site"], "name": g["name"], "ix": ix, "comid": g["comid"], "lat": g["lat"], "lon": g["lon"],
                   "qa_cfs": g["qa_cfs"], "da_sqmi": g["da_sqmi"]} for ix, g in enumerate(gauges)],
        "Reading": [{"id": f'{g["site"]}:{r["date"]}', **r} for g in gauges for r in readings(g)],
    }

    def out_reach(o):
        r = reaches[o["comid"]]
        return {"km": _r(r["length_km"]), "hours": _r(r["hours"] or 0.0), "tidal": r["tidal"],
                "velocity_missing": r["hours"] is None, "missing_km": _r(r["length_km"] if r["hours"] is None else 0.0)}

    def intake_reach(iid, c):
        # The intake's offset to the end of its segment, from the same rounded per-reach values as
        # rivers.geojson, so an intake start matches a pin dropped on the intake's reach.
        s = segs[owner[c]]
        off = pin_offset({"id": owner[c], "comids": s["comids"], "km": [_r(reaches[x]["length_km"]) for x in s["comids"]],
                          "hours": [_r(reaches[x]["hours"]) for x in s["comids"]]}, c)
        return {"km": _r(off["km"]), "hours": _r(off["hours"]), "velocity_missing": off["velocity_missing"],
                "missing_km": _r(off["missing_km"])}

    rels = {
        "HOLDS": [{"a": p["uin"], "b": n} for n, p in sorted(permits.items()) if p["uin"]],
        "HAS_OUTFALL": [{"a": o["npdes_id"], "b": o["id"]} for o in outfalls],
        "DISCHARGES_TO": [{"a": o["id"], "b": owner[o["comid"]], "p": out_reach(o)} for o in outfalls],
        "FLOWS_TO": [{"a": e["a"], "b": e["b"],
                      "p": {"km": _r(e["km"]), "hours": _r(e["hours"]), "tidal": e["tidal"], "pool": e["pool"],
                            "velocity_missing": e["velocity_missing"], "missing_km": _r(e["missing_km"]),
                            "entry": e["entry"]}}
                     for e in sorted(seg_edges, key=lambda e: (e["a"], e["b"]))],
        "DRAWS_FROM": [{"a": iid, "b": owner[c], "p": intake_reach(iid, c)} for iid, c in sorted(snapped.items())],
        "OPERATES": [{"a": i["pwsid"], "b": i["id"]} for i in sorted(intakes, key=lambda i: i["id"])],
        "BUYS_FROM": [{"a": s["buyer"], "b": s["seller"], "p": {"availability": s["availability"]}}
                      for s in sorted(sales, key=lambda s: (s["buyer"], s["seller"]))],
        "NAMED": [{"a": NOTICE["id"], "b": p} for p in NOTICE_PWSIDS],
        "ABOUT": [{"a": NOTICE["id"], "b": NOTICE_OUTFALL}],
        "GAUGED_BY": [{"a": sid, "b": gauges[ix]["site"]} for sid, ix in sorted(gix.items())],
        "READ": [{"a": g["site"], "b": f'{g["site"]}:{r["date"]}'} for g in gauges for r in readings(g)],
    }
    nodes["Notice"] = [NOTICE]
    with_props = {t for t, rows in rels.items() if rows and "p" in rows[0]}
    counts = {"nodes": sum(len(rows) for rows in nodes.values()),
              "relationships": sum(len(rows) for rows in rels.values())}
    graph = {"version": 1, "schema": SCHEMA, "counts": counts, "load": load_statements(SCHEMA, with_props),
             "nodes": nodes, "rels": rels}

    def line(geometry):
        parts = [geometry["coordinates"]] if geometry["type"] == "LineString" else geometry["coordinates"]
        out = []
        for x, y, *_ in (c for part in parts for c in part):
            pt = [round(x, 5), round(y, 5)]
            if not out or out[-1] != pt:
                out.append(pt)
        return simplify(out, RIVER_TOLERANCE)

    rivers = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"id": sid, "name": s["name"], "comids": s["comids"],
                                           "km": [_r(reaches[c]["length_km"]) for c in s["comids"]],
                                           "hours": [_r(reaches[c]["hours"]) for c in s["comids"]]},
         "geometry": {"type": "MultiLineString", "coordinates": [line(reaches[c]["geometry"]) for c in s["comids"]]}}
        for sid, s in sorted(segs.items())]}
    by_pwsid = {u["pwsid"]: u for u in utilities}
    intake_geo = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(i["lon"], 5), round(i["lat"], 5)]},
         "properties": {"id": i["id"], "name": i["name"], "pwsid": i["pwsid"],
                        "utility": by_pwsid[i["pwsid"]]["name"], "population": by_pwsid[i["pwsid"]].get("population"),
                        "availability": i["availability"],
                        "seg": owner[snapped[i["id"]]] if i["id"] in snapped else None}}
        for i in sorted(intakes, key=lambda i: i["id"])]}
    centroids = json.loads(fetch_service_areas_nc().read_text())
    placed = [{**u, "lat": round(centroids[u["pwsid"]][0], 5), "lon": round(centroids[u["pwsid"]][1], 5)}
              if u["pwsid"] in centroids else u for u in utilities]
    outline = {"type": "FeatureCollection", "features": [nc_outline(fetch_state_outlines())]}
    files = {"rivers.geojson": rivers, "intakes.geojson": intake_geo, "utilities.json": placed, "nc.geojson": outline}
    report = {**network, "outfalls_dropped": len(dropped), "snapped": len(snapped),
              "review": intake_review(intakes, snapped, reaches)}
    return graph, files, report


def load_graph(con, graph: dict, batch: int = BATCH) -> None:
    """Load a graph.json dict into an open connection with the statements it carries."""
    load = graph["load"]
    for q in load["indexes"]:
        con.execute(q)
    for label, q in load["nodes"].items():
        rows = graph["nodes"][label]
        for i in range(0, len(rows), batch):
            con.execute(q, {"rows": rows[i:i + batch]})
    for t, q in load["rels"].items():
        rows = graph["rels"][t]
        for i in range(0, len(rows), batch):
            con.execute(q, {"rows": rows[i:i + batch]})


def write_store(graph: dict, store: Path = STORE, inspect=None):
    """Load graph into a scratch file in a temp dir, run inspect(con) on it, then compact it to store.

    The scratch file never lives beside the store, so the agent's work copy
    (store/first-call.work.rl, made by `make agent`) is never touched.
    """
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "build.rl"
        con = relate.connect(str(work))
        load_graph(con, graph)
        out = inspect(con) if inspect else None
        con.close()
        store.parent.mkdir(parents=True, exist_ok=True)
        store.unlink(missing_ok=True)
        subprocess.run([RELATE_CLI, "clone", str(work), str(store)], check=True, capture_output=True)
    return out


def _dump(path: Path, obj) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), sort_keys=False))
    return path.stat().st_size


def review_markdown(report: dict) -> str:
    """docs/decisions/intake-review.md: the snaps to check by hand, regenerated by every build."""
    lines = [
        "# Intakes to check by hand",
        "",
        "Generated by `make store` (pipeline/build_store.py, `intake_review`). Do not edit by hand.",
        "",
        "Each intake snaps to the nearest Cape Fear basin reach within 0.3 km (1.0 km when the source "
        "name is a lake or reservoir), preferring a reach whose "
        "NHDPlus name (GNIS) appears in the intake's source name. These intakes snapped to a reach whose "
        "name does not appear in the source name, so the snap fell back to the nearest reach. A "
        "mismatch does not make the snap wrong (a lake intake sits on the creek that feeds the lake, "
        "and some source names give the water authority rather than the river); it means no name "
        "confirms it. Each is worth a look on a map before a call list that depends on it is trusted.",
        "",
        f"{report['snapped']} of the store's intakes are snapped to a basin reach; {len(report['review'])} "
        "of them are listed here.",
        "",
        "| Intake | Source name | Snapped reach (comid) | Reach name |",
        "|---|---|---|---|",
    ]
    lines += [f"| {r['id']} | {r['source']} | {r['comid']} | {r['reach'] or '(unnamed)'} |" for r in report["review"]]
    lines += ["", "## Permanent basin intakes left unsnapped", "",
              "Kept in `pipeline/intakes.py` (`UNSNAPPED`); `tests/pipeline/test_intakes.py` fails on any other.", "",
              "| Intake | Reason |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(UNSNAPPED.items())] or ["| (none) | Every permanent basin intake snaps. |"]
    return "\n".join(lines) + "\n"


def main() -> None:
    graph, files, report = assemble()
    sizes = {"web/data/graph.json": _dump(WEB_DATA / "graph.json", graph)}
    for name, obj in files.items():
        sizes[f"web/data/{name}"] = _dump(WEB_DATA / name, obj)
    text = json.dumps(QUERIES, indent=2) + "\n"
    for path in (AGENT_QUERIES, WEB_DATA / "queries.json"):  # the page and the agent share one contract
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    # The Ask panel reads its system prompt beside the page data; agent/prompt.md is the source.
    (WEB_DATA / "prompt.md").write_bytes(AGENT_PROMPT.read_bytes())
    # The eval page's answer check resolves common names with the eval's frozen alias table; eval/web/ is the source.
    (WEB_DATA / "aliases.json").write_bytes((ROOT / "eval" / "web" / "aliases.json").read_bytes())
    INTAKE_REVIEW.write_text(review_markdown(report))

    def inspect(con):
        counts = {label: con.execute(f"MATCH (n:{label}) RETURN count(n) AS n").fetchone()["n"]
                  for label in SCHEMA["nodes"]}
        counts.update({t: con.execute(f"MATCH ()-[r:{t}]->() RETURN count(r) AS n").fetchone()["n"]
                       for t in SCHEMA["rels"]})
        return counts, radius_contrast(con, "NC0026123001")

    counts, contrast = write_store(graph, STORE, inspect)
    sizes["store/first-call.rl"] = STORE.stat().st_size

    for k, v in counts.items():
        print(f"{k:14} {v:>7,}")
    for k, v in sizes.items():
        print(f"{k:28} {v / 1e6:8.2f} MB")
    print("radius contrast (Asheboro, 50 mi):", contrast)
    print(f"basin: {report['basin_reaches']:,} of {report['bbox_reaches']:,} bbox reaches, "
          f"{len(report['bridged'])} gaps bridged {report['bridged']}, "
          f"{report['outfalls_dropped']} NLDI outfalls off the basin network, "
          f"{report['snapped']} intakes snapped, {len(report['review'])} to review")


if __name__ == "__main__":
    sys.exit(main())
