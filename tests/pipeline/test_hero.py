"""The hero query against the built store (run `make store` first).

Contract numbers are the spike's (spec section 3). The ten notice PWSIDs come from the
intake ids in test_intakes.NOTICE ("PWSID-Facility_ID").
"""
from __future__ import annotations
import json
import re
import shutil
from collections import Counter
from pathlib import Path

import pytest
import relate
from test_intakes import NOTICE

from pipeline.build_store import STORE
from pipeline.build_store import CAPE_FEAR_MOUTH, WEB_DATA
from pipeline.queries import EMPTY_MESSAGE, MISSING_KM_WARN, QUERIES, _clock, call_list, pin_offset, reach_check, river_segments

ASHEBORO = "NC0026123001"  # Asheboro WWTP outfall 001, Hasketts Creek
PWSID = {name: iid.split("-")[0] for name, iid in NOTICE.items()}
RALEIGH = "NC0392010"  # City of Raleigh, Neuse basin
SOUTH_DURHAM = "NC0047597001"  # South Durham WRF; its path to Sanford runs through Jordan Lake
# Tidal-start and empty-result outfalls are chosen in test bodies from the store, by property.


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="module")
def asheboro(con):
    return call_list(con, ASHEBORO)


def by_pwsid(cl):
    return {r["pwsid"]: r for r in cl["rows"]}


def test_asheboro_river_only(asheboro):
    river = [r for r in asheboro["rows"] if r["kind"] == "intake"]
    assert len(river) == 10
    assert {r["pwsid"] for r in river} == set(PWSID.values())
    assert sum(r["people"] or 0 for r in river) == 806_849
    assert all(r["sales_deep"] == 0 and r["via"] is None for r in river)
    # Arrival order and distances from spec section 3 (river km includes the outfall reach).
    assert river[0]["pwsid"] == PWSID["Pilgrim's Pride"]
    assert river[-1]["pwsid"] == PWSID["International Paper"]
    rows = by_pwsid(asheboro)
    assert rows[PWSID["Sanford"]]["river_km"] == pytest.approx(149.3, rel=0.01)
    assert rows[PWSID["Sanford"]]["hours"] == pytest.approx(110, rel=0.03)
    assert rows[PWSID["Fayetteville PWC"]]["river_km"] == pytest.approx(230.6, rel=0.01)
    assert rows[PWSID["Fayetteville PWC"]]["hours"] == pytest.approx(157, rel=0.03)
    assert rows[PWSID["Brunswick County"]]["river_km"] == pytest.approx(357.4, rel=0.01)
    assert rows[PWSID["International Paper"]]["river_km"] == pytest.approx(368.4, rel=0.01)
    # Each river path starts at the outfall's own segment and ends at the utility.
    assert all(r["path"][0] == ASHEBORO and r["path"][-1] == r["pwsid"] for r in river)


def test_asheboro_with_buyers(asheboro):
    assert asheboro["systems"] == len(asheboro["rows"]) == 77
    assert asheboro["people"] == 1_322_885
    assert asheboro["systems_conservative"] == 47
    assert asheboro["people_conservative"] == 1_069_372
    assert asheboro["empty_message"] is None
    buyers = [r for r in asheboro["rows"] if r["kind"] == "buyer"]
    # Spike: 40 one sale deep, 25 two deep, 2 three deep.
    assert Counter(r["sales_deep"] for r in buyers) == {1: 40, 2: 25, 3: 2}
    rows = by_pwsid(asheboro)
    for b in buyers:
        seller = rows[b["via"]]  # every buyer hangs under a seller that is itself a row
        assert seller["sales_deep"] == b["sales_deep"] - 1
        assert b["path"][:-1] == seller["path"] and b["path"][-1] == b["pwsid"]
        assert (b["river_km"], b["hours"], b["clock"]) == (seller["river_km"], seller["hours"], seller["clock"])


def test_emergency_toggle(con):
    cl = call_list(con, ASHEBORO, include_emergency=True)
    assert cl["systems"] == 114
    assert cl["people"] == 2_319_049


