"""The hero query and its siblings: Cypher shared by the web app and the agent, plus the
small post-processing that turns the walk into a call list.

QUERIES is the contract (build_store writes it verbatim to agent/queries.json). Every query
anchors its start node on an indexed key, as Task 1 found unanchored quantified paths take
about a minute.

Why ALL SHORTEST. The Cape Fear segment graph is braided: from the Asheboro outfall there
are more than two billion distinct downstream paths, so enumerating every path (and picking the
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
from __future__ import annotations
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

# The page's "Relate ran this" line: each call-list statement's first line is a comment naming its graph
# pattern with the store's own labels and types (tests/pipeline/test_pattern.py checks them against the
# schema and that the comment changes no row). The page reads it; web/app.js holds no Cypher.
_PATTERN_OUTFALL = "// pattern: (:Outfall)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{0,200}(:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(:Utility)<-[:BUYS_FROM]-{0,3}(:Utility)\n"
_PATTERN_SEG = "// pattern: (:Seg)-[:FLOWS_TO]->{0,200}(:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(:Utility)<-[:BUYS_FROM]-{0,3}(:Utility)\n"

# The one-statement call list (call_list_one) and its pin variant (call_list_one_seg). They differ only in
# the first two lines, where the start comes from; _ONE_REST is shared so the two cannot drift apart.
# $max_sales (0 to 3) caps the sales hops followed: 3 is the full list, 0 the river systems only (the page's
# "River only"). The bound stays {0,3} because Relate rejects {0,0}; the cap filters the chains it finds.
_ONE_OUTFALL = """MATCH (o:Outfall {id: $start_id})-[d:DISCHARGES_TO]->(s0:Seg)"""
_ONE_SEG = """MATCH (s0:Seg {id: $seg_id})
WITH s0, {km: $km, hours: $hours, tidal: s0.tidal, velocity_missing: $velocity_missing,
          missing_km: $missing_km} AS d"""
_ONE_REST = """
MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH u, i.id AS intake, [n IN nodes(p) | n.id] AS segs,
     d.km + reduce(k = 0.0, f IN relationships(p) | k + f.km) AS river_km,
     d.hours + reduce(h = 0.0, f IN relationships(p) | h + f.hours) AS hours,
     d.missing_km + reduce(m = 0.0, f IN relationships(p) | m + f.missing_km) AS missing_km,
     d.tidal OR any(f IN relationships(p) WHERE f.tidal) AS tidal,
     any(f IN relationships(p) WHERE f.pool) AS pool,
     reduce(t = CASE WHEN d.tidal THEN {km: 0.0, done: true} ELSE {km: d.km, done: false} END,
            f IN relationships(p) |
            CASE WHEN t.done OR f.tidal THEN {km: t.km, done: true}
                 ELSE {km: t.km + f.km, done: false} END).km AS tidal_from_km
ORDER BY river_km, intake, segs
WITH u, collect({intake: intake, segs: segs, river_km: river_km, hours: hours, missing_km: missing_km,
                 tidal: tidal, pool: pool, tidal_from_km: tidal_from_km})[0] AS r
WITH collect({u: u, r: r}) AS roots
WITH roots, [x IN roots | x.u.pwsid] AS river
UNWIND roots AS root
WITH river, root.u AS u, root.r AS r
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P' OR $include_emergency)
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
  AND size(relationships(chain)) <= $max_sales
WITH river, b, u, r, size(relationships(chain)) AS depth, [n IN nodes(chain) | n.pwsid] AS sales
ORDER BY depth, r.river_km, sales
WITH river, b, collect({u: u, r: r, depth: depth, sales: sales})[0] AS best
WITH river, b, best.u AS u, best.r AS r, best.depth AS depth, best.sales AS sales
RETURN b.pwsid AS pwsid, b.name AS name, b.population AS people,
       CASE WHEN depth = 0 THEN 'intake' ELSE 'buyer' END AS kind,
       CASE WHEN depth = 0 THEN null ELSE sales[depth - 1] END AS via,
       depth AS sales_deep, r.river_km AS river_km, r.hours AS hours, r.missing_km AS missing_km,
       r.tidal AS tidal, r.pool AS pool, r.tidal_from_km AS tidal_from_km,
       [$start_id] + r.segs + [r.intake] + sales AS path,
       depth = 0 OR all(y IN [(b)-[l:BUYS_FROM]->(x:Utility) WHERE l.availability = 'P' OR $include_emergency | x.pwsid]
                        WHERE y IN river) AS conservative
