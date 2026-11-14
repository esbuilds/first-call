"""The hero query against the built store (run `make store` first).

Contract numbers are the spike's (spec section 3). The ten notice PWSIDs come from the
intake ids in test_intakes.NOTICE ("PWSID-Facility_ID").
"""
import json
import re
from collections import Counter

import pytest
import relate
from test_intakes import NOTICE

from pipeline.build_store import STORE
from pipeline.build_store import CAPE_FEAR_MOUTH, WEB_DATA
from pipeline.queries import EMPTY_MESSAGE, MISSING_KM_WARN, QUERIES, _clock, call_list, reach_check, river_segments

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
    assert set(rows[0]) == {"id", "name", "npdes_id", "comid", "lat", "lon"}
    assert any(r["id"] == ASHEBORO for r in rows)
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
