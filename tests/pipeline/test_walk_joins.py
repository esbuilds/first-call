"""The page's "307 joins" line (web/app.js, the Cypher drawer for Asheboro's call list), measured from data/raw.

Rule, the flat arm's (eval/arms.py prompt; tests/eval/test_amendments.py): reach A joins reach B when A's last
vertex equals B's first vertex, plus the bridged gaps (a reach end within 5 m of a reach start, pipeline.nhd).
A join count is breadth-first hops from the outfall's reach. Intakes snap to reaches as build_store snaps them.
The line counts to the last intake on the list (Global Cellulose Fiber, Riegelwood, km 368.7); exact joins
alone give the same 307. data/raw is not committed, so this skips on a clean clone.

Joins to each of Asheboro's ten river systems' intakes, measured Nov 27, 2026 (both rules agree): Pilgrim's
Pride 122, Sanford 168, Harnett 203, Dunn 223, Fayetteville PWC 250, Bladen Bluffs 274, Brunswick County,
CFPUA and Pender County 304 (one reach), Global Cellulose Fiber 307.
"""
from __future__ import annotations
import json
from collections import defaultdict, deque
from pathlib import Path

import pytest
import relate

from pipeline.build_store import BBOX, STORE, cape_fear_network
from pipeline.queries import QUERIES

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
FLOWLINES = RAW / "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson"
ASHEBORO = "NC0026123001"


def hops(down, start):
    depth = {start: 0}
    todo = deque(depth)
    while todo:
        u = todo.popleft()
        for v in down[u]:
            if v not in depth:
                depth[v] = depth[u] + 1
                todo.append(v)
    return depth


@pytest.mark.skipif(not (FLOWLINES.exists() and (RAW / "nc_surface_intakes.geojson").exists()), reason="data/raw is not committed")
def test_asheboro_river_walk_is_307_joins_to_the_last_intake():
    from pipeline.fetch import fetch_intakes
    from pipeline.intakes import load_intakes, snap_intakes
    from pipeline.nhd import bridge_gaps, downstream_edges, load_reaches

    reaches = load_reaches(FLOWLINES)
    edges = downstream_edges(reaches)
    down, exact = defaultdict(list), defaultdict(list)
    for a, b in edges:
        exact[a].append(b)
    for a, b in edges + bridge_gaps(reaches, edges):
        down[a].append(b)
    comid = {f["properties"]["identifier"]: int(f["properties"]["comid"])
             for f in json.loads((RAW / "nldi_npdes_UT_8832748.geojson").read_text())["features"]}
    joins, joins_exact = hops(down, comid[ASHEBORO]), hops(exact, comid[ASHEBORO])
    assert (len(joins), max(joins.values())) == (621, 463)  # V's numbers, the same rule
    assert (len(joins_exact), max(joins_exact.values())) == (582, 435)  # exact joins only

    snapped = snap_intakes(load_intakes(fetch_intakes()), cape_fear_network(BBOX)[0])
    con = relate.connect(str(STORE), read_only=True)
    river = [dict(r) for r in con.execute(QUERIES["call_list_one"], {"start_id": ASHEBORO, "include_emergency": False, "max_sales": 3}).fetchall()
             if r["kind"] == "intake"]
    con.close()
    last = river[-1]  # rows come in river km order
    assert last["name"].startswith("GLOBAL CELLULOSE FIBER")
    reach = snapped[last["path"][-2]]
    assert joins[reach] == joins_exact[reach] == 307
    assert max(joins[snapped[r["path"][-2]]] for r in river) == 307