def test_clock_rules(asheboro):
    rows = by_pwsid(asheboro)
    for name in ("Brunswick County", "CFPUA", "Pender County", "International Paper"):
        r = rows[PWSID[name]]
        assert r["clock"] == "refused", name
        assert r["hours"] is None, name
        assert "tidal" in r["reason"], name
        # The store's route from Asheboro turns tidal at km 327.6 (the README cites it; the spike's
        # NLDI mainstem said 329.7). The reason prints one decimal, so the match is exact to 0.05 km.
        assert float(re.search(r"from km ([\d.]+)", r["reason"]).group(1)) == pytest.approx(327.6, abs=0.05), name
    bladen = rows[PWSID["Bladen Bluffs"]]
    assert bladen["clock"] == "warning"
    assert bladen["hours"] is not None
    assert bladen["reason"] == (f"at least {bladen['hours']:.0f} hours at mean annual flow; "
                                "lock pools slow the river and NHDPlus velocity ignores them")
    assert bladen["people"] is None  # SDWIS reports 0: "not reported", never 0 people
    sanford = rows[PWSID["Sanford"]]
    assert sanford["clock"] == "ok" and sanford["reason"] is None
    # Asheboro's 4.9 km of lake reaches with no velocity are under the 5 km threshold (spec section 6
    # calls that "slight"), so every row above the pool and the tide keeps a plain clock.
    for name in ("Pilgrim's Pride", "Sanford", "Harnett Regional", "Dunn", "Fayetteville PWC"):
        assert rows[PWSID[name]]["clock"] == "ok", name


def test_reservoir_path_gets_a_warning(con):
    # South Durham WRF to Sanford is 52.4 km. 29.3 km of it are New Hope Creek, New Hope River (Jordan
    # Lake) and Haw River reaches with no NHDPlus velocity, which the hours skip.
    sanford = by_pwsid(call_list(con, SOUTH_DURHAM))[PWSID["Sanford"]]
    assert sanford["clock"] == "warning"
    m = re.fullmatch(r"at least (\d+) hours at mean annual flow; ([\d.]+) km of lake or reservoir have no NHDPlus velocity",
                     sanford["reason"])
    assert m, sanford["reason"]
    assert m.group(1) == f"{sanford['hours']:.0f}"
    assert sanford["river_km"] == pytest.approx(52.4, abs=0.05)
    assert float(m.group(2)) == pytest.approx(29.3, abs=0.05)
    assert float(m.group(2)) > MISSING_KM_WARN


def test_clock_wording():
    base = {"tidal": False, "pool": False, "hours": 2.5, "missing_km": 0.0, "tidal_from_km": 300.0}
    assert _clock(base) == ("ok", 2.5, None)
    assert MISSING_KM_WARN == 5.0
    assert _clock({**base, "missing_km": 5.0}) == ("ok", 2.5, None)  # more than 5 km, not 5 km
    assert _clock({**base, "missing_km": 6.25}) == (
        "warning", 2.5, "at least 2 hours at mean annual flow; 6.2 km of lake or reservoir have no NHDPlus velocity")
    assert _clock({**base, "pool": True, "hours": 3.5}) == (
        "warning", 3.5, "at least 4 hours at mean annual flow; lock pools slow the river and NHDPlus velocity ignores them")
    assert _clock({**base, "pool": True, "hours": 3.5, "missing_km": 6.25}) == (
        "warning", 3.5, "at least 4 hours at mean annual flow; lock pools slow the river and NHDPlus velocity "
        "ignores them, and 6.2 km of lake or reservoir have no NHDPlus velocity")
    # The tide wins over everything.
    assert _clock({**base, "tidal": True, "pool": True, "missing_km": 50.0}) == (
        "refused", None, "tidal reach from km 300.0: NHDPlus has no travel time there")


def test_store_holds_only_the_cape_fear_basin():
    # Every segment drains to the Cape Fear outlet: exactly one segment has no way out, and it holds
    # the outlet reach. Neuse, Tar, Lumber and Pee Dee reaches inside the bounding box are left out.
    graph = json.loads((WEB_DATA / "graph.json").read_text())
    rivers = json.loads((WEB_DATA / "rivers.geojson").read_text())["features"]
    has_out = {e["a"] for e in graph["rels"]["FLOWS_TO"]}
    terminal = [f["properties"] for f in rivers if f["properties"]["id"] not in has_out]
    assert len(terminal) == 1 and CAPE_FEAR_MOUTH in terminal[0]["comids"]
    assert all(s["river_km_to_mouth"] is not None for s in graph["nodes"]["Seg"])
    intakes = {i["id"]: i for i in graph["nodes"]["Intake"]}
    assert intakes["NC0392010-S01"]["comid"] is None  # Raleigh, Falls of the Neuse: in the store, unsnapped


