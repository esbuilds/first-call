"""call_list_cut(_seg) (pipeline/queries.py): the call list without the sales in $cut, the page's "without this sale".

$cut [] must give call_list_one's rows exactly; a cut changes only which chains are walked, never the store.
"""
from __future__ import annotations
import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES, pin_offset, river_segments

ASHEBORO = "NC0026123001"
JOHNSTON = "NC0351070>NC0343045"  # Johnston Co-West buys from Harnett Regional Water
PINS = {"greensboro": 8890656, "coats": 8845551}  # the page's two pin starts (tests/web/snap.test.mjs)


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def rows(con, name, params):
    return [dict(r) for r in con.execute(QUERIES[name], params).fetchall()]


def params(start, cut=None, emergency=False):
    p = {"include_emergency": emergency, "max_sales": 3, **({} if cut is None else {"cut": cut})}
    if isinstance(start, str):
        return {**p, "start_id": start}
    seg = next(s for s in river_segments().values() if start in s["comids"])
    return {**p, "start_id": f"pin:{start}", "seg_id": seg["id"], **pin_offset(seg, start)}


def test_cut_is_call_list_one_with_one_more_predicate():
    for one, cut in (("call_list_one", "call_list_cut"), ("call_list_one_seg", "call_list_cut_seg")):
        assert QUERIES[cut] != QUERIES[one] and QUERIES[cut].count("$cut") == 1
        assert QUERIES[cut].split("\n")[0] == QUERIES[one].split("\n")[0]  # the same pattern line


@pytest.mark.parametrize("start", [ASHEBORO, PINS["greensboro"], PINS["coats"]], ids=["asheboro", "greensboro", "coats"])
@pytest.mark.parametrize("emergency", [False, True])
def test_empty_cut_is_call_list_one(con, start, emergency):
    seg = "" if isinstance(start, str) else "_seg"
    base = rows(con, f"call_list_one{seg}", params(start, emergency=emergency))
    assert base
    assert rows(con, f"call_list_cut{seg}", params(start, [], emergency)) == base


def test_johnston_cut(con):
    def count(name):
        return con.execute(f"MATCH {name} RETURN count(*) AS n").fetchall()[0]["n"]
    before = count("()"), count("()-[]->()")
    base = rows(con, "call_list_one", params(ASHEBORO))
    cut = rows(con, "call_list_cut", params(ASHEBORO, [JOHNSTON]))
    assert (len(base), sum(r["people"] or 0 for r in base)) == (77, 1_322_885)
    assert (len(cut), sum(r["people"] or 0 for r in cut)) == (61, 1_155_617)
    gone = {r["pwsid"] for r in base} - {r["pwsid"] for r in cut}
    river = [r["pwsid"] for r in base if r["kind"] == "intake"]
    rests = rows(con, "rests_on", {"river": river, "include_emergency": False})
    assert gone == {r["pwsid"] for r in rests if JOHNSTON in r["rests_on"]}  # G1's row for this sale
    assert (count("()"), count("()-[]->()")) == before  # nothing written
