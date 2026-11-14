"""The hero query and its siblings: Cypher shared by the web app and the agent, plus the
small post-processing that turns the walk into a call list.

QUERIES is the contract (build_store writes it verbatim to agent/queries.json). Every query
anchors its start node on an indexed key, as Task 1 found unanchored quantified paths take
about a minute.

Why ALL SHORTEST. The Cape Fear segment graph is braided: from the Asheboro outfall there
are about 4.8 billion distinct downstream paths, so enumerating every path (and picking the
least km) never finishes. Relate has no weighted shortest path, so the walk takes every
path with the fewest segment hops to each intake segment (1 to 4 per intake from Asheboro,
about 12 ms) and keeps the one with the least km. That is within 0.3 km of the true least-km
route for the ten notice systems (docs/decisions/numbers.md). Shortest paths never repeat a
segment, so the tidal loops below Kings Bluff cannot blow up the walk or repeat a row.

Starts. A start is an outfall id string, or a pin {seg, comid}: the reach a dropped pin
snapped to and its segment (Ruling AN). Pins land part way along a segment, so a pin runs
call_list_river_seg with {seg_id, km, hours, velocity_missing, missing_km}: the offset from the snapped
reach through the segment's last reach (pin_offset over rivers.geojson's per-reach km and
hours arrays), bound in the query as d so _RIVER_FIELDS reads it exactly as it reads an
outfall's DISCHARGES_TO edge. The start id in each path is the outfall id, or "pin:<comid>".

call_list post-processing, step by step (port this 1:1 to JS):

1. Run call_list_river with {start_id} (call_list_river_seg for a pin). Each result row is
   one shortest path to one intake. Sort the rows by (river_km, pwsid, intake, segs) with
   segs compared element-wise as strings, and keep the first row per pwsid. That row becomes an "intake" Row:
   sales_deep 0, via None, people = population (None when SDWIS reports none), path =
   [start_id, *segs, intake, pwsid]. river_km and hours are the sums the query returns
   (the outfall's own reach plus every FLOWS_TO edge; hours skip reaches with no velocity).
   Clock: tidal -> "refused", hours None, reason
   "tidal reach from km {tidal_from_km:.1f}: NHDPlus has no travel time there" (the tide wins
   over everything below). Else "warning" when pool is true or missing_km (the km of the path
   with no NHDPlus velocity) is more than MISSING_KM_WARN, with reason
   "at least {hours:.0f} hours at mean annual flow; " and then, joined by ", and ", each that
   applies: "lock pools slow the river and NHDPlus velocity ignores them" (pool) and
   "{missing_km:.1f} km of lake or reservoir have no NHDPlus velocity". Else "ok", reason None. Every utility
   that operates a reached intake is a row, active or not (Ruling AD). Hours are always at
   mean annual flow; the UI labels the hours column that way (spec section 6).
2. If there are river rows, run call_list_buyers with {sellers: [river pwsids], include_emergency}.
   It returns every BUYS_FROM edge within 3 sales of a river system (availability 'P' only
   unless include_emergency, buyer active), as (seller, pwsid, name, people, sellers), where
   sellers lists every seller of that buyer over the same links. Breadth first with a visited
   set seeded with the river pwsids: for depth 1, 2, 3, walk the rows of depth - 1 in list
   order; for each, its buyers in pwsid order; a buyer not yet visited becomes a "buyer" Row
   under that seller: via = seller pwsid, sales_deep = depth, path = seller's path + [pwsid],
   and river_km, hours, clock, reason copied from the seller. So each utility appears once,
   under its nearest (first-reached) seller, and sales cycles (Dunn and Harnett) stop.
3. Totals: systems = len(rows), people = sum of people (None counts 0). The conservative
   variant counts the river rows plus every buyer whose sellers (over the links followed) are
   all river rows of this walk: systems_conservative and people_conservative. With permanent
   links that is "direct buyers whose only permanent sellers are river systems", which gives
   the spike's 47 systems and 1,069,372 people for Asheboro (10 river + 37 buyers).
4. empty_message is EMPTY_MESSAGE when rows is empty, else None.

Two fields go beyond the brief's shapes: Row.name (the SDWIS system name, for display) and
CallList.systems_conservative (the row count behind people_conservative).
"""
import json
from functools import cache
from pathlib import Path
from typing import TypedDict

EMPTY_MESSAGE = "No drinking-water intakes downstream of this point"
# Spec section 6: hours skip reaches with no NHDPlus velocity, and calls Asheboro's 4.9 km of such
# lake reaches a "slight" underestimate. A path with more than this many km without velocity (a
# reservoir such as Jordan Lake) gets an "at least" warning instead of a plain clock.
MISSING_KM_WARN = 5.0
MILES = 1609.344
RIVERS = Path(__file__).resolve().parent.parent / "web" / "data" / "rivers.geojson"