def test_cycles_listed_once(con, asheboro):
    for cl in (asheboro, call_list(con, ASHEBORO, include_emergency=True)):
        pwsids = [r["pwsid"] for r in cl["rows"]]
        assert pwsids.count(PWSID["Dunn"]) == 1
        assert pwsids.count(PWSID["Harnett Regional"]) == 1
        assert len(pwsids) == len(set(pwsids))


def test_tidal_start_all_refused(con):
    # Every outfall that discharges into a tidal segment and still has intakes downstream.
    starts = [r["id"] for r in con.execute(
        "MATCH (o:Outfall)-[d:DISCHARGES_TO]->(:Seg) WHERE d.tidal RETURN o.id AS id ORDER BY id").fetchall()]
    lists = [call_list(con, s) for s in starts]
    with_rows = [cl for cl in lists if cl["rows"]]
    assert with_rows, "no tidal outfall with downstream intakes"
    for cl in with_rows:
        assert all(r["clock"] == "refused" and r["hours"] is None for r in cl["rows"])
        assert all("tidal" in r["reason"] for r in cl["rows"])


def test_upper_haw_outfall_north_of_36_is_in_the_store(con):
    # T.Z. Osborne WWTP (Greensboro, 36.096 N) is in the NLDI set but was cut off when the box ended at 36.0.
    o = con.execute("MATCH (o:Outfall {id: 'NC0047384001'}) RETURN o.name AS name, o.comid AS comid, o.lat AS lat").fetchone()
    assert o["name"] == "T.Z. OSBORNE WWTP" and o["lat"] > 36.0
    assert o["comid"] == 8890580
    cl = call_list(con, "NC0047384001")
    assert cl["rows"] and cl["systems"] > 0
    assert PWSID["Sanford"] in by_pwsid(cl)  # the upper Haw reaches Jordan Lake, then Sanford


def test_no_path_to_raleigh(con, asheboro):
    assert RALEIGH not in by_pwsid(asheboro)
    assert reach_check(con, ASHEBORO, RALEIGH) is None
    # The same question for a utility that is reached gives its path.
    hit = reach_check(con, ASHEBORO, PWSID["Sanford"])
    assert hit is not None and hit["path"] == by_pwsid(asheboro)[PWSID["Sanford"]]["path"]


def test_empty_message(con):
    # An outfall with no intake downstream gets no rows and the message (spec: emptyMessage).
    last = con.execute(
        "MATCH (o:Outfall)-[:DISCHARGES_TO]->(s:Seg) WHERE s.river_km_to_mouth = 0 "
        "RETURN o.id AS id ORDER BY id LIMIT 1").fetchone()["id"]
    cl = call_list(con, last)
    assert cl["rows"] == [] and cl["systems"] == 0 and cl["people"] == 0
    assert cl["empty_message"] == EMPTY_MESSAGE == "No drinking-water intakes downstream of this point"


# Pin starts (Ruling AN): a pin snaps to a reach part way along a segment and starts there.
HASKETTS = "s8869838"  # Asheboro's segment: reaches 8869838, 8869834, 8869832, then the outfall's 8869804
DEEP_RIVER = {"seg": "s8875954", "comid": 8875906}  # the pin in tests/web/snap.test.mjs


def _without_start(cl):
    return [{**r, "path": r["path"][1:]} for r in cl["rows"]]


def test_pin_on_the_outfall_reach_matches_the_outfall(con, asheboro):
    pin = call_list(con, {"seg": HASKETTS, "comid": 8869804})
    assert _without_start(pin) == _without_start(asheboro)
    assert {r["path"][0] for r in pin["rows"]} == {"pin:8869804"}
    assert {k: v for k, v in pin.items() if k != "rows"} == {k: v for k, v in asheboro.items() if k != "rows"}


def test_pin_mid_segment_counts_the_reaches_below_it(con, asheboro):
    seg = river_segments()[HASKETTS]
    assert seg["comids"][0] == 8869838 and len(seg["km"]) == len(seg["hours"]) == 4
    pin = call_list(con, {"seg": HASKETTS, "comid": 8869838})
    extra_km, extra_h = sum(seg["km"][:3]), sum(seg["hours"][:3])
    river_pin = [r for r in pin["rows"] if r["kind"] == "intake"]
    river = [r for r in asheboro["rows"] if r["kind"] == "intake"]
    assert [r["pwsid"] for r in river_pin] == [r["pwsid"] for r in river]
    for a, b in zip(river_pin, river):
        assert a["river_km"] == pytest.approx(b["river_km"] + extra_km, abs=1e-6)
        if b["clock"] != "refused":
            assert a["hours"] == pytest.approx(b["hours"] + extra_h, abs=1e-6)
    assert pin["systems"] == 77


