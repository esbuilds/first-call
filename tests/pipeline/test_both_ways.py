"""Sales recorded both ways (docs/numbers.md, "Some pairs of systems are recorded buying from each other").

162 pairs, 6 permanent both ways; 41 chains into Sanford under the default path mode, 35 with ACYCLIC; and
call_list_one with ACYCLIC on its sales chain returns the same rows from Asheboro.
"""
from __future__ import annotations
import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def one(con, q, params=None):
    return [dict(r) for r in con.execute(q, params or {}).fetchall()]


def test_pairs_recorded_both_ways(con):
    assert one(con, "MATCH (a:Utility)-[x:BUYS_FROM]->(b:Utility)-[y:BUYS_FROM]->(a) WHERE a.pwsid < b.pwsid "
                    "RETURN count(*) AS pairs, sum(CASE WHEN x.availability = 'P' AND y.availability = 'P' THEN 1 ELSE 0 END) AS both_permanent") \
        == [{"pairs": 162, "both_permanent": 6}]


def test_chains_into_sanford_trail_and_acyclic(con):
    n = lambda mode: one(con, f"MATCH p = {mode}(:Utility {{pwsid: 'NC0353010'}})<-[:BUYS_FROM]-{{1,3}}(b:Utility) RETURN count(p) AS c")[0]["c"]
    assert (n(""), n("ACYCLIC ")) == (41, 35)


def test_call_list_one_is_the_same_with_acyclic_sales_chains(con):
    q = QUERIES["call_list_one"]
    acyclic = q.replace("MATCH chain = (u)", "MATCH chain = ACYCLIC (u)")
    assert acyclic != q
    p = {"start_id": "NC0026123001", "include_emergency": False, "max_sales": 3}
    rows = one(con, q, p)
    assert len(rows) == 77 and one(con, acyclic, p) == rows
