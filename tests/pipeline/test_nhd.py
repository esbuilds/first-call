from __future__ import annotations
import heapq
import json
from collections import defaultdict

import pytest

from pipeline.build_store import BBOX
from pipeline.fetch import fetch_flowlines
from pipeline.nhd import basin, bridge_gaps, downstream_edges, load_reaches

# The one bounding box lives in pipeline.build_store; the tests share it so cache keys match.
CAPE_FEAR_BBOX = BBOX

ASHEBORO_OUTFALL = 8869804
# Intake comids from the spike's intake_hits.json. Task 4 replaces these with matched intakes.
SANFORD = 8844765
FAYETTEVILLE_PWC = 8847195
KINGS_BLUFF = 8834930


@pytest.fixture(scope="module")
def network():
    reaches = load_reaches(fetch_flowlines(CAPE_FEAR_BBOX))
    return reaches, downstream_edges(reaches)


def walk(reaches, edges, start, target):
    """Shortest-km path of comids from start to target over downstream edges."""
    nxt = defaultdict(list)
    for a, b in edges:
        nxt[a].append(b)
    best = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    while heap:
        d, c = heapq.heappop(heap)
        if c == target:
            break
        if d > best[c]:
            continue
        for n in nxt[c]:
            nd = d + reaches[n]["length_km"]
            if nd < best.get(n, 1e18):
                best[n] = nd
                prev[n] = c
                heapq.heappush(heap, (nd, n))
    assert target in best, f"{target} not reachable from {start}"
    path = [target]
    while path[-1] != start:
        path.append(prev[path[-1]])
    return path[::-1]


def test_asheboro_path_to_kings_bluff(network):
    reaches, edges = network
    path = walk(reaches, edges, ASHEBORO_OUTFALL, KINGS_BLUFF)
    km = sum(reaches[c]["length_km"] for c in path)
    assert km == pytest.approx(357.4, rel=0.01)


def test_hours_sanford_fayetteville(network):
    reaches, edges = network

    def hours_to(target):
        path = walk(reaches, edges, ASHEBORO_OUTFALL, target)
        return sum(reaches[c]["hours"] or 0 for c in path)

    assert hours_to(SANFORD) == pytest.approx(110, rel=0.05)
    assert hours_to(FAYETTEVILLE_PWC) == pytest.approx(157, rel=0.05)

    path = walk(reaches, edges, ASHEBORO_OUTFALL, KINGS_BLUFF)
    km = 0.0
    first_tidal_km = None
    for c in path:
        if reaches[c]["tidal"]:
            first_tidal_km = km
            break
        km += reaches[c]["length_km"]
    assert first_tidal_km == pytest.approx(329.7, rel=0.01)


def test_edges_from_synthetic_geometry(tmp_path):
    def feat(comid, coords):
        return {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {"COMID": comid, "LENGTHKM": 1.0, "TOTMA": 0.1, "VA_MA": 1.0,
                           "Tidal": 0, "FTYPE": "Stream/River", "GNIS_NAME": None},
        }

    features = [
        feat(1, [[0, 0], [0.5, 0], [1, 0]]),  # A: has a mid-line vertex at (0.5, 0)
        feat(2, [[1, 0], [2, 0]]),            # B: divergence branch 1 from A's end
        feat(3, [[1, 0], [1, 1]]),            # C: divergence branch 2 from A's end
        feat(4, [[2, -1], [2, 0]]),           # D: joins B at (2, 0)
        feat(5, [[2, 0], [3, 0]]),            # E: confluence of B and D
        feat(6, [[0.5, 0], [0.5, 1]]),        # M: starts on A's mid-line vertex only
        feat(7, [[3, 0], [3, 1], [3, 0]]),    # L: self-loop, start == end
    ]
    path = tmp_path / "synthetic.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    edges = set(downstream_edges(load_reaches(path)))
    assert edges == {
        (1, 2), (1, 3),  # divergence
        (2, 5), (4, 5),  # confluence
        (5, 7),          # into the self-loop
    }
    # (1, 6) absent: a mid-line touch is not an edge. (7, 7) absent: no edge to itself.


def _reach(comid, start, end, length=1.0):
    return {"comid": comid, "gnis_name": None, "length_km": length, "hours": 1.0, "tidal": False, "lake": False,
            "geometry": {"type": "LineString", "coordinates": [list(start), list(end)]},
            "from_node": start, "to_node": end}


def test_bridge_gaps_joins_only_dead_ends_within_tolerance():
    # 1 -> 2 is a clean join. 3 ends about 2 m short of 4's start (an NHDPlus digitizing gap).
    # 5 ends about 50 m from 6's start: too far, left alone. 2 already flows somewhere.
    reaches = {
        1: _reach(1, (0.0, 0.0), (0.01, 0.0)),
        2: _reach(2, (0.01, 0.0), (0.02, 0.0)),
        3: _reach(3, (0.0, 0.1), (0.01, 0.1)),
        4: _reach(4, (0.01, 0.10002), (0.02, 0.1)),
        5: _reach(5, (0.0, 0.2), (0.01, 0.2)),
        6: _reach(6, (0.01, 0.2005), (0.02, 0.2)),
        7: _reach(7, (0.02, 0.0), (0.03, 0.0)),
    }
    edges = downstream_edges(reaches)
    assert set(edges) == {(1, 2), (2, 7)}
    assert bridge_gaps(reaches, edges) == [(3, 4)]


def test_basin_keeps_reaches_that_reach_the_outlet():
    # 1 -> 2 -> 9 (outlet); 3 -> 2; 4 -> 5 drains elsewhere; 9 -> 8 lies below the outlet.
    edges = [(1, 2), (2, 9), (3, 2), (4, 5), (9, 8)]
    assert basin(edges, 9) == {1, 2, 3, 9}