ORDER BY sales_deep, river_km, sales"""


# call_list_cut(_seg): _ONE_REST with one more predicate, so no chain uses a sale in $cut ("buyer>seller",
# by pwsid). Nothing is written: the sale stays in the store, the statement just does not walk it.
# With $cut [] the rows are call_list_one's. Built by replace so the two cannot drift.
_SALES_WHERE = "WHERE all(l IN relationships(chain) WHERE l.availability = 'P' OR $include_emergency)"
_CUT_REST = _ONE_REST.replace(_SALES_WHERE, """WHERE all(l IN relationships(chain) WHERE (l.availability = 'P' OR $include_emergency)
                                     AND NOT (startNode(l).pwsid + '>' + endNode(l).pwsid) IN $cut)""", 1)
assert _CUT_REST.count("$cut") == 1

# call_list_one(_seg) since 2026-12-08: _ONE_REST with the two changes the engine pointed at, the same rows in the same order.
# PROFILE on _ONE_REST flags an Estimation miss on the intake match (estimated 700 rows, got 31, from a start at the
# Seg end); Relate's remedy text for it lists "reorder the join", so the match starts from the 185 intakes. The sale
# filter moves into the pattern as an inline relationship predicate (#1253, fixed in relate-wasm 1.6.0), so it is
# checked during the walk: on Asheboro, 1,360 db hits down to 601 on 1.6.0. _ONE_REST stays as call_list_one_before,
# the "before" the page's plan remedy profiles, and as the base of the cut and storm statements.
_INTAKE_MATCH = "MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)\n"
_INTAKE_FIRST = "MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)\nMATCH (u:Utility)-[:OPERATES]->(i)\n"
_SALES_MATCH = "MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)\n" + _SALES_WHERE + "\n  AND "
_SALES_INLINE = "MATCH chain = (u)<-[l:BUYS_FROM WHERE l.availability = 'P' OR $include_emergency]-{0,3}(b:Utility)\nWHERE "
assert _ONE_REST.count(_INTAKE_MATCH) == 1 and _ONE_REST.count(_SALES_MATCH) == 1
# own_source (added 2026-12-08, last column): the row's system has an active, permanent source of its own in SDWIS
# (pipeline/sdwa.py source_tags); a buyer without one buys all its water. Null for the few systems outside the SDWA files.
_LAST_COLUMN = "WHERE y IN river) AS conservative\nORDER BY sales_deep, river_km, sales"
_OWN_COLUMN = "WHERE y IN river) AS conservative,\n       b.own_source AS own_source\nORDER BY sales_deep, river_km, sales"
assert _ONE_REST.count(_LAST_COLUMN) == 1
_ONE_FAST = (_ONE_REST.replace(_INTAKE_MATCH, _INTAKE_FIRST).replace(_SALES_MATCH, _SALES_INLINE)
             .replace(_LAST_COLUMN, _OWN_COLUMN))
# call_list_sources: call_list_one's buyers counted by own_source, from the same chains (built from _ONE_FAST, so the
# two cannot drift). buys_all + own_source + unknown = buyers.
_SOURCES_RETURN = """WHERE depth > 0
RETURN count(b) AS buyers, count(CASE WHEN b.own_source = false THEN 1 END) AS buys_all,
       count(CASE WHEN b.own_source THEN 1 END) AS own_source, count(CASE WHEN b.own_source IS NULL THEN 1 END) AS unknown"""


def shipped_before(q: str) -> str:
    """A statement as it shipped until 2026-12-08: q with the two _ONE_FAST edits undone (other statements unchanged).
    The contract tests that freeze statement text compare through this, so they still pin every other byte."""
    q = q.replace(_OWN_COLUMN, _LAST_COLUMN, 1)  # own_source, also on call_list_cut(_seg) and call_list_many
    if _SALES_INLINE not in q:
        return q
    return q.replace(_INTAKE_FIRST, _INTAKE_MATCH, 1).replace(_SALES_INLINE, _SALES_MATCH, 1)


_PATTERN_TRACE = "// pattern: (:Outfall)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{0,200}(:Seg)\n"
# One filter for trace_candidates and trace_next, so the reaches they weigh can't drift apart.
_REACHES = "EXISTS { MATCH (t:Seg {id: x}) MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(t) }"
_TRACE_FILTER = f"""MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
WITH s0, collect(o.id) AS outfalls
WHERE any(x IN $within WHERE {_REACHES})
  AND all(x IN $found WHERE {_REACHES})
  AND none(x IN $clear WHERE {_REACHES})
