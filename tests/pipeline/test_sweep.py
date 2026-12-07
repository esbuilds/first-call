"""The basin sweep (Card 2): call_list_one from every placed outfall that is not stormwater-only.

web/data/sweep.json is generated (make store). This rebuilds it from the committed store and
requires the shipped file to match byte for byte, then pins the numbers the page states.
"""
from __future__ import annotations
import json
import statistics

import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES
from pipeline.sweep import SWEEP, loop_rows, sweep_rows, sweep_text


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="module")
def built(con):
    return sweep_text(con)


def test_shipped_sweep_matches_a_rebuild_from_the_store(built):
    assert SWEEP.read_text() == built, "web/data/sweep.json is stale: run make store"


def test_sweep_numbers(built):
    rows = json.loads(built)["outfalls"]
    assert [r["id"] for r in rows] == sorted(r["id"] for r in rows)
    reach = [r for r in rows if r["river"] > 0]
    buy = [r for r in reach if r["buyers"] > 0]
    assert len(rows) == 759
    assert len(reach) == 610
    assert len(buy) == 609
    assert statistics.median(r["buyers"] for r in reach) == 68
    # The one outfall that reaches an intake and no buyer: it reaches only Riegelwood's mill intake.
    assert [(r["id"], r["river"], r["buyers"]) for r in reach if not r["buyers"]] == [("NC0043796001", 1, 0)]
    ash = next(r for r in rows if r["id"] == "NC0026123001")
    assert ash == {"id": "NC0026123001", "river": 10, "river_people": 806_849, "buyers": 67, "buyer_people": 516_036}


def test_swept_outfalls_are_every_placed_non_stormwater_outfall(con, built):
    # The page loops outfall_picker; the sentence calls these "placed outfalls that are not stormwater-only".
    placed = {r["id"] for r in con.execute(
        "MATCH (o:Outfall)-[:DISCHARGES_TO]->(:Seg) WHERE NOT o.stormwater RETURN o.id AS id").fetchall()}
    picker = {r["id"] for r in con.execute(QUERIES["outfall_picker"]).fetchall()}
    assert picker == placed == {r["id"] for r in json.loads(built)["outfalls"]}


def test_sweep_all_equals_the_call_list_one_loop_row_for_row(con):
    # The file is counted by sweep_all (one statement). The 759 call_list_one statements are the reference:
    # every outfall, the same four counts, no exceptions. --check runs the same comparison.
    one, many = loop_rows(con), sweep_rows(con)
    assert [r["id"] for r in one] == [r["id"] for r in many] and len(one) == 759
    assert one == many
    assert sum(1 for r in many if r["river"]) == 610


def test_sweep_all_equals_the_committed_sweep_json(con):
    assert sweep_rows(con) == json.loads(SWEEP.read_text())["outfalls"]
