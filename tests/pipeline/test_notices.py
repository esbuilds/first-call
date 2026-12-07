"""Five DEQ press releases, replayed blind from the same outfall.

Each release names some of the downstream systems it notified. The walk takes only the
outfall id, so the names cannot shape the list. Every named system must be on the call list,
and (so far) every one is a river intake: no release names a buyer, so the sales chain is
not backtested here. Name-to-PWSID mapping and quotes: README "Five DEQ notices, replayed".
"""
from __future__ import annotations
import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import call_list

SANFORD, FAYETTEVILLE, HARNETT, PENDER = "NC0353010", "NC0326010", "NC0343045", "NC7071011"
CFPUA, BLADEN_BLUFFS, PILGRIMS, BRUNSWICK = "NC0465010", "NC5009012", "NC0353130", "NC0410045"
DUNN, INTL_PAPER, PITTSBORO = "NC0343010", "NC0424820", "NC0319015"

ASHEBORO, OSBORNE = "NC0026123001", "NC0047384001"
BURLINGTON_SOUTH, BURLINGTON_EAST = "NC0023876001", "NC0023868001"

# (release date, outfall, PWSIDs the release names). Burlington's release says "South
# Burlington" and names no outfall; Eastside is run too and gives the same answer.
NOTICES = [
    ("2026-07-22", ASHEBORO, {BLADEN_BLUFFS, BRUNSWICK, CFPUA, DUNN, FAYETTEVILLE, HARNETT,
                              INTL_PAPER, PENDER, PILGRIMS, SANFORD}),
    ("2025-02-07", ASHEBORO, {SANFORD, FAYETTEVILLE, HARNETT, PENDER, CFPUA, BLADEN_BLUFFS,
                              PILGRIMS, INTL_PAPER}),
    ("2025-05-08", ASHEBORO, {SANFORD, FAYETTEVILLE, BRUNSWICK, CFPUA}),
    ("2021-07-01", OSBORNE, {PITTSBORO, FAYETTEVILLE}),
    ("2024-01-25", BURLINGTON_SOUTH, {PITTSBORO}),
    ("2024-01-25", BURLINGTON_EAST, {PITTSBORO}),
]


@pytest.fixture(scope="module")
def lists():
    con = relate.connect(str(STORE), read_only=True)
    try:
        out = {}
        for _, oid, _ in NOTICES:
            if oid not in out:
                out[oid] = {r["pwsid"]: r for r in call_list(con, oid)["rows"]}
        yield out
    finally:
        con.close()


@pytest.mark.parametrize("date,outfall,named", NOTICES, ids=[f"{d}-{o}" for d, o, _ in NOTICES])
def test_every_named_system_is_a_river_intake_on_the_list(lists, date, outfall, named):
    rows = lists[outfall]
    assert named <= rows.keys(), f"named but not on the list: {sorted(named - rows.keys())}"
    assert {p for p in named if rows[p]["kind"] != "intake"} == set()


def test_totals_25_named_and_10_river_intakes_per_start(lists):
    assert sum(len(n) for d, o, n in NOTICES if o != BURLINGTON_EAST) == 25
    for rows in lists.values():
        assert sum(r["kind"] == "intake" for r in rows.values()) == 10
