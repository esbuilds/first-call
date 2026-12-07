from __future__ import annotations
import heapq
from collections import defaultdict
from graphlib import TopologicalSorter

import pytest
from test_nhd import ASHEBORO_OUTFALL, CAPE_FEAR_BBOX, walk

from pipeline.fetch import fetch_flowlines
from pipeline.nhd import downstream_edges, load_reaches
from pipeline.segments import DAMS, merge_segments

# Intake comids of the ten notice systems, from the spike's intake_hits.json.
# Task 4 (intakes) replaces this hardcoded list with matched intakes.
INTAKES = {
    "Pilgrim's Pride": 8872136,
    "Sanford": 8844765,
    "Harnett Regional": 8846889,
    "Dunn": 8846985,
    "Fayetteville PWC": 8847195,
    "Bladen Bluffs": 8831734,
    "Brunswick County": 8834930,
    "CFPUA": 8834930,
    "Pender County": 8834930,
    "International Paper": 8834962,
}


@pytest.fixture(scope="module")
def merged():
    reaches = load_reaches(fetch_flowlines(CAPE_FEAR_BBOX))
    edges = downstream_edges(reaches)
    breakpoints = {ASHEBORO_OUTFALL, *INTAKES.values(), *DAMS.values()}
    segs, seg_edges = merge_segments(reaches, edges, breakpoints)
    return reaches, edges, segs, seg_edges


def seg_of(segs):
    return {c: sid for sid, s in segs.items() for c in s["comids"]}


def seg_walk(seg_edges, start, target):
    """Shortest-km path of segment ids from start to target; returns the path's edges."""
    nxt = defaultdict(list)
    for e in seg_edges:
        nxt[e["a"]].append(e)
    best = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    while heap:
        d, s = heapq.heappop(heap)
        if s == target:
            break
        if d > best[s]:
            continue
        for e in nxt[s]:
            nd = d + e["km"]
            if nd < best.get(e["b"], 1e18):
                best[e["b"]] = nd
                prev[e["b"]] = e
                heapq.heappush(heap, (nd, e["b"]))
    assert target in best, f"{target} not reachable from {start}"
    path = []
    while target != start:
        path.append(prev[target])
        target = prev[target]["a"]
    return path[::-1]


def test_merge_preserves_asheboro_result(merged):
    reaches, edges, segs, seg_edges = merged
    owner = seg_of(segs)
    start = owner[ASHEBORO_OUTFALL]
    # The outfall is the last reach of its segment, so the segment walk starts at the outfall's
    # downstream end: an edge a->b carries segment b's length, and the outfall reach itself is
    # not counted. Reach-walk totals include it, so add it back before comparing.
    outfall_km = reaches[ASHEBORO_OUTFALL]["length_km"]
    outfall_h = reaches[ASHEBORO_OUTFALL]["hours"] or 0

    reach_side, seg_side = [], []
    for name, comid in INTAKES.items():
        path = walk(reaches, edges, ASHEBORO_OUTFALL, comid)
        r_km = sum(reaches[c]["length_km"] for c in path)
        r_h = sum(reaches[c]["hours"] or 0 for c in path)
        pe = seg_walk(seg_edges, start, owner[comid])
        s_km = outfall_km + sum(e["km"] for e in pe)
        s_h = outfall_h + sum(e["hours"] for e in pe)
        assert s_km == pytest.approx(r_km, rel=0.01), name
        assert s_h == pytest.approx(r_h, rel=0.01), name
        reach_side.append((r_km, comid, name))
        seg_side.append((s_km, comid, name))
    # Same order of intakes along the river (intakes that share a reach tie on comid and name).
    assert [n for _, _, n in sorted(seg_side)] == [n for _, _, n in sorted(reach_side)]

    def flags(comid):
        pe = seg_walk(seg_edges, start, owner[comid])
        return any(e["tidal"] for e in pe), any(e["pool"] for e in pe)

    assert flags(INTAKES["Sanford"]) == (False, False)
    assert flags(INTAKES["Fayetteville PWC"]) == (False, False)
    assert flags(INTAKES["Bladen Bluffs"]) == (False, True)  # below Huske, above Lock and Dam 2
    assert flags(INTAKES["Brunswick County"]) == (True, True)  # tidal from km 329.7
    # Exactly the two lock and dam edges are pools on the whole Asheboro path to the mouth.
    assert sum(e["pool"] for e in seg_walk(seg_edges, start, owner[INTAKES["International Paper"]])) == 2


def test_merge_hop_count(merged):
    reaches, edges, segs, seg_edges = merged
    owner = seg_of(segs)
    nxt, prv = defaultdict(list), defaultdict(list)
    for e in seg_edges:
        nxt[e["a"]].append(e["b"])
        prv[e["b"]].append(e["a"])

    def closure(start, graph):
        seen, stack = {start}, [start]
        while stack:
            for n in graph[stack.pop()]:
                if n not in seen:
                    seen.add(n)
                    stack.append(n)
        return seen

    start = owner[ASHEBORO_OUTFALL]
    downstream = closure(start, nxt)
    longest_hops = 0
    for comid in INTAKES.values():
        target = owner[comid]
        # Every segment a path from the outfall to this intake can use. static_order raises
        # CycleError if that subgraph has a loop, which would make "longest path" unbounded.
        used = downstream & closure(target, prv)
        order = TopologicalSorter({s: [a for a in prv[s] if a in used] for s in used}).static_order()
        hops = {s: 0 for s in used}
        for s in order:
            for n in nxt[s]:
                if n in used:
                    hops[n] = max(hops[n], hops[s] + 1)
        longest_hops = max(longest_hops, hops[target])
    assert longest_hops < 200
    assert longest_hops > 10  # the merge did not collapse the river to nothing


def test_merge_covers_every_reach_once(merged):
    reaches, edges, segs, seg_edges = merged
    comids = [c for s in segs.values() for c in s["comids"]]
    assert sorted(comids) == sorted(reaches)
    assert len(seg_edges) < len(edges)
    assert all(e["a"] in segs and e["b"] in segs for e in seg_edges)