def test_deep_river_pin(con, asheboro):
    cl = call_list(con, DEEP_RIVER)
    river = [r for r in cl["rows"] if r["kind"] == "intake"]
    assert river and {r["pwsid"] for r in river} <= {r["pwsid"] for r in asheboro["rows"] if r["kind"] == "intake"}
    assert all(r["path"][:2] == ["pin:8875906", DEEP_RIVER["seg"]] for r in river)
    sanford = by_pwsid(cl)[PWSID["Sanford"]]
    assert 0 < sanford["river_km"] < by_pwsid(asheboro)[PWSID["Sanford"]]["river_km"]


def _rows(con, name, params):
    return [dict(r) for r in con.execute(QUERIES[name], params).fetchall()]


def test_find_start_by_name_and_exact_id(con):
    by_name = _rows(con, "find_start", {"text": "asheboro"})
    assert any(r["id"] == ASHEBORO and r["kind"] == "outfall" and r["name"] == "ASHEBORO WWTP" for r in by_name)
    assert {r["kind"] for r in by_name} >= {"outfall", "utility"}
    assert all(set(r) == {"id", "kind", "name", "score", "major", "stormwater"} for r in by_name)
    # The agent auto-picks when exactly one major, non-stormwater outfall fits: Asheboro must be it.
    plants = {r["id"] for r in by_name if r["kind"] == "outfall" and r["major"] and not r["stormwater"]}
    assert plants == {ASHEBORO}
    exact = _rows(con, "find_start", {"text": ASHEBORO})
    assert exact[0]["id"] == ASHEBORO and exact[0]["kind"] == "outfall"
    assert _rows(con, "find_start", {"text": "NC0026123"})[0]["id"] == ASHEBORO  # permit id


def test_utility_by_pwsid(con):
    sanford = PWSID["Sanford"]
    (u,) = _rows(con, "utility_by_pwsid", {"pwsid": sanford})
    assert u["name"] and set(u) == {"name", "people"}
    assert _rows(con, "utility_by_pwsid", {"pwsid": "NOPE"}) == []


def test_outfall_picker(con):
    rows = _rows(con, "outfall_picker", {})
    assert set(rows[0]) == {"id", "name", "npdes_id", "comid", "lat", "lon", "major"}
    assert any(r["id"] == ASHEBORO for r in rows)
    assert sum(1 for r in rows if r["major"]) == 63  # storm mode's sources: "the basin has 63"
    stormwater = con.execute("MATCH (o:Outfall) WHERE o.stormwater RETURN count(o) AS n").fetchone()["n"]
    total = con.execute("MATCH (o:Outfall) RETURN count(o) AS n").fetchone()["n"]
    assert len(rows) == total - stormwater
    assert [(r["name"], r["id"]) for r in rows] == sorted((r["name"], r["id"]) for r in rows)


def test_seg_names(con):
    segs = _rows(con, "call_list_river", {"start_id": ASHEBORO})[0]["segs"]
    names = {r["id"]: r["name"] for r in _rows(con, "seg_names", {"ids": segs})}
    assert set(names) == set(segs) and all(names.values())


def test_intake_start_offset_matches_a_pin_on_the_intake_reach(con):
    from pipeline.queries import pin_offset
    rows = _rows(con, "intake_start", {"pwsid": "NC0343045"})  # Harnett Regional
    assert [r["seg_id"] for r in rows] == ["s8846871"]
    off = pin_offset(river_segments()["s8846871"], 8846889)
    for k in ("km", "hours", "missing_km"):
        assert rows[0][k] == pytest.approx(off[k], abs=1e-3)
    assert rows[0]["velocity_missing"] == off["velocity_missing"]
    assert _rows(con, "intake_start", {"pwsid": "NC0392010"}) == []  # Raleigh: no Cape Fear intake


# call_list_one: the whole call list in one statement (agent-context M3, WAVE0-RESULTS K3). It must
# agree with the stitched walk above, row for row, for every outfall start the tests cover.
def _one(con, start, include_emergency=False):
    return [dict(r) for r in con.execute(QUERIES["call_list_one"],
                                        {"start_id": start, "include_emergency": include_emergency, "max_sales": 3}).fetchall()]


