"""The statewide graph (tools/nc_build.py, web/data/nc/graph.json) against a plain Python walk, outside the Cape Fear.

tests/web/nc.test.mjs holds the Cape Fear rows to the main page's. Here, in every other basin: the river systems
call_list_one returns equal the utilities whose intakes a breadth-first walk down FLOWS_TO reaches, and state_line
answers exactly when that walk reaches a segment that leaves North Carolina.
"""
from __future__ import annotations
import json
import sys
from collections import defaultdict
from pathlib import Path

import pytest
import relate

from pipeline.build_store import load_graph
from pipeline.queries import QUERIES

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import nc_build  # noqa: E402

GRAPH = ROOT / "web" / "data" / "nc" / "graph.json"
PER_BASIN = 3
MIN_BASIN = 10  # outfalls; smaller outlets (a creek to the sound) are covered by the larger basins' code path


# ---- decode_feature, on rows checked by hand against NLDI's point for the same outfall

@pytest.mark.parametrize("row, nldi", [
    (("36.0453", "-79.4812"), (36.08127, -79.80324)),  # NC0081426 001: DD.MMSS, 29.6 km off read as decimal
    (("35.1731", "-78.4109"), (35.29213, -78.68501)),  # NC0043176 001: DD.MMSS
    (("35.6019", "79.3269"), (35.60197, -79.32684)),   # NC0039349 001: decimal, west sign dropped
    (("35.5978", "79.0511"), (35.59792, -79.05147)),   # NC0040711 001: decimal, west sign dropped
])
def test_decode_feature_lands_on_nldis_point(row, nldi):
    lat, lon = nc_build.decode_feature(*row)
    assert abs(lat - nldi[0]) * 110.6 < 0.1 and abs(lon - nldi[1]) * 91 < 0.1, (lat, lon)


def test_decode_feature_edge_cases():
    assert nc_build.decode_feature("", "") is None
    assert nc_build.decode_feature("35.6019", "-79.3269") == (35.6019, -79.3269)  # 60 minutes: not DD.MMSS, read as decimal
    assert nc_build.checked_feature(35.6019, -79.3269, {"GEOCODE_LATITUDE": "35.601944", "GEOCODE_LONGITUDE": "-79.326944"})
    assert not nc_build.checked_feature(35.6019, -79.3269, {"GEOCODE_LATITUDE": "36.0", "GEOCODE_LONGITUDE": "-79.3"})
    assert not nc_build.checked_feature(35.6019, -79.3269, {})


# ---- the graph

@pytest.fixture(scope="module")
def nc(tmp_path_factory):
    if not GRAPH.exists():
        pytest.skip("web/data/nc/graph.json not built (make nc)")
    g = json.loads(GRAPH.read_text())
    con = relate.connect(str(tmp_path_factory.mktemp("nc") / "nc.rl"))
    load_graph(con, g)
    yield con, g
    con.close()


def walk(g):
    down = defaultdict(list)
    for e in g["rels"]["FLOWS_TO"]:
        down[e["a"]].append(e["b"])
    return down


def reach_from(seg, down):
    seen, todo = {seg}, [seg]
    while todo:
        for b in down[todo.pop()]:
            if b not in seen:
                seen.add(b)
                todo.append(b)
    return seen


