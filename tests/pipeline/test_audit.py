"""Wave 3 audit pins: numbers a judge can check against the store and against NC's 2025 water supply plans."""
from __future__ import annotations
import json

import pytest
import relate

from pipeline.build_store import STORE, WEB_DATA
from pipeline.queries import QUERIES

ASHEBORO = "NC0026123001"
HARNETT, DUNN = "NC0343045", "NC0343010"


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def _rows(con, name, params):
    return [dict(r) for r in con.execute(QUERIES[name], params).fetchall()]


def test_basin_609_and_upstream_609_are_the_same_outfalls(con):
    # README: "609 of those also reach systems that buy" (sweep.json) and "609 outfalls, 46 major"
    # upstream of Oak Island (upstream_count). Same count because they are the same set of IDs.
    sweep = json.loads((WEB_DATA / "sweep.json").read_text())["outfalls"]
    buyers = {r["id"] for r in sweep if r["buyers"] > 0}
    for pwsid in ("NC0410020", "NC0465010"):  # Oak Island, CFPUA
        params = {"pwsid": pwsid, "include_emergency": False}
        assert {r["id"] for r in _rows(con, "upstream_of", params)} == buyers, pwsid
        assert _rows(con, "upstream_count", params) == [{"outfalls": 609, "major": 46}], pwsid


def test_harnett_dunn_pair_is_emergency_both_ways_in_the_store(con):
    # SDWIS (the store's source) marks both directions 'E'. Harnett's 2025 LWSP agrees on its sale to Dunn
    # (Emergency, 0.0000 MGD, 0 days) but lists its purchase from Dunn as Regular, 0.0261 MGD, 365 days.
    # The store follows SDWIS; README "Sales edges against the 2025 plans" records the difference.
    q = """MATCH (b:Utility)-[r:BUYS_FROM]->(s:Utility) WHERE b.pwsid IN [$h, $d] AND s.pwsid IN [$h, $d]
           RETURN b.pwsid AS buyer, s.pwsid AS seller, r.availability AS availability ORDER BY buyer"""
    got = [dict(r) for r in con.execute(q, {"h": HARNETT, "d": DUNN}).fetchall()]
    assert got == [{"buyer": DUNN, "seller": HARNETT, "availability": "E"},
                   {"buyer": HARNETT, "seller": DUNN, "availability": "E"}]


def test_default_call_list_follows_only_permanent_sales(con):
    avail = {(r["b"], r["s"]): r["v"] for r in map(dict, con.execute(
        "MATCH (b:Utility)-[r:BUYS_FROM]->(s:Utility) RETURN b.pwsid AS b, s.pwsid AS s, r.availability AS v").fetchall())}
    used = set()
    for r in _rows(con, "call_list_one", {"start_id": ASHEBORO, "include_emergency": False, "max_sales": 3}):
        sales = r["path"][-(r["sales_deep"] + 1):] if r["sales_deep"] else []
        used |= {avail[(buyer, seller)] for seller, buyer in zip(sales, sales[1:])}
    assert used == {"P"}