def _tidal_starts(con):
    return [r["id"] for r in con.execute(
        "MATCH (o:Outfall)-[d:DISCHARGES_TO]->(:Seg) WHERE d.tidal RETURN o.id AS id ORDER BY id").fetchall()]


def test_call_list_one_counts_the_77(con):
    rows = _one(con, ASHEBORO)
    assert len(rows) == 77
    assert sum(r["people"] or 0 for r in rows) == 1_322_885
    assert sum(1 for r in rows if r["conservative"]) == 47
    assert sum(r["people"] or 0 for r in rows if r["conservative"]) == 1_069_372
    assert len(_one(con, ASHEBORO, True)) == 114


@pytest.mark.parametrize("start,emergency", [(ASHEBORO, False), (ASHEBORO, True), (SOUTH_DURHAM, False)])
def test_call_list_one_matches_the_stitched_walk(con, start, emergency):
    ref = call_list(con, start, emergency)
    rows = _one(con, start, emergency)
    assert [r["pwsid"] for r in rows] == [r["pwsid"] for r in ref["rows"]]
    assert len(rows) == ref["systems"]
    assert sum(r["people"] or 0 for r in rows) == ref["people"]
    cons = [r for r in rows if r["conservative"]]
    assert len(cons) == ref["systems_conservative"]
    assert sum(r["people"] or 0 for r in cons) == ref["people_conservative"]
    for r, want in zip(rows, ref["rows"]):
        for key in ("kind", "via", "sales_deep", "river_km", "people", "path"):
            assert r[key] == want[key], (r["pwsid"], key)
        assert _clock(r) == (want["clock"], want["hours"], want["reason"]), r["pwsid"]


def test_call_list_one_matches_on_every_tidal_start_and_the_empty_one(con):
    for start in _tidal_starts(con) + ["NC0066711001"]:  # Wilmington Terminal: below every intake
        ref = call_list(con, start)
        assert [r["pwsid"] for r in _one(con, start)] == [r["pwsid"] for r in ref["rows"]], start


def _one_seg(con, comid, seg_id, include_emergency=False):
    """call_list_one_seg from a pin: the offset from pin_offset, as call_list builds it for a pin."""
    off = pin_offset(river_segments()[seg_id], comid)
    params = {"start_id": f"pin:{comid}", "seg_id": seg_id, "include_emergency": include_emergency, "max_sales": 3, **off}
    return [dict(r) for r in con.execute(QUERIES["call_list_one_seg"], params).fetchall()]


@pytest.mark.parametrize("comid,seg_id,emergency", [
    (8869804, HASKETTS, False),   # the outfall's own reach
    (8869838, HASKETTS, False),   # mid segment
    (8875906, DEEP_RIVER["seg"], False),
    (8869838, HASKETTS, True),
])
def test_call_list_one_seg_matches_the_stitched_walk_from_a_pin(con, comid, seg_id, emergency):
    ref = call_list(con, {"seg": seg_id, "comid": comid}, emergency)
    rows = _one_seg(con, comid, seg_id, emergency)
    assert [r["pwsid"] for r in rows] == [r["pwsid"] for r in ref["rows"]]
    for r, want in zip(rows, ref["rows"]):
        for key in ("kind", "via", "sales_deep", "river_km", "people", "path"):
            assert r[key] == want[key], (r["pwsid"], key)
        assert _clock(r) == (want["clock"], want["hours"], want["reason"]), r["pwsid"]
    assert sum(1 for r in rows if r["conservative"]) == ref["systems_conservative"]


def test_utility_phones_for_the_77(con):
    pwsids = [r["pwsid"] for r in _one(con, ASHEBORO)]
    phones = {r["pwsid"]: r for r in _rows(con, "utility_phones", {"pwsids": pwsids})}
    assert set(phones) == set(pwsids)
    numbers = [p["phone"] for p in phones.values() if p["phone"]]
    assert len(numbers) >= 70  # K7: 77 of 77 on the committed store
    assert all(re.fullmatch(r"\(\d{3}\) \d{3}-\d{4}", n) for n in numbers)
    assert all(p["phone_ext"] is None or p["phone_ext"] == p["phone_ext"].strip() for p in phones.values())