"""


def _many_from_one(rest: str) -> str:
    """call_list_many: _ONE_REST with every outfall in $ids as a start. Each utility keeps its least-km
    path from any of them (ties: source id, then intake and segs, as call_list_one) and the count of
    sources that reach it; a buyer arrives with the source of its river system. Built from _ONE_REST
    so the two cannot drift: with one id it returns call_list_one's rows, plus source and sources.
    The intake comes first in the MATCH (from the 185 intakes, not a scan of all segments once per outfall):
    the same rows, 183 to 79 ms for 20 outfalls in the engine notes."""
    for old, new in [
        ("MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)\n",
         "MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)\nMATCH (u:Utility)-[:OPERATES]->(i)\n"),
        ("WITH u, i.id AS intake,", "WITH u, o.id AS source, i.id AS intake,"),
        ("ORDER BY river_km, intake, segs\nWITH u, collect({intake: intake,",
         "ORDER BY river_km, source, intake, segs\nWITH u, count(DISTINCT source) AS sources, collect({source: source, intake: intake,"),
        ("WITH collect({u: u, r: r}) AS roots", "WITH collect({u: u, r: r, n: sources}) AS roots"),
        ("WITH river, root.u AS u, root.r AS r\n", "WITH river, root.u AS u, root.r AS r, root.n AS sources\n"),
        ("WITH river, b, u, r, size(relationships(chain)) AS depth,", "WITH river, b, u, r, sources, size(relationships(chain)) AS depth,"),
        ("collect({u: u, r: r, depth: depth, sales: sales})[0] AS best", "collect({u: u, r: r, n: sources, depth: depth, sales: sales})[0] AS best"),
        ("best.u AS u, best.r AS r, best.depth AS depth,", "best.u AS u, best.r AS r, best.n AS sources, best.depth AS depth,"),
        ("RETURN b.pwsid AS pwsid,", "RETURN b.pwsid AS pwsid, r.source AS source, sources,"),
        ("[$start_id] + r.segs", "[r.source] + r.segs"),
    ]:
        assert rest.count(old) == 1, old
        rest = rest.replace(old, new)
    return """MATCH (o:Outfall)-[d:DISCHARGES_TO]->(s0:Seg)
WHERE o.id IN $ids""" + rest


# Flow clock (pipeline/flow.py). F is one list per gauge, in Gauge.ix order, of that gauge's daily travel-time
# factors from $date on; a path's clock steps through it: each FLOWS_TO edge's mean-flow hours times the factor
# of its segment's gauge on the day the water reaches it (hours since 00:00 on $date, over 24). Past the last
# reading the last factor holds, so $date = the newest reading means "if flows stay at that day's level".
# Zero-hour edges (tidal, lake paths) add nothing and need no gauge; a timed edge with no gauge makes the row
# null, which the page shows as no flow estimate. Path choice per utility is call_list_one's (least km).
_CLOCK_F = """MATCH (g:Gauge) WITH g ORDER BY g.ix
CALL { WITH g MATCH (g)-[:READ]->(r:Reading) WHERE r.date >= $date WITH r ORDER BY r.date RETURN collect(r.factor) AS fs }
WITH collect(fs) AS F, collect(g.name) AS gauge_names
"""
_STEP = "F[{g}][CASE WHEN toInteger(t / 24) < size(F[{g}]) THEN toInteger(t / 24) ELSE size(F[{g}]) - 1 END]"
_CLOCK_REST = """MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH F, gauge_names, u, i.id AS intake, [n IN nodes(p) | n.id] AS segs,
     d.km + reduce(k = 0.0, f IN relationships(p) | k + f.km) AS river_km,
     d.hours + reduce(h = 0.0, f IN relationships(p) | h + f.hours) AS hours,
     reduce(t = CASE WHEN d.hours = 0 THEN 0.0 ELSE d.hours * F[s0.gix][0] END, f IN relationships(p) |
            CASE WHEN f.hours = 0 THEN t ELSE t + f.hours * """ + _STEP.format(g="endNode(f).gix") + """ END) AS hours_at,
     reduce(a = [], x IN [n IN nodes(p) WHERE n.gix IS NOT NULL | n.gix] | CASE WHEN x IN a THEN a ELSE a + x END) AS gix
ORDER BY river_km, intake, segs
WITH u, collect({intake: intake, river_km: river_km, hours: hours, hours_at: hours_at,
                 gauges: [x IN gix | gauge_names[x]]})[0] AS r
RETURN u.pwsid AS pwsid, r.intake AS intake, r.river_km AS river_km, r.hours AS hours, r.hours_at AS hours_at,
       r.gauges AS gauges