def samples(g, down):
    """PER_BASIN outfalls (first, middle, last by id) from every outlet with MIN_BASIN or more non-Cape Fear outfalls."""
    seg_of = {r["a"]: r["b"] for r in g["rels"]["DISCHARGES_TO"]}
    by_outlet = defaultdict(list)
    for o in sorted(g["nodes"]["Outfall"], key=lambda o: o["id"]):
        if o["placed"] == "nldi":
            continue
        reached = reach_from(seg_of[o["id"]], down)
        ends = [s for s in reached if not down.get(s)] or reached  # a closed loop of ditches has no end
        by_outlet[min(ends)].append((o["id"], reached))
    out = []
    for group in by_outlet.values():
        if len(group) >= MIN_BASIN:
            out += [group[0], group[len(group) // 2], group[-1]][:PER_BASIN]
    return out


def test_every_basin_agrees_with_a_python_walk(nc):
    con, g = nc
    down = walk(g)
    intake_seg = defaultdict(set)
    for d in g["rels"]["DRAWS_FROM"]:
        intake_seg[d["b"]].add(d["a"])
    operator = {r["b"]: r["a"] for r in g["rels"]["OPERATES"]}
    leaves = {s["id"] for s in g["nodes"]["Seg"] if s["leaves_nc"]}
    picked = samples(g, down)
    assert len(picked) >= 30, f"only {len(picked)} sampled outfalls"
    with_list = crossing = 0
    for oid, reached in picked:
        want = {operator[i] for s in reached for i in intake_seg[s]}
        rows = con.execute(QUERIES["call_list_one"], {"start_id": oid, "include_emergency": False, "max_sales": 0}).fetchall()
        assert {r["pwsid"] for r in rows} == want, oid
        with_list += bool(want)
        seg = con.execute(g["queries"]["start_seg"], {"start_id": oid}).fetchone()
        line = con.execute(g["queries"]["state_line"], {"seg_id": seg["seg"], "km": seg["km"]}).fetchall()
        assert bool(line) == bool(reached & leaves), oid
        if line:
            crossing += 1
            assert line[0]["seg"] in leaves and line[0]["state"] in nc_build.NEIGHBORS.values()
    assert with_list >= 10 and crossing >= 10, (with_list, crossing)


def test_statement_text_is_the_main_pages(nc):
    _, g = nc
    shipped = json.loads((ROOT / "web" / "data" / "queries.json").read_text())
    assert shipped["call_list_one"] == QUERIES["call_list_one"]
    assert set(g["queries"]) == {"start_seg", "state_line", "two_rivers"}


def two_rivers_walk(g):
    """two_rivers in plain Python: {buyer pwsid: {intake: basin}} for systems fed through permanent sales (up to three,
    through active systems) by permanent intakes in two different DEQ basins."""
    util = {u["pwsid"]: u for u in g["nodes"]["Utility"]}
    snapped = {d["a"] for d in g["rels"]["DRAWS_FROM"]}
    operator = {r["b"]: r["a"] for r in g["rels"]["OPERATES"]}
    basin = {i["id"]: i["basin"] for i in g["nodes"]["Intake"]
             if i["availability"] == "Permanent" and i["basin"] and i["id"] in snapped}
    buyers = defaultdict(list)
    for s in g["rels"]["BUYS_FROM"]:
        if s["p"]["availability"] == "P":
            buyers[s["b"]].append(s["a"])
    feeds = defaultdict(set)
    for i in basin:
        frontier, seen = [(operator[i], 0)], {operator[i]}
        while frontier:
            x, depth = frontier.pop()
            feeds[x].add(i)
            if depth < 3:
                for b in buyers[x]:
                    if b not in seen and util[b].get("active"):
                        seen.add(b)
                        frontier.append((b, depth + 1))
    return {b: {i: basin[i] for i in ins} for b, ins in feeds.items() if len({basin[i] for i in ins}) >= 2}


def test_two_rivers_statement_agrees_with_a_python_walk(nc):
    con, g = nc
    rows = con.execute(g["queries"]["two_rivers"]).fetchall()
    got = {r["pwsid"]: {f["intake"]: f["basin"] for f in r["feeds"]} for r in rows}
    assert got == two_rivers_walk(g)
    util = {u["pwsid"]: u for u in g["nodes"]["Utility"]}
    # bigswing.md B4 found 27 and 314,015; DEQ basins gave the same before the lake snaps. The 0.5 km lake rule put Chatham
    # Co-North on Jordan Lake (Cape Fear; it buys from Durham, Neuse): 31 / 338,180. Statesville's hand snap on the South
    # Yadkin (Yadkin-PeeDee; it also draws from the Catawba) adds it and its four buyers.
    assert (len(got), sum(util[p].get("population") or 0 for p in got)) == (36, 408_268)
    assert [r["name"] for r in rows] == sorted(r["name"] for r in rows)


# NC0175010-S01 (Tryon, Lake Lanier) sits on the South Carolina line, outside both NC polygon layers: no basin.
NO_BASIN = {"NC0175010-S01"}


@pytest.mark.skipif(not (nc_build.DEQ_BASINS.exists() and nc_build.HUC8_UNITS.exists()),
                    reason="basin polygons not fetched (python tools/nc_build.py --fetch)")
def test_every_intakes_deq_basin_agrees_with_its_huc8(nc):
    _, g = nc
    huc = nc_build.Polygons(nc_build.HUC8_UNITS, "HUCODE8")
    disagree, unplaced = [], set()
    for i in g["nodes"]["Intake"]:
        h = huc.which(i["lon"], i["lat"])
        if i["basin"] is None or h is None:
            unplaced.add(i["id"])
        elif nc_build.HUC8_TO_DEQ[h] != i["basin"]:
            disagree.append((i["id"], i["name"], i["basin"], h, nc_build.HUC8_TO_DEQ[h]))
    assert disagree == [] and unplaced == NO_BASIN, (disagree, unplaced)


def test_hand_snaps_are_pinned_to_their_reasons_and_used(nc):
    """Each hand snap names its source and the reach it takes; the statewide graph draws from exactly that reach."""
    from pipeline.intakes import HAND_SNAPS, LAKE_TOL_KM
    _, g = nc
    assert LAKE_TOL_KM == 1.0
    assert {k: (c, r.split(":")[0]) for k, (c, r) in HAND_SNAPS.items()} == {
        "NC0160010-S06": (9755484, "Charlotte Water's LAKE NORMAN intake"),
        "NC0160010-S05": (9755528, "Charlotte Water's MT ISLAND LAKE/CAT RIVER intake"),
        "NC0157015-S03": (19736371, "Highlands' LAKE SEQUOIA intake"),
        "NC0158010-S01": (22161566, "Mars Hill's LAUREL CREEK RESERVIOR intake"),
        "NC0377109-S01": (9215534, "Richmond County's PEE DEE RIVER intake"),
        "NC0149010-S01": (9235261, "Statesville's SOUTH FORK YADKIN RIVER intake"),
    }
    rivers = json.loads((ROOT / "web" / "data" / "nc" / "rivers.geojson").read_text())
    seg_name = {c: f["properties"]["name"] for f in rivers["features"] for c in f["properties"]["comids"]}
    assert {c: seg_name[c] for c, _ in HAND_SNAPS.values()} == {
        9755484: "Catawba River", 9755528: "Catawba River", 19736371: "Middle Creek", 22161566: "Big Laurel Creek",
        9215534: "Pee Dee River", 9235261: "South Yadkin River"}
    comid = {i["id"]: i["comid"] for i in g["nodes"]["Intake"]}
    assert all(comid[k] == c for k, (c, _) in HAND_SNAPS.items())
    assert [i["id"] for i in g["nodes"]["Intake"] if i["comid"] is None] == []