@pytest.mark.parametrize("emergency", [False, True])
def test_reach_check_proves_every_row_of_the_one_statement(con, emergency):
    # A row click shows reach_check's path; it must be the path the list shows, for every row.
    for r in _one(con, ASHEBORO, emergency):
        hit = reach_check(con, ASHEBORO, r["pwsid"], emergency, template="reach_check_row")
        assert hit is not None, r["pwsid"]
        assert hit["path"] == r["path"], r["pwsid"]
        assert hit["river_km"] == pytest.approx(r["river_km"], abs=1e-9), r["pwsid"]


@pytest.mark.parametrize("emergency", [False, True])
def test_reach_check_has_a_path_exactly_when_the_list_has_the_row(con, emergency):
    # Every utility in the store: reach_check finds a path iff the one statement lists it, active rules included.
    listed = {r["pwsid"]: r for r in _one(con, ASHEBORO, emergency)}
    everyone = [r["pwsid"] for r in con.execute("MATCH (u:Utility) RETURN u.pwsid AS pwsid ORDER BY pwsid").fetchall()]
    for pwsid in everyone:
        hit = reach_check(con, ASHEBORO, pwsid, emergency, template="reach_check_row")
        assert (hit is not None) == (pwsid in listed), pwsid
        if hit:
            assert hit["path"] == listed[pwsid]["path"], pwsid


# Upstream from a tap (Card 1): upstream_of runs the call list backwards from a utility.
OAK_ISLAND = "NC0410020"  # Town of Oak Island, buys from Brunswick County


def _placed_outfalls(con):
    return [r["id"] for r in con.execute(
        "MATCH (o:Outfall)-[:DISCHARGES_TO]->(:Seg) WHERE NOT o.stormwater RETURN o.id AS id ORDER BY id").fetchall()]


def test_upstream_of_oak_island_is_the_call_list_flipped(con):
    # Symmetry: an outfall is upstream of Oak Island exactly when Oak Island is on that outfall's
    # call_list_one, and the km is the km on that row. Checked over every placed non-stormwater outfall.
    up = {r["id"]: r for r in _rows(con, "upstream_of", {"pwsid": OAK_ISLAND, "include_emergency": False})}
    assert ASHEBORO in up
    for oid in _placed_outfalls(con):
        row = next((r for r in _one(con, oid) if r["pwsid"] == OAK_ISLAND), None)
        assert (row is not None) == (oid in up), oid
        if row:
            assert up[oid]["river_km"] == pytest.approx(row["river_km"], abs=1e-9), oid
            assert up[oid]["sales"] == row["path"][-(row["sales_deep"] + 1):], oid


def test_upstream_of_oak_island_numbers(con):
    rows = _rows(con, "upstream_of", {"pwsid": OAK_ISLAND, "include_emergency": False})
    assert len(rows) == 609
    assert sum(1 for r in rows if r["major"]) == 46
    assert len({r["id"] for r in rows}) == len(rows)
    assert [r["river_km"] for r in rows] == sorted(r["river_km"] for r in rows)
    nearest = rows[0]
    assert (nearest["id"], nearest["river_pwsid"]) == ("NC0032913001", PWSID["Brunswick County"])
    assert nearest["river_km"] == pytest.approx(7.772, abs=1e-3)
    assert {r["river_pwsid"] for r in rows} == {PWSID["Brunswick County"]}


def test_upstream_empty_means_the_source_is_outside_this_graph(con):
    # The page says "its source is outside this basin's graph" on no rows. That holds because every
    # utility with an intake in the store has at least one outfall upstream, so a utility whose chain
    # reaches any intake gets rows.
    assert _rows(con, "upstream_of", {"pwsid": RALEIGH, "include_emergency": False}) == []
    intake_utilities = [r["pwsid"] for r in con.execute(
        "MATCH (u:Utility)-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(:Seg) RETURN DISTINCT u.pwsid AS pwsid").fetchall()]
    assert len(intake_utilities) == 24  # 23 before Harris Lake snapped at 1.0 km (wave 6)
    # Harris Nuclear Plant's intake (Thomas Creek, wave 6) has no permitted outfall upstream: its panel must not say the
    # source is outside the graph. That copy is web/app.js's (the upstream panel); the fix is sent to its owner.
    no_outfall_above = {"NC0392992"}
    for p in intake_utilities:
        assert bool(_rows(con, "upstream_of", {"pwsid": p, "include_emergency": False})) == (p not in no_outfall_above), p


