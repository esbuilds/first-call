"""NHDPlus flowlines to a reach network.

Reach: {comid, gnis_name, length_km, hours, tidal, lake, geometry}.
hours is TOTMA (reach travel time in days, mean annual flow) * 24, or None when
the reach has no velocity (VA_MA missing or not positive: tidal reaches and the short
artificial paths through lakes). Those lake paths carry a TOTMA value with no velocity
behind it, so it is dropped; keeping it adds about 16 h before Sanford.

Cumulative convention (reproduces 357.4 km to Kings Bluff and tidal from 329.7 km):
walking a path of reaches, km at a reach is the sum of length_km of every reach from the
start reach through that reach, both inclusive. Tidal begins at the km accumulated
before the first tidal reach. Hours sum the same way, skipping None.
Edges: reach A flows to reach B when A's last vertex equals B's first vertex
(NHD flowlines are digitized downstream and share exact endpoint coordinates), which
is the FromNode/ToNode relation. The Esri service stores FromNode/ToNode as float32,
so ids like 250028857 come back rounded to 250028800 and collide (445 distinct values
across 35,777 reaches); they cannot be joined, so the node is recovered from geometry.
Hydroseq is not used. Divergences (one node feeding several reaches) yield several edges.
"""
from __future__ import annotations
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import TypedDict


class Reach(TypedDict):
    comid: int
    gnis_name: str | None
    length_km: float
    hours: float | None
    tidal: bool
    lake: bool
    geometry: dict
    from_node: tuple[float, float]
    to_node: tuple[float, float]


def _node(xy) -> tuple[float, float]:
    return (round(xy[0], 6), round(xy[1], 6))


def _ends(geometry: dict):
    lines = [geometry["coordinates"]] if geometry["type"] == "LineString" else geometry["coordinates"]
    return _node(lines[0][0]), _node(lines[-1][-1])


def load_reaches(path: Path) -> dict[int, Reach]:
    reaches: dict[int, Reach] = {}
    for f in json.loads(Path(path).read_text())["features"]:
        p = f["properties"]
        totma, va = p.get("TOTMA"), p.get("VA_MA")
        from_node, to_node = _ends(f["geometry"])
        reaches[p["COMID"]] = {
            "comid": p["COMID"],
            "gnis_name": p.get("GNIS_NAME"),
            "length_km": p["LENGTHKM"],
            "hours": None if totma is None or va is None or va <= 0 else totma * 24,
            "tidal": p.get("Tidal") == 1,
            "lake": p.get("FTYPE") == "Lake/Pond",
            "geometry": f["geometry"],
            "from_node": from_node,
            "to_node": to_node,
        }
    return reaches


def downstream_edges(reaches: dict[int, Reach]) -> list[tuple[int, int]]:
    by_from = defaultdict(list)
    for r in reaches.values():
        by_from[r["from_node"]].append(r["comid"])
    # A reach whose start equals its end would otherwise be its own downstream neighbor.
    return [(r["comid"], d) for r in reaches.values() for d in by_from[r["to_node"]] if d != r["comid"]]


# How far a dead-end reach's last vertex may sit from the next reach's first vertex and still be
# joined to it. The Cape Fear basin has nine such gaps, 0.8 to 1.8 m (Northeast Creek above Jordan
# Lake, Barbecue Creek above the Cape Fear and Stony Creek on the upper Haw among them). The next-nearest candidates are four
# unnamed reaches 20 to 25 m off, which are left alone.
GAP_KM = 0.005


def bridge_gaps(reaches: dict[int, Reach], edges: list[tuple[int, int]], tol_km: float = GAP_KM) -> list[tuple[int, int]]:
    """Extra edges for reaches with no downstream reach whose end is within tol_km of a reach's start.

    A few NHDPlus flowlines end a couple of metres short of the reach they flow into, so the exact
    endpoint join in downstream_edges misses them and everything above them looks cut off from the
    river. Each such dead end is joined to the nearest reach start within tol_km. Reaches that
    already flow somewhere are never touched.
    """
    has_down = {a for a, _ in edges}
    cell = 0.001  # degrees; tol_km is far smaller than a cell, so neighbouring cells are enough
    starts = defaultdict(list)
    for r in reaches.values():
        x, y = r["from_node"]
        starts[(int(x // cell), int(y // cell))].append(r["comid"])
    out = []
    for r in sorted(reaches.values(), key=lambda r: r["comid"]):
        if r["comid"] in has_down:
            continue
        x, y = r["to_node"]
        kx, ky = 111.32 * math.cos(math.radians(y)), 110.57
        best = None
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for c in starts[(int(x // cell) + i, int(y // cell) + j)]:
                    if c == r["comid"]:
                        continue
                    fx, fy = reaches[c]["from_node"]
                    d = math.hypot((fx - x) * kx, (fy - y) * ky)
                    if d <= tol_km and (best is None or (d, c) < best):
                        best = (d, c)
        if best:
            out.append((r["comid"], best[1]))
    return out


def basin(edges: list[tuple[int, int]], outlet: int) -> set[int]:
    """Every reach with a downstream path to outlet, the outlet included."""
    up = defaultdict(list)
    for a, b in edges:
        up[b].append(a)
    keep, stack = {outlet}, [outlet]
    while stack:
        for a in up[stack.pop()]:
            if a not in keep:
                keep.add(a)
                stack.append(a)
    return keep
