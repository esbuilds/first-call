"""B2: the Elk River 2014 replay. The same downstream walk as the Cape Fear store, run in Relate over a
corridor built from the Kentucky intake layer and NLDI's downstream mainstem.

From the Freedom Industries tank reach (comid ELK_START), the NLDI downstream mainstem out to
ELK_DISTANCE_KM gives the reaches. Their NHDPlus attributes go through the pipeline's own loader and
edges (pipeline.nhd), the Kentucky DOW intakes snap with pipeline.intakes at SNAP_KM, and the reaches
are merged into segments with pipeline.segments, exactly as build_store does for the Cape Fear. The
graph is loaded into an in-memory Relate database (relate.connect(":memory:")) with the same loader
(build_store.load_graph), and the walk is the page's own pin query, QUERIES["call_list_river_seg"],
started from the segment that holds the start reach.

Kentucky side only. Ohio, West Virginia and Indiana publish no intake points, so nothing downstream of
the Kentucky line is a system here. See docs/decisions/replays.md.

The flow clock (pipeline/flow.py) runs here too, as its gate: ELK_GAUGES with their January 2014 daily
flow become Gauge and Reading nodes, and QUERIES["clock_at_seg"] from ELK_RELEASE steps through them. USGS
first measured the chemical at Louisville about day 8; the mean-flow clock says 10.6 days.
"""
from __future__ import annotations
import json
from pathlib import Path

import relate

from pipeline.build_store import load_graph, load_statements
from pipeline.fetch import fetch_kentucky_intakes, fetch_nhdplus_attrs, fetch_nldi_downstream
from pipeline.intakes import Intake, snap_intakes
from pipeline.nhd import downstream_edges, load_reaches
from pipeline.flow import assign as assign_gauges, fetch_gauge, readings
from pipeline.queries import QUERIES, pin_offset
from pipeline.segments import merge_segments

# The Freedom Industries tank, Elk River (real-world.md section A). A hand-picked pin: the reach is 1.17 km
# long and the choice is not checked against the tank's coordinates.
ELK_START = 19325143
ELK_DISTANCE_KM = 1400
# The pipeline's river tolerance (pipeline.intakes.snap_intakes), used for lake intakes too so the replay
# stays as docs/decisions/replays.md reports it.
SNAP_KM = 0.3

# The release was found on January 9, 2014. Gauges on the corridor below the tank, upstream first; each
# segment takes the first one downstream (flow.assign), so the Kanawha reads Charleston and the Ohio reads
# Greenup Dam and then Louisville.
ELK_RELEASE = "2014-01-09"
ELK_WINDOWS = [("2014-01-09", "2014-01-31")]
ELK_GAUGES = [("03198000", "Kanawha River at Charleston"), ("03216600", "Ohio River at Greenup Dam"),
              ("03294500", "Ohio River at Louisville")]

# Same node keys and relationship types as build_store.SCHEMA, for the labels this corridor has.
REPLAY_SCHEMA = {
    "nodes": {"Seg": "id", "Intake": "id", "Utility": "pwsid", "Gauge": "site", "Reading": "id"},
    "rels": {"FLOWS_TO": ["Seg", "Seg"], "DRAWS_FROM": ["Intake", "Seg"], "OPERATES": ["Utility", "Intake"],
             "GAUGED_BY": ["Seg", "Gauge"], "READ": ["Gauge", "Reading"]},
    "fulltext": {},
}


def load_ky_intakes_from_features(features: list[dict]) -> list[Intake]:
    """Kentucky DOW intake features as the pipeline's Intake shape.

    The layer has no PWSID prefix (so KY is added) and no availability field, so every intake is
    treated as permanent. That is an assumption, stated in the replay doc.
    """
    out: list[Intake] = []
    for f in features:
        p = f["properties"]
        pwsid = "KY" + p["PWSID"].strip()
        lon, lat = f["geometry"]["coordinates"][:2]
        out.append({"id": f"{pwsid}-{p['WWID'].strip()}", "name": p["Facility"].strip(), "pwsid": pwsid,
                    "lat": lat, "lon": lon, "availability": "Permanent"})
    return out


def load_ky_intakes(path: Path) -> list[Intake]:
    return load_ky_intakes_from_features(json.loads(Path(path).read_text())["features"])