def test_upstream_count_is_upstream_of_without_paths(con):
    # upstream_count (the page's count line, run on row open) must equal the row count and the major count of
    # upstream_of for every utility, with and without emergency links. No path variable: that is the speed.
    assert _rows(con, "upstream_count", {"pwsid": OAK_ISLAND, "include_emergency": False}) == [{"outfalls": 609, "major": 46}]
    assert "p =" not in QUERIES["upstream_count"] and "ANY SHORTEST" in QUERIES["upstream_count"]
    utilities = [r["pwsid"] for r in con.execute("MATCH (u:Utility) RETURN u.pwsid AS pwsid ORDER BY pwsid").fetchall()]
    for p in utilities:
        for emergency in (False, True):
            params = {"pwsid": p, "include_emergency": emergency}
            (count,) = _rows(con, "upstream_count", params)
            rows = _rows(con, "upstream_of", params)
            assert (count["outfalls"], count["major"] or 0) == (len(rows), sum(1 for r in rows if r["major"])), (p, emergency)


# Storm mode (Card 5): call_list_many takes many outfalls at once.
def _many(con, ids, include_emergency=False):
    return [dict(r) for r in con.execute(QUERIES["call_list_many"], {"ids": ids, "include_emergency": include_emergency, "max_sales": 3}).fetchall()]


@pytest.mark.parametrize("emergency", [False, True])
def test_call_list_many_with_one_source_is_call_list_one(con, emergency):
    one, many = _one(con, ASHEBORO, emergency), _many(con, [ASHEBORO], emergency)
    assert len(many) == len(one) == (114 if emergency else 77)
    for a, b in zip(many, one):
        assert {k: a[k] for k in b} == b, b["pwsid"]
        assert (a["source"], a["sources"]) == (ASHEBORO, 1)
    if not emergency:
        assert sum(r["people"] or 0 for r in many) == 1_322_885


def test_call_list_many_keeps_the_nearest_source_per_system(con):
    a, b = {r["pwsid"]: r for r in _one(con, ASHEBORO)}, {r["pwsid"]: r for r in _one(con, SOUTH_DURHAM)}
    many = {r["pwsid"]: r for r in _many(con, [ASHEBORO, SOUTH_DURHAM])}
    river = [r for r in many.values() if r["kind"] == "intake"]
    assert {r["pwsid"] for r in river} == {p for p, r in {**a, **b}.items() if r["kind"] == "intake"}
    for r in river:
        runs = {s: x[r["pwsid"]] for s, x in ((ASHEBORO, a), (SOUTH_DURHAM, b)) if r["pwsid"] in x and x[r["pwsid"]]["kind"] == "intake"}
        best = min(runs, key=lambda s: (runs[s]["river_km"], s))
        assert r["river_km"] == pytest.approx(runs[best]["river_km"], abs=1e-9), r["pwsid"]
        assert r["source"] == best and r["path"][0] == best and r["sources"] == len(runs), r["pwsid"]
    assert sum(1 for r in river if r["sources"] == 2) > 0, "the two sources share river systems"
    for r in many.values():  # a buyer arrives with the source of the river system it hangs under
        if r["kind"] == "buyer":
            assert r["source"] == r["path"][0]


# Close an intake (B3, the-field M3). Sanford's intake NC0353010-S01 is the case K9 checked by hand.
SANFORD = PWSID["Sanford"]
SANFORD_STRANDED = {"NC0319025", "NC0353015", "NC0353101", "NC4019010"}  # Goldston-Gulf, Broadway, Carolina Trace, Chatham Co-Asbury


def _writable_copy(tmp_path) -> Path:
    work = tmp_path / "work.rl"  # a copy: the shipped store is never written
    shutil.copy(STORE, work)
    return work


def test_stranded_buyers_of_sanford_are_the_direct_four(con):
    rows = _rows(con, "stranded_buyers", {"closed": [SANFORD], "use_flags": False})
    assert {r["pwsid"] for r in rows} == SANFORD_STRANDED
    assert all(r["depth"] == 1 and r["sellers"] == [SANFORD] for r in rows)
    assert sum(r["people"] for r in rows) == 1187 + 1783 + 4516 + 1540


def test_nothing_is_stranded_without_a_closure(con):
    assert _rows(con, "stranded_buyers", {"closed": [], "use_flags": True}) == []