# The river fields every walk returns; d is the DISCHARGES_TO edge (the outfall's own reach).
_RIVER_FIELDS = """u.pwsid AS pwsid, u.name AS name, u.population AS people, i.id AS intake,
       [n IN nodes(p) | n.id] AS segs,
       d.km + reduce(k = 0.0, f IN relationships(p) | k + f.km) AS river_km,
       d.hours + reduce(h = 0.0, f IN relationships(p) | h + f.hours) AS hours,
       d.missing_km + reduce(m = 0.0, f IN relationships(p) | m + f.missing_km) AS missing_km,
       d.tidal OR any(f IN relationships(p) WHERE f.tidal) AS tidal,
       any(f IN relationships(p) WHERE f.pool) AS pool,
       reduce(t = CASE WHEN d.tidal THEN {km: 0.0, done: true} ELSE {km: d.km, done: false} END,
              f IN relationships(p) |
              CASE WHEN t.done OR f.tidal THEN {km: t.km, done: true}
                   ELSE {km: t.km + f.km, done: false} END).km AS tidal_from_km"""

QUERIES: dict[str, str] = {
    # One row per shortest path from the start outfall to each intake downstream of it.
    "call_list_river": """MATCH (o:Outfall {id: $start_id})-[d:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN """ + _RIVER_FIELDS + """
ORDER BY river_km, pwsid, intake""",
    # The same walk from a dropped pin: start segment $seg_id, and d is the offset of the reaches
    # from the snapped one through the segment end (tidal is uniform within a segment).
    "call_list_river_seg": """MATCH (s0:Seg {id: $seg_id})
WITH s0, {km: $km, hours: $hours, tidal: s0.tidal, velocity_missing: $velocity_missing,
          missing_km: $missing_km} AS d
MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN """ + _RIVER_FIELDS + """
ORDER BY river_km, pwsid, intake""",
    # Where a utility draws from the river: its snapped intakes, most upstream first, each with the
    # offset to the end of its segment (the DRAWS_FROM edge). Pass seg_id, km, hours,
    # velocity_missing and missing_km to call_list_river_seg to list what is downstream of the intake.
    "intake_start": """MATCH (u:Utility {pwsid: $pwsid})-[:OPERATES]->(i:Intake)-[d:DRAWS_FROM]->(s:Seg)
RETURN i.id AS intake, i.name AS source, s.id AS seg_id, d.km AS km, d.hours AS hours,
       d.velocity_missing AS velocity_missing, d.missing_km AS missing_km
ORDER BY s.river_km_to_mouth DESC, intake""",
    # Every sale within 3 hops of the river systems, with each buyer's sellers.
    "call_list_buyers": """MATCH chain = (root:Utility)<-[:BUYS_FROM]-{1,3}(:Utility)
WHERE root.pwsid IN $sellers
  AND all(r IN relationships(chain) WHERE r.availability = 'P' OR $include_emergency)
UNWIND relationships(chain) AS r
WITH DISTINCT startNode(r) AS buyer, endNode(r) AS seller
WHERE buyer.active
RETURN seller.pwsid AS seller, buyer.pwsid AS pwsid, buyer.name AS name, buyer.population AS people,
       [(buyer)-[s:BUYS_FROM]->(x:Utility) WHERE s.availability = 'P' OR $include_emergency | x.pwsid] AS sellers
ORDER BY seller, pwsid""",
    # Intakes within $radius_m metres of the start outfall, as the crow flies.
    "radius_contrast": """MATCH (o:Outfall {id: $start_id})
MATCH (i:Intake)
WITH i, point.distance(point({latitude: o.lat, longitude: o.lon}),
                       point({latitude: i.lat, longitude: i.lon})) AS m
WHERE m <= $radius_m
RETURN i.id AS intake, i.pwsid AS pwsid, m / 1609.344 AS miles
ORDER BY miles, intake""",
    # "Will it reach X?": the connection from the start outfall to utility $pwsid by river and
    # up to 3 sales (sales lists the river utility first, $pwsid last), fewest sales first,
    # then least river km. No rows means no path.
    "reach_check": """MATCH (o:Outfall {id: $start_id})-[d:DISCHARGES_TO]->(s0:Seg)
MATCH chain = (:Utility {pwsid: $pwsid})-[:BUYS_FROM]->{0,3}(u:Utility)
WHERE all(r IN relationships(chain) WHERE r.availability = 'P' OR $include_emergency)
MATCH (u)-[:OPERATES]->(i:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN [n IN reverse(nodes(chain)) | n.pwsid] AS sales, """ + _RIVER_FIELDS + """
ORDER BY size(sales), river_km, intake
LIMIT 1""",
    # A utility's name and population by PWSID (reach_check names the buyer at the end of a chain).
    "utility_by_pwsid": """MATCH (u:Utility {pwsid: $pwsid})
RETURN u.name AS name, u.population AS people""",
    # The page's outfall picker: every outfall that is not stormwater-only, by name.
    "outfall_picker": """MATCH (o:Outfall) WHERE NOT o.stormwater
RETURN o.id AS id, o.name AS name, o.npdes_id AS npdes_id, o.comid AS comid, o.lat AS lat, o.lon AS lon
ORDER BY name, id""",
    # Stream names for a breadcrumb: the segment ids in a path's segs, with their names.
    "seg_names": """MATCH (s:Seg) WHERE s.id IN $ids
RETURN s.id AS id, s.name AS name""",
    # Candidate starts for free text: full-text over outfall, facility and utility names, plus an
    # exact outfall id or permit id. A facility row is resolved to its outfalls, so every row with
    # kind 'outfall' is a valid $start_id; kind 'utility' is a valid $pwsid for reach_check.
    # Rows arrive unsorted across the branches: take the highest score first.
    "find_start": """CALL db.index.fulltext.queryNodes('outfall_name_ft', $text) YIELD node, score
RETURN node.id AS id, 'outfall' AS kind, node.name AS name, score, node.major AS major, node.stormwater AS stormwater
UNION ALL
CALL db.index.fulltext.queryNodes('facility_name_ft', $text) YIELD node, score
MATCH (node)-[:HOLDS]->(:Permit)-[:HAS_OUTFALL]->(o:Outfall)
RETURN o.id AS id, 'outfall' AS kind, o.name AS name, score, o.major AS major, o.stormwater AS stormwater
UNION ALL
CALL db.index.fulltext.queryNodes('utility_name_ft', $text) YIELD node, score
RETURN node.pwsid AS id, 'utility' AS kind, node.name AS name, score, null AS major, null AS stormwater
UNION ALL
MATCH (o:Outfall) WHERE o.id = $text
RETURN o.id AS id, 'outfall' AS kind, o.name AS name, 100.0 AS score, o.major AS major, o.stormwater AS stormwater
UNION ALL
MATCH (:Permit {npdes_id: $text})-[:HAS_OUTFALL]->(o:Outfall)
RETURN o.id AS id, 'outfall' AS kind, o.name AS name, 100.0 AS score, o.major AS major, o.stormwater AS stormwater""",
}


