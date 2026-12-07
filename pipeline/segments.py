"""Collapse the reach network into segments so graph paths stay short.

A segment is a chain of reaches with no divergence inside it. Confluences do not end the
main stem: where several reaches join into one, the main-stem predecessor (the one sharing
the downstream reach's gnis_name, then the longer one) merges forward into the same
segment. The other joining reaches are tributaries. They end their own segments at the
confluence, and their edge enters the main-stem segment part way along, at the joining
reach, so that edge's km, hours and velocity_missing are counted from that entry reach to
the end of the segment, not from its start.

A segment also ends at a reach when the reach is a breakpoint comid (outfall, intake,
dam), does not have exactly one downstream reach (a divergence or the network edge), has a
downstream reach whose main-stem predecessor is a different reach, or has a tidal flag that
differs from its downstream reach. A breakpoint reach is the last reach of its segment, so
water leaving a breakpoint always crosses a segment edge.

Edge a -> b carries the reaches of the segment it enters, b, from the entry reach on: km is the sum of those
reaches' length_km, hours the sum of their non-None hours, velocity_missing is true when any
of those reaches had hours None, missing_km is the summed length_km of the ones with hours None,
and tidal is b's tidal flag (uniform, since segments break where tidal flips). Summed along a path from the segment holding an outfall, that is the
reach-level cumulative of Task 2 minus the outfall reach itself. pool is true when a's
last reach is a lock and dam in DAMS, so every path past the dam carries it. entry is the
comid where the edge enters b, so a map can light only the part of b below it.

km_to_mouth is the shortest km from a segment's downstream end to a terminal segment (one
with no outgoing edge) of the loaded network, counting each segment entered along the way.
"""
from __future__ import annotations
import heapq
from collections import defaultdict
from typing import TypedDict

from pipeline.nhd import Reach

# Lock and dam pools that slow the river and that NHDPlus velocity ignores (spec section 6).
# Comids come from the spike's data/nldi_DM_ref_dams.json (USGS NLDI reference dams on the
# downstream mainstem from the Asheboro outfall): "William O. Huske Lock and Dam" and
# "Cape Fear River Lock and Dam 2". Checked against the reach-level walk from the outfall
# (comid 8869804): cumulative km at the end of each reach is 267.7 and 303.5, matching the
# 267.6 and 303.4 in the spike's RESULT.md "Travel time" section. The neighbouring
# ref_dams entry 8831798 (Green Lake Dam) is off-channel and excluded. Lock and Dam 1
# (8834930) is not a pool here: it sits at the Kings Bluff intake in the tidal reach,
# where the clock is refused instead. Buckhorn Dam is not a pool for the clock and
# NLDI does not list it.
DAMS = {
    "Huske Lock and Dam": 8831710,
    "Lock and Dam 2": 8831808,
}


class Seg(TypedDict):
    id: str
    name: str | None
    comids: list[int]  # upstream to downstream
    km_to_mouth: float | None  # None for a closed loop with no way out


class SegEdge(TypedDict):
    a: str
    b: str
    km: float
    hours: float
    tidal: bool
    pool: bool
    velocity_missing: bool
    missing_km: float  # km of the entered reaches that have no NHDPlus velocity (hours None)
    entry: int  # comid where the edge enters b (b's first comid unless entering part way)


def merge_segments(
    reaches: dict[int, Reach], edges: list[tuple[int, int]], breakpoints: set[int]
) -> tuple[dict[str, Seg], list[SegEdge]]:
    dam_comids = set(DAMS.values())
    breakpoints = breakpoints | dam_comids  # a dam always ends a segment
    down: dict[int, list[int]] = defaultdict(list)
    up: dict[int, list[int]] = defaultdict(list)
    for a, b in edges:
        down[a].append(b)
        up[b].append(a)

    # Where several reaches join into n, the main stem is the one sharing n's name, then the
    # longer one; only that reach may merge into n. The others end their own segments and
    # enter n's segment part way along.
    def main_pred(n: int) -> int:
        return max(up[n], key=lambda p: (reaches[p]["gnis_name"] == reaches[n]["gnis_name"], reaches[p]["length_km"], -p))

    def continues(c: int) -> int | None:
        """The one reach c merges into, or None when a segment ends at c."""
        if c in breakpoints or len(down[c]) != 1:
            return None
        n = down[c][0]
        return n if main_pred(n) == c and reaches[n]["tidal"] == reaches[c]["tidal"] else None

    nxt = {c: continues(c) for c in reaches}
    starts = set(reaches) - {n for n in nxt.values() if n is not None}
    segs: dict[str, Seg] = {}
    owner: dict[int, str] = {}

    def add_chain(first: int) -> None:
        chain = [first]
        while nxt[chain[-1]] is not None:
            chain.append(nxt[chain[-1]])
        length: dict[str, float] = defaultdict(float)
        for c in chain:
            if reaches[c]["gnis_name"]:
                length[reaches[c]["gnis_name"]] += reaches[c]["length_km"]
        sid = f"s{first}"
        segs[sid] = {
            "id": sid,
            "name": max(length, key=length.get) if length else None,
            "comids": chain,
            "km_to_mouth": None,
        }
        owner.update({c: sid for c in chain})

    for first in sorted(starts):
        add_chain(first)
    # Loops of reaches with no way in (a swamp or tidal braid closing on itself) have no start.
    # Cut each at its lowest comid so the loop becomes one segment with an edge back to itself.
    for first in sorted(set(reaches) - set(owner)):
        if first in owner:
            continue
        last = first
        while nxt[last] != first:
            last = nxt[last]
        nxt[last] = None
        add_chain(first)

    seg_edges: dict[tuple[str, str], SegEdge] = {}
    for a, b in edges:
        if nxt[a] == b:
            continue  # inside a segment
        sa, sb = owner[a], owner[b]
        chain = segs[sb]["comids"]
        rs = [reaches[c] for c in chain[chain.index(b):]]  # from the entry reach to the end
        e: SegEdge = {
            "a": sa,
            "b": sb,
            "km": sum(r["length_km"] for r in rs),
            "hours": sum(r["hours"] for r in rs if r["hours"] is not None),
            "tidal": rs[0]["tidal"],
            "pool": a in dam_comids,
            "velocity_missing": any(r["hours"] is None for r in rs),
            "missing_km": sum(r["length_km"] for r in rs if r["hours"] is None),
            "entry": b,
        }
        if (sa, sb) not in seg_edges or e["km"] < seg_edges[(sa, sb)]["km"]:
            seg_edges[(sa, sb)] = e
    seg_edges = list(seg_edges.values())

    # Shortest km from each segment's downstream end to a terminal segment (Dijkstra on the
    # reversed graph, seeded with every terminal at 0).
    back = defaultdict(list)
    for e in seg_edges:
        back[e["b"]].append(e)
    has_out = {e["a"] for e in seg_edges}
    best = {sid: 0.0 for sid in segs if sid not in has_out}
    heap = [(0.0, sid) for sid in best]
    while heap:
        d, sid = heapq.heappop(heap)
        if d > best[sid]:
            continue
        for e in back[sid]:
            nd = d + e["km"]
            if nd < best.get(e["a"], float("inf")):
                best[e["a"]] = nd
                heapq.heappush(heap, (nd, e["a"]))
    for sid, s in segs.items():
        s["km_to_mouth"] = best.get(sid)
    return segs, seg_edges
