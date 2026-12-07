"""rests_on (pipeline/queries.py): the sale records each buyer row cannot be on the list without.

The reference is brute force: rerun call_list_one with each sale in play excluded, one at a time, and see
which rows leave. rests_on must name exactly those sales for exactly those rows. Numbers are graph.md's G1.
"""
from __future__ import annotations
import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES

ASHEBORO = "NC0026123001"
JOHNSTON = "NC0351070>NC0343045"  # Johnston Co-West buys from Harnett Regional Water
SAMPSON = "NC0382070>NC0343010"  # Sampson Co Water District II buys from Dunn (emergency links on)
CUT = QUERIES["call_list_cut"]  # call_list_one with $cut: sales ("buyer>seller") a chain may not use
# Every sale on some chain that could put a buyer on the list.
IN_PLAY = """MATCH chain = (u:Utility)<-[:BUYS_FROM]-{1,3}(b:Utility)
WHERE u.pwsid IN $river AND NOT b.pwsid IN $river AND b.active
  AND all(l IN relationships(chain) WHERE l.availability = 'P' OR $include_emergency)
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
UNWIND relationships(chain) AS l
RETURN DISTINCT startNode(l).pwsid + '>' + endNode(l).pwsid AS sale"""


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def rows(con, cypher, params):
    return [dict(r) for r in con.execute(cypher, params).fetchall()]


def run(con, emergency):
    base = rows(con, QUERIES["call_list_one"], {"start_id": ASHEBORO, "include_emergency": emergency, "max_sales": 3})
    river = [r["pwsid"] for r in base if r["kind"] == "intake"]
    rests = rows(con, QUERIES["rests_on"], {"river": river, "include_emergency": emergency})
    return base, river, rests


def carried(base, rests):
    """sale -> (systems, people) resting on it."""
    people = {r["pwsid"]: r["people"] or 0 for r in base}
    out = {}
    for r in rests:
        for s in r["rests_on"]:
            n, p = out.get(s, (0, 0))
            out[s] = (n + 1, p + people[r["pwsid"]])
    return out


@pytest.mark.parametrize("emergency", [False, True])
def test_rests_on_equals_brute_force(con, emergency):
    base, river, rests = run(con, emergency)
    assert {r["pwsid"] for r in rests} == {r["pwsid"] for r in base if r["kind"] == "buyer"}
    sales = [r["sale"] for r in rows(con, IN_PLAY, {"river": river, "include_emergency": emergency})]
    if not emergency:
        assert len(sales) == 72
    on = {r["pwsid"] for r in base}
    brute = {}
    for s in sales:
        left = {r["pwsid"] for r in rows(con, CUT, {"start_id": ASHEBORO, "include_emergency": emergency, "max_sales": 3, "cut": [s]})}
        assert left <= on
        for p in on - left:
            brute.setdefault(p, set()).add(s)
    assert {r["pwsid"]: set(r["rests_on"]) for r in rests if r["rests_on"]} == brute


def test_asheboro_pins(con):
    base, _, rests = run(con, False)
    assert len(rests) == 67
    assert sum(1 for r in rests if r["rests_on"]) == 63
    c = carried(base, rests)
    assert len(c) == 63
    assert c[JOHNSTON] == (16, 167_268)
    assert max(c.values(), key=lambda v: v[1]) == (16, 167_268)
    none = {r["pwsid"]: r["chains"] for r in rests if not r["rests_on"]}
    assert none == {"NC0326020": 2, "NC0351025": 2, "NC0392055": 2, "NC5026019": 2}
    clayton = next(r for r in rests if r["pwsid"] == "NC0351020")
    assert clayton["rests_on"] == [JOHNSTON, "NC0351020>NC0351070"]  # river end first
    jcw = next(r for r in rests if r["pwsid"] == "NC0351070")
    assert jcw["intakes"] == ["NEUSE RIVER"]
    assert {s["name"] for s in jcw["sellers"]} >= {"RALEIGH, CITY OF", "HARNETT REGIONAL WATER"}


def test_asheboro_pins_with_emergency(con):
    base, _, rests = run(con, True)
    assert len(rests) == 104
    c = carried(base, rests)
    assert len(c) == 89
    assert c[SAMPSON] == (13, 102_009)
    assert max(c.values(), key=lambda v: v[1]) == (13, 102_009)
