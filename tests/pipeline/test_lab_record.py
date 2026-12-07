"""Lab record (wave 10 B): web/data/lab-record.json against the store.

EPA's UCMR 3 survey (2013 to 2016) counted against Asheboro's list. The EPA file isn't in the repo, so
this pins the committed counts: the statement reruns in relate-db to the file's own result rows, and every
claim the page's four lines make is checked against the store. tests/web/lab.test.mjs runs the same
statement in relate-wasm against the same rows. Counts only: no names, no result values.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES, call_list
from pipeline.ucmr3 import ASHEBORO, BUYER, BUYER_POINTS, CONTROL, JORDAN, LAB_RECORD, SENTENCE

ROOT = Path(__file__).resolve().parents[2]
DATA = json.loads((ROOT / "web" / "data" / "lab-record.json").read_text())
GRAPH = json.loads((ROOT / "web" / "data" / "graph.json").read_text())
# Outfalls in DEQ's 1,4-dioxane releases: the four in docs/numbers.md "Five DEQ notices, replayed"
# (Asheboro, T.Z. Osborne, South Burlington, Eastside) and Reidsville's plant (its Oct 2019 release).
DEQ_OUTFALLS = [ASHEBORO, "NC0047384001", "NC0023876001", "NC0023868001", "NC0024881001"]
EMWD = BUYER_POINTS["EPTDS from EMWD Water"]


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def row(rows, s, listed):
    [r] = [r for r in rows if r["set"] == s and r["listed"] is listed]
    return r


def test_relate_db_reruns_to_the_files_rows(con):
    assert DATA["cypher"] == LAB_RECORD
    rows = [dict(r) for r in con.execute(LAB_RECORD, {"start_id": ASHEBORO, "tested": DATA["tested"]}).fetchall()]
    assert rows == DATA["result"]


def test_the_counts():
    rows = DATA["result"]
    assert {r["list"] for r in rows} == {77}
    on = row(rows, "survey", True)
    assert (on["entries"], on["with_detection"], on["samples"], on["detections"]) == (15, 15, 109, 61)
    off = row(rows, "survey", False)
    assert (off["entries"], off["with_detection"], off["samples"], off["detections"]) == (124, 28, 955, 127)
    c = row(rows, "control", False)
    assert (c["entries"], c["samples"], c["detections"]) == (5, 28, 0)
    j = row(rows, "jordan", False)
    assert (j["entries"], j["with_detection"], j["samples"], j["detections"]) == (3, 3, 12, 12)
    p1, p0 = row(rows, "points", True), row(rows, "points", False)
    assert (p1["entries"], p1["samples"], p1["detections"]) == (1, 4, 4)
    assert (p0["entries"], p0["samples"], p0["detections"]) == (18, 37, 0)
    assert len(rows) == 6  # no control, Jordan or point entry landed on the other side


def test_jordan_lake_intake_and_its_upstream_outfalls(con):
    # Two of the three draw from one intake segment; the third buys from one of them.
    op = {r["b"]: r["a"] for r in GRAPH["rels"]["OPERATES"]}
    segs = {op[r["a"]]: r["b"] for r in GRAPH["rels"]["DRAWS_FROM"]}
    drawers = [k for k in JORDAN if k in segs]
    assert len(drawers) == 2 and len({segs[k] for k in drawers}) == 1
    [buyer] = [k for k in JORDAN if k not in segs]
    assert any(r["a"] == buyer and r["b"] in drawers and r["p"]["availability"] == "P" for r in GRAPH["rels"]["BUYS_FROM"])
    # The page's count is the shipped upstream_count, the same for all three; Asheboro's outfall isn't in it.
    ups = [dict(con.execute(QUERIES["upstream_count"], {"pwsid": k, "include_emergency": False}).fetchall()[0]) for k in JORDAN]
    assert ups == DATA["jordan_upstream"] and {u["outfalls"] for u in ups} == {221}
    above = {r["id"] for r in con.execute(QUERIES["upstream_of"], {"pwsid": JORDAN[0], "include_emergency": False}).fetchall()}
    assert len(above) == 221 and not set(DEQ_OUTFALLS) & above


def test_control_and_jordan_are_off_every_deq_release_list(con):
    for oid in DEQ_OUTFALLS:
        on = {r["pwsid"] for r in call_list(con, oid)["rows"]}
        assert not on & set(CONTROL + JORDAN), oid


def test_the_buyers_purchase_points(con):
    on = {r["pwsid"] for r in call_list(con, ASHEBORO)["rows"]}
    assert BUYER in on
    sales = {(r["a"], r["b"]) for r in GRAPH["rels"]["BUYS_FROM"] if r["p"]["availability"] == "P"}
    assert all((BUYER, s) in sales for s in BUYER_POINTS.values())
    # Only the point named for the seller on this list is counted as listed.
    assert [s for s in BUYER_POINTS.values() if s in on] == [EMWD]


def test_counts_only():
    assert DATA["sentence"] == SENTENCE and DATA["years"] == [2013, 2016]
    for t in DATA["tested"]:
        assert set(t) == {"pwsid", "set", "n", "det"} and 0 <= t["det"] <= t["n"]
    page = "\n".join((ROOT / p).read_text() for p in ("web/data/lab-record.json", "web/lab.js", "web/index.html"))
    assert not re.search(r"µg|ug/L|unsafe|contaminat", page, re.I)
    # No PWSID outside the data file and the tests.
    assert not re.search(r"NC\d{7}", (ROOT / "web/lab.js").read_text())