def test_closing_on_a_copy_matches_the_read_and_undo_restores_it(tmp_path):
    c = relate.connect(str(_writable_copy(tmp_path)))
    try:
        before = _one(c, ASHEBORO)
        assert _rows(c, "set_intake_closed", {"pwsid": SANFORD, "closed": True}) == [{"intake": "NC0353010-S01", "closed": True}]
        assert {r["pwsid"] for r in _rows(c, "stranded_buyers", {"closed": [], "use_flags": True})} == SANFORD_STRANDED
        assert _one(c, ASHEBORO) == before  # the call list never reads the flag
        # The agent's read ignores the page's flags: an open what-if must not leak into its answer.
        assert _rows(c, "stranded_buyers", {"closed": [], "use_flags": False}) == []
        _rows(c, "set_intake_closed", {"pwsid": SANFORD, "closed": False})
        assert _rows(c, "stranded_buyers", {"closed": [], "use_flags": True}) == []
    finally:
        c.close()


def test_buyers_of_stranded_buyers_count_up_to_three_sales_deep(tmp_path):
    c = relate.connect(str(_writable_copy(tmp_path)))
    try:
        free = [r["pwsid"] for r in c.execute(
            "MATCH (u:Utility) WHERE u.active AND NOT (u)-[:OPERATES]->(:Intake) "
            "AND NOT (u)-[:BUYS_FROM {availability: 'P'}]->(:Utility) "
            "AND NOT (:Utility)-[:BUYS_FROM {availability: 'P'}]->(u) "
            "RETURN u.pwsid AS pwsid ORDER BY pwsid").fetchall()][:3]
        assert len(free) == 3
        a, b, d = free
        # a buys permanently only from Goldston-Gulf (stranded), b only from a, d only from b.
        for buyer, seller in [(a, "NC0319025"), (b, a), (d, b)]:
            c.execute("MATCH (x:Utility {pwsid: $x}), (g:Utility {pwsid: $g}) "
                      "CREATE (x)-[:BUYS_FROM {availability: 'P'}]->(g)", {"x": buyer, "g": seller}).fetchall()
        _rows(c, "set_intake_closed", {"pwsid": SANFORD, "closed": True})
        depth = {r["pwsid"]: r["depth"] for r in _rows(c, "stranded_buyers", {"closed": [], "use_flags": True})}
        assert {k: v for k, v in depth.items() if k not in free} == {p: 1 for p in SANFORD_STRANDED}
        assert depth[a] == 2 and depth[b] == 3
        assert d not in depth  # four sales deep is outside {1,3}
    finally:
        c.close()


def test_a_buyer_with_its_own_intake_is_never_stranded(tmp_path):
    c = relate.connect(str(_writable_copy(tmp_path)))
    try:
        # Chatham Co-North has an intake of its own. Give it a permanent link to Sanford as well.
        c.execute("MATCH (x:Utility {pwsid: 'NC0319126'}), (g:Utility {pwsid: $g}) "
                  "CREATE (x)-[:BUYS_FROM {availability: 'P'}]->(g)", {"g": SANFORD}).fetchall()
        _rows(c, "set_intake_closed", {"pwsid": SANFORD, "closed": True})
        assert {r["pwsid"] for r in _rows(c, "stranded_buyers", {"closed": [], "use_flags": True})} == SANFORD_STRANDED
    finally:
        c.close()


def test_the_write_templates_stay_out_of_the_agent_prompt():
    prompt = (Path(__file__).resolve().parent.parent.parent / "agent" / "prompt.md").read_text()
    assert QUERIES["set_intake_closed"] not in prompt and "SET i.closed" not in prompt


@pytest.mark.parametrize("emergency", [False, True])
def test_call_list_many_starts_at_the_intakes_and_returns_the_same_rows(con, emergency):
    # Storm mode starts its MATCH at the intakes, not at a scan of every segment per outfall. The rows must be
    # the ones the segment-first statement returns, for every major outfall at once.
    first = "MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)\n"
    intake_first = "MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)\nMATCH (u:Utility)-[:OPERATES]->(i)\n"
    assert QUERIES["call_list_many"].count(intake_first) == 1 and first not in QUERIES["call_list_many"]
    old = QUERIES["call_list_many"].replace(intake_first, first)
    majors = [r["id"] for r in con.execute("MATCH (o:Outfall) WHERE NOT o.stormwater AND o.major RETURN o.id AS id ORDER BY id").fetchall()]
    params = {"ids": majors, "include_emergency": emergency, "max_sales": 3}
    new_rows = [dict(r) for r in con.execute(QUERIES["call_list_many"], params).fetchall()]
    old_rows = [dict(r) for r in con.execute(old, params).fetchall()]
    assert new_rows and new_rows == old_rows