ORDER BY river_km, pwsid"""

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
    # The whole call list for an outfall in one statement; call_list above is its tested reference.
    # Each intake utility keeps its least-km path (ties by intake, then segs), as call_list_river does.
    # A buyer is a row at its shallowest chain from a river system, and among those the chain with
    # the least river km, then the chain's pwsids in order: the same rows as the walk's breadth-first
    # order. Every intermediate seller on a chain must be active, because the walk only expands rows.
    # Rows come back in arrival order; conservative is the rule in call_list (river systems, and buyers
    # whose permanent sellers are all river systems).
    # The intake match starts from Intake and the sale filter is inline (_ONE_FAST, above).
    "call_list_one": _PATTERN_OUTFALL + _ONE_OUTFALL + _ONE_FAST,
    # Asheboro's split, and any outfall's: of call_list_one's buyers, how many buy all their water.
    "call_list_sources": _PATTERN_OUTFALL + _ONE_OUTFALL + _ONE_FAST.split("RETURN b.pwsid AS pwsid")[0] + _SOURCES_RETURN,
    # call_list_one as it shipped until 2026-12-08 (_ONE_REST): the same rows, and the Estimation miss the plan's
    # remedy shows (web/remedy.js rebuilds it from call_list_one; tests/web/remedy.test.mjs holds the two equal).
    "call_list_one_before": _PATTERN_OUTFALL + _ONE_OUTFALL + _ONE_REST,
    # The same statement from a dropped pin: start segment $seg_id, d the offset from the snapped reach
    # (as call_list_river_seg). $start_id is the path's first id, "pin:<comid>".
    "call_list_one_seg": _PATTERN_SEG + _ONE_SEG + _ONE_FAST,
    # Storm mode: the call list from many outfalls at once ($ids, the page caps how many). Columns are
    # call_list_one's plus source (the outfall the nearest path starts at) and sources (how many reach
    # that system's river intake; a buyer carries its river system's count). See _many_from_one.
    "call_list_many": _PATTERN_OUTFALL + _many_from_one(_ONE_REST).replace(_LAST_COLUMN, _OWN_COLUMN),
    # What each buyer row rests on: every sales chain that puts it on the list (call_list_one's rules:
    # up to 3 sales from a river system in $river, sellers between active, buyer active), and the sale
    # records present in all of them. Taking away one of those sales takes the row off the list; a row
    # with none is reached by chains that share no sale. A sale is "buyer>seller", by pwsid. $river is the
    # list's river systems, so one statement serves an outfall, a pin and storm mode. sellers and intakes
    # are the buyer's own, so the page can say what else it has outside this list.
    "rests_on": """// pattern: (:Utility)<-[:BUYS_FROM]-{1,3}(:Utility)
MATCH chain = (u:Utility)<-[:BUYS_FROM]-{1,3}(b:Utility)
WHERE u.pwsid IN $river AND NOT b.pwsid IN $river AND b.active
  AND all(l IN relationships(chain) WHERE l.availability = 'P' OR $include_emergency)
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
WITH b, collect([l IN relationships(chain) | startNode(l).pwsid + '>' + endNode(l).pwsid]) AS chains
RETURN b.pwsid AS pwsid, [k IN chains[0] WHERE all(c IN chains WHERE k IN c)] AS rests_on, size(chains) AS chains,
       [(b)-[l:BUYS_FROM]->(x:Utility) WHERE l.availability = 'P' OR $include_emergency | {pwsid: x.pwsid, name: x.name}] AS sellers,
       [(b)-[:OPERATES]->(i:Intake) | i.name] AS intakes
ORDER BY pwsid""",
    # The call list without the sales in $cut (the page's "without this sale"): see _CUT_REST.
    # Both carry call_list_one's own_source column, so a row keeps its tag with a sale set aside.
    "call_list_cut": _PATTERN_OUTFALL + _ONE_OUTFALL + _CUT_REST.replace(_LAST_COLUMN, _OWN_COLUMN),
    "call_list_cut_seg": _PATTERN_SEG + _ONE_SEG + _CUT_REST.replace(_LAST_COLUMN, _OWN_COLUMN),
    # The river clock at the flows USGS recorded from $date (YYYY-MM-DD), per intake operator; see _CLOCK_F.
    "clock_at": _CLOCK_F + """MATCH (o:Outfall {id: $start_id})-[d:DISCHARGES_TO]->(s0:Seg)
""" + _CLOCK_REST,
    "clock_at_seg": _CLOCK_F + """MATCH (s0:Seg {id: $seg_id})
WITH F, gauge_names, s0, {km: $km, hours: $hours} AS d
""" + _CLOCK_REST,
    # Intakes within $radius_m metres of the start outfall, as the crow flies.
    "radius_contrast": """MATCH (o:Outfall {id: $start_id})
MATCH (i:Intake)
WITH i, point.distance(point({latitude: o.lat, longitude: o.lon}),
                       point({latitude: i.lat, longitude: i.lon})) AS m