class Row(TypedDict):
    pwsid: str
    name: str
    kind: str  # "intake" | "buyer"
    via: str | None  # seller pwsid for a buyer
    sales_deep: int
    river_km: float
    hours: float | None
    clock: str  # "ok" | "warning" | "refused"
    reason: str | None
    people: int | None
    path: list[str]  # [start_id, seg ids..., intake id, river pwsid, buyer pwsids...]


class CallList(TypedDict):
    rows: list[Row]
    systems: int
    people: int
    systems_conservative: int
    people_conservative: int
    empty_message: str | None


def _clock(r: dict) -> tuple[str, float | None, str | None]:
    if r["tidal"]:
        return "refused", None, f"tidal reach from km {r['tidal_from_km']:.1f}: NHDPlus has no travel time there"
    lake = r["missing_km"] > MISSING_KM_WARN
    if not (r["pool"] or lake):
        return "ok", r["hours"], None
    why = []
    if r["pool"]:
        why.append("lock pools slow the river and NHDPlus velocity ignores them")
    if lake:
        why.append(f"{r['missing_km']:.1f} km of lake or reservoir have no NHDPlus velocity")
    return "warning", r["hours"], f"at least {r['hours']:.0f} hours at mean annual flow; " + ", and ".join(why)


def _river_row(r: dict, start_id: str) -> Row:
    clock, hours, reason = _clock(r)
    return {"pwsid": r["pwsid"], "name": r["name"], "kind": "intake", "via": None, "sales_deep": 0,
            "river_km": r["river_km"], "hours": hours, "clock": clock, "reason": reason, "people": r["people"],
            "path": [start_id, *r["segs"], r["intake"], r["pwsid"]]}


def _fetch(con, name: str, params: dict) -> list[dict]:
    return [dict(r) for r in con.execute(QUERIES[name], params).fetchall()]


@cache
def river_segments() -> dict[str, dict]:
    """rivers.geojson feature properties by segment id: {id, name, comids, km, hours}."""
    return {f["properties"]["id"]: f["properties"] for f in json.loads(RIVERS.read_text())["features"]}


