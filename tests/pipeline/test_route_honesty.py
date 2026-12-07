"""The two route caveats the README states, checked from web/data/graph.json with no engine.

1. The hop cap drops nothing. The statements walk FLOWS_TO{0,200}; the longest fewest-hop route
   from any segment (so any outfall or pin) to any intake segment is far below that.
2. The route is the fewest-hop route, not quite the least-km route. ALL SHORTEST picks fewest hops
   and the statement keeps the least km among those. Against a true least-km walk (Dijkstra), the
   gap is 1.345 km at worst over every outfall in the store, and 0.25 to 0.26 km on Asheboro's ten
   river rows (README, "Reading the numbers honestly").
"""
from __future__ import annotations
import heapq
import json
from collections import defaultdict, deque
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ASHEBORO = "NC0026123001"


@pytest.fixture(scope="module")
def river():
    g = json.loads((ROOT / "web/data/graph.json").read_text())
    down, up = defaultdict(list), defaultdict(list)
    for r in g["rels"]["FLOWS_TO"]:
        down[r["a"]].append((r["b"], r["p"]["km"]))
        up[r["b"]].append(r["a"])
    operator = {r["b"]: r["a"] for r in g["rels"]["OPERATES"]}
    intake_segs = defaultdict(set)  # utility -> segments its intakes draw from
    for r in g["rels"]["DRAWS_FROM"]:
        intake_segs[operator[r["a"]]].add(r["b"])
    start = {r["a"]: r["b"] for r in g["rels"]["DISCHARGES_TO"]}
    return down, up, intake_segs, start


def routes(down, s0):
    """Least km over all routes, and least km among the fewest-hop routes, from s0 to every segment."""
    best, heap = {s0: 0.0}, [(0.0, s0)]
    while heap:
        d, x = heapq.heappop(heap)
        if d > best[x]:
            continue
        for t, km in down[x]:
            if d + km < best.get(t, float("inf")):
                best[t] = d + km
                heapq.heappush(heap, (d + km, t))
    hops, hop_km, layer = {s0: 0}, {s0: 0.0}, [s0]
    while layer:
        nxt = {}
        for x in layer:
            for t, km in down[x]:
                if t not in hops or hops[t] == hops[x] + 1:
                    hops[t] = hops[x] + 1
                    nxt[t] = min(nxt.get(t, float("inf")), hop_km[x] + km)
        hop_km.update(nxt)
        layer = list(nxt)
    return best, hop_km


def test_no_intake_is_beyond_the_200_hop_cap(river):
    down, up, intake_segs, _ = river
    longest = 0
    for seg in set().union(*intake_segs.values()):  # walk up from each intake: hops from anywhere to it
        seen, queue = {seg: 0}, deque([seg])
        while queue:
            x = queue.popleft()
            for s in up[x]:
                if s not in seen:
                    seen[s] = seen[x] + 1
                    queue.append(s)
        longest = max(longest, max(seen.values()))
    assert longest == 75 and longest < 200


def test_fewest_hop_route_is_at_most_1_345_km_longer(river):
    down, _, intake_segs, start = river
    segs = set().union(*intake_segs.values())
    worst = 0.0
    for s0 in set(start.values()):
        best, hop_km = routes(down, s0)
        worst = max([worst] + [hop_km[t] - best[t] for t in segs if t in best])
    assert round(worst, 3) == 1.345


def test_asheboro_rows_are_a_quarter_km_over(river):
    down, _, intake_segs, start = river
    best, hop_km = routes(down, start[ASHEBORO])
    gaps = {}
    for u, segs in intake_segs.items():
        reached = [t for t in segs if t in best]
        if reached:
            gaps[u] = min(hop_km[t] for t in reached) - min(best[t] for t in reached)
    assert len(gaps) == 10
    assert all(0.25 <= round(g, 2) <= 0.26 for g in gaps.values()), gaps


def test_more_than_two_billion_paths_from_asheboro(river):
    """docs/numbers.md: "more than two billion distinct downstream paths". Counted, not enumerated:
    the river graph has no cycles, so the paths from a segment are 1 (stop here) plus the paths from
    each segment it flows to."""
    down, _, _, start = river
    paths = {}
    def n(x):
        if x not in paths:
            paths[x] = 1 + sum(n(t) for t, _ in down[x])
        return paths[x]
    import sys
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    assert n(start[ASHEBORO]) == 2_300_735_603