WHERE m <= $radius_m
RETURN i.id AS intake, i.pwsid AS pwsid, m / 1609.344 AS miles
ORDER BY miles, intake""",
    # "Will it reach X?": the connection from the start outfall to utility $pwsid by river and up to
    # 3 sales (sales lists the river utility first, $pwsid last). The one connection the call list
    # shows for that utility, so the path it returns is the path the list shows. No rows means no path.
    # Every node between the river system and the buyer must be active, the buyer too (unless it is
    # the river system), and ties go as call_list_one breaks them (sales, then intake).
    "reach_check_row": """MATCH (o:Outfall {id: $start_id})-[d:DISCHARGES_TO]->(s0:Seg)
MATCH chain = (:Utility {pwsid: $pwsid})-[:BUYS_FROM]->{0,3}(u:Utility)
WHERE all(r IN relationships(chain) WHERE r.availability = 'P' OR $include_emergency)
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR nodes(chain)[0].active)
MATCH (u)-[:OPERATES]->(i:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN [n IN reverse(nodes(chain)) | n.pwsid] AS sales, """ + _RIVER_FIELDS + """
ORDER BY size(sales), river_km, sales, intake, segs
LIMIT 1""",
    # "What's upstream of this tap?": reach_check_row run backwards. From utility $pwsid up its sales
    # (the same active rules), to each intake, up the river to every permitted outfall that is not
    # stormwater-only. One row per outfall, with the connection reach_check_row would return for that
    # outfall and $pwsid (fewest sales, then least river km), so each row's km is the km on that
    # outfall's call list. No rows means no intake in this graph is reached (every intake has an outfall above it).
    # The outfall is matched before the path so each ALL SHORTEST runs between two bound segments: the
    # same rows in about 1.4 s in relate-wasm 1.1.0, against about 5 s with the start segment left open.
    "upstream_of": """MATCH chain = (:Utility {pwsid: $pwsid})-[:BUYS_FROM]->{0,3}(u:Utility)
WHERE all(r IN relationships(chain) WHERE r.availability = 'P' OR $include_emergency)
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR nodes(chain)[0].active)
MATCH (u)-[:OPERATES]->(i:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (o:Outfall)-[d:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH o, u, i, [n IN reverse(nodes(chain)) | n.pwsid] AS sales, [n IN nodes(p) | n.id] AS segs,
     d.km + reduce(k = 0.0, f IN relationships(p) | k + f.km) AS river_km
ORDER BY size(sales), river_km, sales, i.id, segs
WITH o, collect({sales: sales, river_name: u.name, intake: i.id, segs: segs, river_km: river_km})[0] AS r
RETURN o.id AS id, o.name AS name, o.npdes_id AS npdes_id, o.major AS major, o.comid AS comid,
       o.lat AS lat, o.lon AS lon, r.sales[0] AS river_pwsid, r.river_name AS river_name,
       r.intake AS intake, r.sales AS sales, r.segs AS segs, r.river_km AS river_km
ORDER BY river_km, id""",
    # upstream_of's headline without its paths: the same chain and active rules, then ANY SHORTEST with no
    # path variable, which only asks whether each outfall reaches each intake (about 25 ms, against about
    # 1.5 s for the ALL SHORTEST that binds the path). One row: the permitted non-stormwater outfalls
    # upstream of $pwsid and how many are major. Equal to the row count and major count of upstream_of.
    "upstream_count": """MATCH chain = (:Utility {pwsid: $pwsid})-[:BUYS_FROM]->{0,3}(u:Utility)
WHERE all(r IN relationships(chain) WHERE r.availability = 'P' OR $include_emergency)
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR nodes(chain)[0].active)
MATCH (u)-[:OPERATES]->(i:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT o
RETURN count(o) AS outfalls, sum(CASE WHEN o.major THEN 1 ELSE 0 END) AS major""",
    # The overflow watch (web/watch.html): upstream_of's chain and active rules, with $starts (reported
    # overflows already snapped to a reach, each {n, seg, km, hours, missing_km} from pin_offset) in place of
    # outfalls. One row per start that reaches $pwsid's own intake or a seller's, at the km and with the
    # clock fields call_list_one_seg gives $pwsid from that start: the nearest chain by sales depth, then km.
    # tests/web/watch.test.mjs checks it against call_list_one_seg for every utility and every routed report.
    "watch_starts": """MATCH chain = (:Utility {pwsid: $pwsid})-[:BUYS_FROM]->{0,3}(u:Utility)
WHERE all(r IN relationships(chain) WHERE r.availability = 'P' OR $include_emergency)
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR nodes(chain)[0].active)
MATCH (u)-[:OPERATES]->(i:Intake)-[:DRAWS_FROM]->(s:Seg)
UNWIND $starts AS st
MATCH (s0:Seg {id: st.seg})
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH st, u, i, size(relationships(chain)) AS depth, [n IN reverse(nodes(chain)) | n.pwsid] AS sales,
     st.km + reduce(k = 0.0, f IN relationships(p) | k + f.km) AS river_km,
     st.hours + reduce(h = 0.0, f IN relationships(p) | h + f.hours) AS hours,
     st.missing_km + reduce(m = 0.0, f IN relationships(p) | m + f.missing_km) AS missing_km,
     s0.tidal OR any(f IN relationships(p) WHERE f.tidal) AS tidal,
     any(f IN relationships(p) WHERE f.pool) AS pool,
     reduce(t = CASE WHEN s0.tidal THEN {km: 0.0, done: true} ELSE {km: st.km, done: false} END,
            f IN relationships(p) |
            CASE WHEN t.done OR f.tidal THEN {km: t.km, done: true}
                 ELSE {km: t.km + f.km, done: false} END).km AS tidal_from_km
ORDER BY depth, river_km, sales, i.id
WITH st, collect({via: u.name, via_pwsid: u.pwsid, intake: i.id, sales: sales, river_km: river_km, hours: hours,
                  missing_km: missing_km, tidal: tidal, pool: pool, tidal_from_km: tidal_from_km})[0] AS r
RETURN st.n AS report, r.via AS via, r.via_pwsid AS via_pwsid, r.intake AS intake, r.sales AS sales,
       r.river_km AS river_km, r.hours AS hours, r.missing_km AS missing_km, r.tidal AS tidal, r.pool AS pool,
       r.tidal_from_km AS tidal_from_km
ORDER BY river_km, report""",
    # The basin sweep in one statement: call_list_one's river and buyer counts for every non-stormwater
    # outfall that reaches an intake, one row each (outfalls reaching nothing have no row; they count as
    # zero). Intakes come first, ANY SHORTEST with no path variable, and each river utility's sales chains
    # are expanded once and joined to the outfalls. pipeline/sweep.py checks it against the 759-statement
    # loop of call_list_one, row for row. Permanent sales only, as sweep.json.
    "sweep_all": """MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (u:Utility)-[:OPERATES]->(i)
WITH DISTINCT u, s
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u, o
WITH u, collect(o) AS os
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH u, os, b, min(size(relationships(chain))) AS depth
UNWIND os AS o
WITH o, b, min(depth) AS depth
RETURN o.id AS id,
       sum(CASE WHEN depth = 0 THEN 1 ELSE 0 END) AS river,
       sum(CASE WHEN depth = 0 THEN coalesce(b.population, 0) ELSE 0 END) AS river_people,
       sum(CASE WHEN depth > 0 THEN 1 ELSE 0 END) AS buyers,
       sum(CASE WHEN depth > 0 THEN coalesce(b.population, 0) ELSE 0 END) AS buyer_people
ORDER BY id""",
    # The call-list zones: one row per distinct call list in the basin. Every Seg with a drinking-water
    # system downstream is in exactly one row, the one whose systems list is the list call_list_one returns
    # from an outfall starting on that Seg. A river reach takes the same list from its top as from its
    # bottom, so this is the list for every outfall on the reach. Intakes are reached by ANY SHORTEST from
    # each Seg (reachability, as sweep_all); sales chains are expanded once; the rules are call_list_one's
    # with include_emergency false: permanent sales only, every node between a river system and a buyer
    # active, the buyer active unless it is the river system. Reaches with no system downstream have no row.
    # pipeline/sweep.py writes web/data/zones.json from these rows, and a test checks every placed
    # outfall's zone against call_list_one, pwsid for pwsid.
    "call_zones": """MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (u:Utility)-[:OPERATES]->(i)
WITH DISTINCT u, s
MATCH (s0:Seg)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u, s0
WITH u, collect(s0) AS segs
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH DISTINCT segs, b
UNWIND segs AS s0
WITH DISTINCT s0, b
ORDER BY b.pwsid
WITH s0, collect(b.pwsid) AS systems, sum(coalesce(b.population, 0)) AS people
WITH systems, people, collect(s0.id) AS reaches
RETURN size(systems) AS n_systems, people, size(reaches) AS n_reaches, reaches, systems
ORDER BY people DESC, n_systems DESC""",
    # Close an intake (the page's "What if this intake closed?" and the agent's what-if). The page writes
    # the flag in the tab's in-memory database only; a reload discards it. Nothing reads the flag but
    # stranded_buyers, so the call list is the same with or without it.
    "set_intake_closed": """MATCH (u:Utility {pwsid: $pwsid})-[:OPERATES]->(i:Intake)
SET i.closed = $closed
RETURN i.id AS intake, i.closed AS closed
ORDER BY intake""",
    # Buyers left with no other permanent seller in SDWIS once a utility's intakes are closed. A utility
    # counts as closed when $closed lists its pwsid (a read: nothing is written) or when every one of its
    # intakes has closed = true (the page's flag, set by set_intake_closed). A buyer is active, holds no
    # intake of its own, and every one of its permanent sellers is closed or stranded, with at least one
    # such seller. Stranded buyers are followed up to three sales deep: three rounds, each adding the
    # buyers whose sellers are closed or already found, so depth is the round a buyer appears in. Emergency
    # links never count. Permanent sellers are not filtered by activity, as in SDWIS.
    "stranded_buyers": """MATCH (u:Utility)-[:OPERATES]->(i:Intake)
WITH u, collect(i) AS intakes
WHERE u.pwsid IN $closed OR ($use_flags AND all(x IN intakes WHERE x.closed = true))
WITH collect(u.pwsid) AS closed
MATCH (b:Utility)
WHERE b.active AND NOT (b)-[:OPERATES]->(:Intake)
WITH closed, collect({pwsid: b.pwsid, name: b.name, people: b.population,
     sellers: [(b)-[r:BUYS_FROM]->(x:Utility) WHERE r.availability = 'P' | {pwsid: x.pwsid, name: x.name}]}) AS buyers
WITH closed, reduce(found = [], k IN [1, 2, 3] |
     found + [x IN buyers
              WHERE size(x.sellers) > 0
                AND all(s IN x.sellers WHERE (s.pwsid IN closed) OR (s.pwsid IN [m IN found | m.pwsid]))
                AND NOT (x.pwsid IN [m IN found | m.pwsid])
              | {pwsid: x.pwsid, name: x.name, people: x.people, sellers: x.sellers, depth: k}]) AS found
UNWIND found AS m
RETURN m.pwsid AS pwsid, m.name AS name, m.people AS people, m.depth AS depth,
       [s IN m.sellers | s.pwsid] AS sellers, [s IN m.sellers | s.name] AS seller_names
ORDER BY depth, pwsid""",
    # A utility's name and population by PWSID (reach_check_row names the buyer at the end of a chain).
    "utility_by_pwsid": """MATCH (u:Utility {pwsid: $pwsid})
RETURN u.name AS name, u.population AS people""",
    # SDWIS administrative contact for a list of systems (the page's phone column). A separate statement
    # so the call-list templates stay as the agent prompt quotes them.
    "utility_phones": """MATCH (u:Utility) WHERE u.pwsid IN $pwsids
RETURN u.pwsid AS pwsid, u.phone AS phone, u.phone_ext AS phone_ext
ORDER BY pwsid""",
    # own_source for the walk references (call_list here, callList in web/calllist.js), looked up by pwsid apart
    # from call_list_one so the parity tests compare two derivations of call_list_one's own_source column.
    "utility_sources": """MATCH (u:Utility) WHERE u.pwsid IN $pwsids
RETURN u.pwsid AS pwsid, u.own_source AS own_source
ORDER BY pwsid""",
    # Wave 13 (J7 step 5, By number): the listed SDWIS numbers that reach a list's systems, one row per number and extension,
    # with the systems that share it. Asheboro's 77 have 45 (web/data/claims.json listed_numbers). The same number says
    # nothing about who operates the systems.
    "listed_numbers": """MATCH (u:Utility) WHERE u.pwsid IN $pwsids
WITH u.phone AS phone, u.phone_ext AS phone_ext, collect(u.pwsid) AS systems
RETURN phone, phone_ext, size(systems) AS n, systems
ORDER BY n DESC, phone, phone_ext""",
    # The page's outfall picker: every outfall that is not stormwater-only, by name. major picks storm mode's sources.
    "outfall_picker": """MATCH (o:Outfall) WHERE NOT o.stormwater
RETURN o.id AS id, o.name AS name, o.npdes_id AS npdes_id, o.comid AS comid, o.lat AS lat, o.lon AS lon, o.major AS major
ORDER BY name, id""",
    # Permits ICIS marks terminated (PERMIT_STATUS_CODE TRM) and the year of TERMINATION_DATE. The picker and the
    # upstream panel tag their outfalls "permit terminated <year>"; they stay in every count.
    "terminated_permits": """MATCH (p:Permit) WHERE p.status = 'TRM'
RETURN p.npdes_id AS npdes_id, p.terminated AS terminated
ORDER BY npdes_id""",
    # Stream names for a breadcrumb: the segment ids in a path's segs, with their names.
    "seg_names": """MATCH (s:Seg) WHERE s.id IN $ids
RETURN s.id AS id, s.name AS name""",
    # Candidate starts for free text: full-text over outfall, facility and utility names, plus an
    # exact outfall id or permit id. A facility row is resolved to its outfalls, so every row with
    # kind 'outfall' is a valid $start_id; kind 'utility' is a valid $pwsid for reach_check_row.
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
    # Trace it back: river samples narrow the permitted outfalls above a tap. $within is the tap's intake
    # reaches (an outfall must reach one of them), $found the reaches whose sample came back found (it must
    # reach all), $clear the ones not found (it must reach none). trace_candidates returns the reaches still
    # in play, by river km; trace_next the reach whose sample would split them most evenly. No rows from
    # trace_next means every candidate sits on one reach. The shorthand quantifier on purpose: the
    # group-variable form hangs past 40 s on relate-wasm 1.1.0 where this takes about 7 ms a pair.
    "trace_candidates": _PATTERN_TRACE + _TRACE_FILTER + """RETURN s0.id AS seg, s0.name AS name, s0.river_km_to_mouth AS km, outfalls
ORDER BY km, seg""",
    # Ties go to the lower river km, then id. tie is the best reach that splits as evenly but into a different
    # set of candidate reaches (a reach just below the pick, with the same reaches above it, is no tie).
    "trace_next": _PATTERN_TRACE + _TRACE_FILTER + """WITH collect({s: s0, w: size(outfalls)}) AS cand, sum(size(outfalls)) AS n
UNWIND cand AS c
WITH n, c.s AS s0, c.w AS w
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(m:Seg)
WITH n, m, sum(w) AS above, collect(s0.id) AS ups
WHERE above < n
WITH n, m, above, ups ORDER BY abs(2 * above - n), m.river_km_to_mouth, m.id
WITH n, collect({m: m, above: above, ups: ups}) AS ranked
WHERE size(ranked) > 0
WITH n, ranked[0] AS b, [r IN ranked WHERE abs(2 * r.above - n) = abs(2 * ranked[0].above - n) AND r.ups <> ranked[0].ups][0] AS t
WITH n, b.m AS m, b.above AS above, t.m AS tm
OPTIONAL MATCH (m)-[:GAUGED_BY]->(g:Gauge)
RETURN m.id AS sample, m.name AS name, m.river_km_to_mouth AS km, g.site AS gauge, g.name AS gauge_name,
       above, n - above AS rest, n, tm.id AS tie, tm.name AS tie_name""",
    # The autoplay's answers: every reach below one outfall's reach. A sample there is answered found.
    "trace_down": _PATTERN_TRACE + """MATCH (o:Outfall {id: $start_id})-[:DISCHARGES_TO]->(s0:Seg)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(m:Seg)
RETURN collect(m.id) AS down""",
    # watch.html's default view (W7): for each routed DEQ report, the systems on its call list, as
    # call_list_one_seg counts them (permanent sales, up to 3 deep). A report with no intake below gives no row.
    "watch_lists": """UNWIND $starts AS st
MATCH (s0:Seg {id: st.seg})
MATCH (u:Utility)-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT st, u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH st, b, min(size(relationships(chain))) AS depth
RETURN st.n AS report,
       sum(CASE WHEN depth = 0 THEN 1 ELSE 0 END) AS intake_systems,
       sum(CASE WHEN depth > 0 THEN 1 ELSE 0 END) AS buyers
ORDER BY report""",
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
    own_source: bool | None  # set by call_list (reach_check rows leave it out): an active, permanent own source (SDWIS)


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

    own = {r["pwsid"]: r["own_source"] for r in _fetch(con, "utility_sources", {"pwsids": [r["pwsid"] for r in rows]})} if rows else {}
    for r in rows:
        r["own_source"] = own.get(r["pwsid"])
    conservative = [r for r in rows if r["kind"] == "intake" or set(sellers_of[r["pwsid"]]) <= river]
    return {
        "rows": rows,
        "systems": len(rows),
        "people": sum(r["people"] or 0 for r in rows),
        "systems_conservative": len(conservative),
        "people_conservative": sum(r["people"] or 0 for r in conservative),
        "empty_message": None if rows else EMPTY_MESSAGE,
    }


def reach_check(con, start_id: str, pwsid: str, include_emergency: bool = False, template: str = "reach_check_row") -> Row | None:
    """Will water from start_id reach utility pwsid? Its Row (path included), or None for no path.
    The default is the path the call list shows for that row (reach_check_row, the page's proof and the agent's)."""
    found = _fetch(con, template, {"start_id": start_id, "pwsid": pwsid, "include_emergency": include_emergency})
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

