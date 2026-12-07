"""Terminated permits (ICIS PERMIT_STATUS_CODE TRM): carried onto Permit, tagged on the page, kept in every count."""
from __future__ import annotations
import json

import pytest
import relate

from pipeline.build_store import STORE, WEB_DATA
from pipeline.permits import _terminated
from pipeline.queries import QUERIES

OAK_ISLAND = "NC0410020"


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def test_terminated_year_only_for_trm():
    assert _terminated({"PERMIT_STATUS_CODE": "TRM", "TERMINATION_DATE": "03/31/2018"}) == 2018
    assert _terminated({"PERMIT_STATUS_CODE": "EFF", "TERMINATION_DATE": "03/31/2018"}) is None
    assert _terminated({"PERMIT_STATUS_CODE": "TRM", "TERMINATION_DATE": ""}) is None
    assert _terminated({}) is None


def test_150_picker_outfalls_have_a_terminated_permit_and_stay_in_the_sweep(con):
    trm = {r["npdes_id"]: r["terminated"] for r in con.execute(QUERIES["terminated_permits"]).fetchall()}
    picker = [dict(r) for r in con.execute(QUERIES["outfall_picker"]).fetchall()]
    tagged = [o for o in picker if o["npdes_id"] in trm]
    assert (len(picker), len(tagged), sum(o["major"] for o in tagged)) == (759, 150, 9)
    assert all(isinstance(trm[o["npdes_id"]], int) for o in tagged)
    assert trm["NC0000663"] == 2018  # Cape Fear Manufacturing, the picker's done check
    swept = {r["id"] for r in json.loads((WEB_DATA / "sweep.json").read_text())["outfalls"]}
    assert {o["id"] for o in tagged} <= swept


def test_oak_island_upstream_keeps_its_terminated_rows(con):
    trm = {r["npdes_id"] for r in con.execute(QUERIES["terminated_permits"]).fetchall()}
    rows = [dict(r) for r in con.execute(QUERIES["upstream_of"], {"pwsid": OAK_ISLAND, "include_emergency": False}).fetchall()]
    assert (len(rows), sum(r["npdes_id"] in trm for r in rows)) == (609, 119)