def build_graph(start: int = ELK_START, distance_km: float = ELK_DISTANCE_KM) -> tuple[dict, dict]:
    """The corridor as a graph.json-shaped dict, and the pin the walk starts from.

    Returns (graph, pin) where pin is the parameter dict for QUERIES["call_list_river_seg"]
    (seg_id, km, hours, velocity_missing, missing_km), the offset from the start reach to the end of
    its segment.
    """
    dm = fetch_nldi_downstream(start, distance_km)
    comids = [f["properties"]["nhdplus_comid"] for f in json.loads(dm.read_text())["features"]]
    reaches = load_reaches(fetch_nhdplus_attrs(comids))
    edges = downstream_edges(reaches)
    intakes = load_ky_intakes(fetch_kentucky_intakes())
    snapped = snap_intakes(intakes, reaches, tol_km=SNAP_KM, lake_tol_km=SNAP_KM)
    segs, seg_edges = merge_segments(reaches, edges, set(snapped.values()))
    owner = {c: sid for sid, s in segs.items() for c in s["comids"]}

    def seg_dict(sid):
        s = segs[sid]
        return {"id": sid, "comids": s["comids"], "km": [round(reaches[c]["length_km"], 4) for c in s["comids"]],
                "hours": [None if reaches[c]["hours"] is None else round(reaches[c]["hours"], 4)
                          for c in s["comids"]]}

    def offset(sid, c):
        off = pin_offset(seg_dict(sid), c)
        return {"km": round(off["km"], 4), "hours": round(off["hours"], 4),
                "velocity_missing": off["velocity_missing"], "missing_km": round(off["missing_km"], 4)}

    pin = {"seg_id": owner[start], **offset(owner[start], start)}
    gauges = [fetch_gauge(site, name, ELK_WINDOWS) for site, name in ELK_GAUGES]
    off = [g["site"] for g in gauges if g["comid"] not in owner]
    if off:
        raise SystemExit(f"Elk gauges not on the corridor: {off}")
    gix = assign_gauges(seg_edges, owner, gauges)
    graph = {
        "load": load_statements(REPLAY_SCHEMA, {"FLOWS_TO", "DRAWS_FROM"}),
        "nodes": {
            "Seg": [{"id": sid, "name": s["name"], "tidal": reaches[s["comids"][0]]["tidal"], "gix": gix.get(sid)}
                    for sid, s in sorted(segs.items())],
            "Gauge": [{"site": g["site"], "name": g["name"], "ix": ix, "qa_cfs": g["qa_cfs"], "da_sqmi": g["da_sqmi"]}
                      for ix, g in enumerate(gauges)],
            "Reading": [{"id": f'{g["site"]}:{r["date"]}', **r} for g in gauges for r in readings(g, ELK_WINDOWS)],
            "Intake": [{**i, "comid": snapped.get(i["id"])} for i in sorted(intakes, key=lambda i: i["id"])],
            "Utility": [{"pwsid": p, "name": None, "population": None}
                        for p in sorted({i["pwsid"] for i in intakes})],
        },
        "rels": {
            "FLOWS_TO": [{"a": e["a"], "b": e["b"], "p": {
                "km": round(e["km"], 4), "hours": round(e["hours"], 4), "tidal": e["tidal"], "pool": e["pool"],
                "velocity_missing": e["velocity_missing"], "missing_km": round(e["missing_km"], 4),
                "entry": e["entry"]}} for e in sorted(seg_edges, key=lambda e: (e["a"], e["b"]))],
            "DRAWS_FROM": [{"a": iid, "b": owner[c], "p": offset(owner[c], c)}
                           for iid, c in sorted(snapped.items())],
            "OPERATES": [{"a": i["pwsid"], "b": i["id"]} for i in sorted(intakes, key=lambda i: i["id"])],
            "GAUGED_BY": [{"a": sid, "b": gauges[ix]["site"]} for sid, ix in sorted(gix.items())],
            "READ": [{"a": g["site"], "b": f'{g["site"]}:{r["date"]}'} for g in gauges for r in readings(g, ELK_WINDOWS)],
        },
    }
    return graph, pin


def open_store(graph: dict):
    """An in-memory Relate database holding the corridor. Nothing is written to disk."""
    con = relate.connect(":memory:")
    load_graph(con, graph)
    return con


def walk(con, pin: dict) -> list[dict]:
    """One row per intake system: its least-km path from the start, sorted by river km.

    The Cypher is the page's pin walk (QUERIES["call_list_river_seg"]). Per system, the first row by
    (river km, intake) is kept, as pipeline.queries.call_list does.
    """
    params = {"seg_id": pin["seg_id"], "km": pin["km"], "hours": pin["hours"],
              "velocity_missing": pin["velocity_missing"], "missing_km": pin["missing_km"]}
    rows = [dict(r) for r in con.execute(QUERIES["call_list_river_seg"], params).fetchall()]
    rows.sort(key=lambda r: (r["river_km"], r["pwsid"], r["intake"], r["segs"]))
    first: dict[str, dict] = {}
    for r in rows:
        first.setdefault(r["pwsid"], r)
    return [{"pwsid": r["pwsid"], "intake": r["intake"], "river_km": r["river_km"], "hours": r["hours"],
             "missing_km": r["missing_km"], "pool": r["pool"], "tidal": r["tidal"]}
            for r in sorted(first.values(), key=lambda r: r["river_km"])]


def flow_clock(con, pin: dict, date: str = ELK_RELEASE) -> dict[str, float | None]:
    """Hours to each intake system at the flows recorded from date (QUERIES["clock_at_seg"])."""
    params = {"seg_id": pin["seg_id"], "km": pin["km"], "hours": pin["hours"], "date": date}
    return {r["pwsid"]: r["hours_at"] for r in con.execute(QUERIES["clock_at_seg"], params).fetchall()}


def run_flow(start: int = ELK_START, distance_km: float = ELK_DISTANCE_KM) -> tuple[list[dict], dict]:
    """The walk and the flow clock from ELK_RELEASE, from one in-memory store."""
    graph, pin = build_graph(start, distance_km)
    con = open_store(graph)
    try:
        return walk(con, pin), flow_clock(con, pin)
    finally:
        con.close()


def run(start: int = ELK_START, distance_km: float = ELK_DISTANCE_KM) -> list[dict]:
    """Build the corridor from cache, load it into memory, walk it, close it."""
    graph, pin = build_graph(start, distance_km)
    con = open_store(graph)
    try:
        return walk(con, pin)
    finally:
        con.close()


if __name__ == "__main__":
    rows, at = run_flow()
    for r in rows:
        h = at.get(r["pwsid"])
        print(f"{r['pwsid']}  {r['intake']:20s} km {r['river_km']:8.1f}  h {r['hours']:7.1f} "
              f"({r['hours'] / 24:4.1f} d)  at {ELK_RELEASE} flows: " + ("n/a" if h is None else f"{h:7.1f} h ({h / 24:4.1f} d)"))
    print("Kentucky side only; Ohio, West Virginia and Indiana publish no intake points.")