def pin_offset(seg: dict, comid: int) -> dict:
    """km and hours from reach comid through the end of seg (hours skip reaches with none, whose km
    sum to missing_km)."""
    if comid not in seg["comids"]:
        raise ValueError(f"comid {comid} is not in segment {seg['id']}")
    i = seg["comids"].index(comid)
    return {"km": sum(seg["km"][i:]), "hours": sum(h for h in seg["hours"][i:] if h is not None),
            "velocity_missing": any(h is None for h in seg["hours"][i:]),
            "missing_km": sum(k for k, h in zip(seg["km"][i:], seg["hours"][i:]) if h is None)}


def _river_paths(con, start) -> tuple[str, list[dict]]:
    """(start id for paths, call_list_river rows) for an outfall id or a pin {seg, comid}."""
    if isinstance(start, str):
        return start, _fetch(con, "call_list_river", {"start_id": start})
    off = pin_offset(river_segments()[start["seg"]], start["comid"])
    return f"pin:{start['comid']}", _fetch(con, "call_list_river_seg", {"seg_id": start["seg"], **off})


def call_list(con, start: "str | dict", include_emergency: bool = False) -> CallList:
    """The call sheet for an outfall id or a pin {seg, comid}: river rows, then buyers; see the module docstring."""
    start_id, paths = _river_paths(con, start)
    paths.sort(key=lambda r: (r["river_km"], r["pwsid"], r["intake"], r["segs"]))
    rows: list[Row] = []
    river: set[str] = set()
    for r in paths:
        if r["pwsid"] not in river:
            river.add(r["pwsid"])
            rows.append(_river_row(r, start_id))

    sellers_of: dict[str, list[str]] = {}
    if rows:
        sales = _fetch(con, "call_list_buyers", {"sellers": sorted(river), "include_emergency": include_emergency})
        buyers: dict[str, list[dict]] = {}
        for s in sales:
            buyers.setdefault(s["seller"], []).append(s)
            sellers_of[s["pwsid"]] = s["sellers"]
        seen = set(river)
        for depth in (1, 2, 3):
            for parent in [r for r in rows if r["sales_deep"] == depth - 1]:
                for b in sorted(buyers.get(parent["pwsid"], []), key=lambda b: b["pwsid"]):
                    if b["pwsid"] in seen:
                        continue
                    seen.add(b["pwsid"])
                    rows.append({**parent, "pwsid": b["pwsid"], "name": b["name"], "kind": "buyer",
                                 "via": parent["pwsid"], "sales_deep": depth, "people": b["people"],
                                 "path": [*parent["path"], b["pwsid"]]})

    conservative = [r for r in rows if r["kind"] == "intake" or set(sellers_of[r["pwsid"]]) <= river]
    return {
        "rows": rows,
        "systems": len(rows),
        "people": sum(r["people"] or 0 for r in rows),
        "systems_conservative": len(conservative),
        "people_conservative": sum(r["people"] or 0 for r in conservative),
        "empty_message": None if rows else EMPTY_MESSAGE,
    }


def reach_check(con, start_id: str, pwsid: str, include_emergency: bool = False) -> Row | None:
    """Will water from start_id reach utility pwsid? Its Row (path included), or None for no path."""
    found = _fetch(con, "reach_check", {"start_id": start_id, "pwsid": pwsid, "include_emergency": include_emergency})
    if not found:
        return None
    r = found[0]
    row = _river_row(r, start_id)
    sales = r["sales"]  # river utility first, then each buyer down to pwsid
    row.update({"pwsid": sales[-1], "kind": "intake" if len(sales) == 1 else "buyer",
                "via": sales[-2] if len(sales) > 1 else None, "sales_deep": len(sales) - 1,
                "path": row["path"] + sales[1:]})
    if len(sales) > 1:
        (u,) = _fetch(con, "utility_by_pwsid", {"pwsid": pwsid})
        row.update({"name": u["name"], "people": u["people"]})
    return row


def radius_contrast(con, start_id: str, miles: float = 50) -> dict:
    """Spec section 6 opening contrast: what a radius search finds versus the river walk.

    intakes_in_radius: NC surface intakes within `miles` of the outfall; downstream_in_radius:
    those the river walk reaches; river_systems: utilities the river walk reaches;
    river_systems_in_radius: those with a reached intake inside the circle.
    """
    inside = {r["intake"] for r in _fetch(con, "radius_contrast", {"start_id": start_id, "radius_m": miles * MILES})}
    reached = _fetch(con, "call_list_river", {"start_id": start_id})
    return {
        "radius_miles": miles,
        "intakes_in_radius": len(inside),
        "downstream_in_radius": len({r["intake"] for r in reached} & inside),
        "river_systems": len({r["pwsid"] for r in reached}),
        "river_systems_in_radius": len({r["pwsid"] for r in reached if r["intake"] in inside}),
    }

