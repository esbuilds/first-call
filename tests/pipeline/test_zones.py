"""The call-list zones: one statement from every reach (QUERIES["call_zones"]) colors the river by the list
an outfall on that reach gets from call_list_one.

The gate is set equality, not counts: for every placed non-stormwater outfall that reaches an intake,
the pwsids in its reach's zone are exactly the pwsids call_list_one returns for that outfall. The pins
are the numbers the page and the report state. web/data/zones.json is generated (make store) and must
match a rebuild from the store byte for byte.
"""
from __future__ import annotations
import json

import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES
from pipeline.sweep import ZONES, zone_rows, zones_text


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="module")
def zones(con):
    return zone_rows(con)


@pytest.fixture(scope="module")
def reach_zone(zones):
    """Seg id -> index of its zone in zones (every reach with a system downstream is in exactly one)."""
    out = {}
    for i, z in enumerate(zones):
        for s in z["reaches"]:
            assert s not in out, f"{s} is in two zones"
            out[s] = i
    return out


@pytest.fixture(scope="module")
def river_outfalls(con):
    """Placed non-stormwater outfalls that reach an intake, with the reach they discharge to."""
    rows = con.execute(
        "MATCH (o:Outfall)-[:DISCHARGES_TO]->(s:Seg) WHERE NOT o.stormwater RETURN o.id AS id, s.id AS seg").fetchall()
    reach = {r["id"] for r in con.execute(QUERIES["sweep_all"]).fetchall() if r["river"] > 0}
    return [(r["id"], r["seg"]) for r in rows if r["id"] in reach]


def test_gate_zone_systems_equal_call_list_one_for_every_river_outfall(con, zones, reach_zone, river_outfalls):
    assert len(river_outfalls) == 610
    bad = []
    for oid, seg in river_outfalls:
        zone = reach_zone.get(seg)
        got = set(zones[zone]["systems"]) if zone is not None else set()
        want = {r["pwsid"] for r in con.execute(
            QUERIES["call_list_one"], {"start_id": oid, "include_emergency": False, "max_sales": 3}).fetchall()}
        if got != want:
            bad.append((oid, sorted(want - got)[:3], sorted(got - want)[:3]))
    assert not bad, f"{len(bad)} outfalls differ, first {bad[:5]}"


def test_pins_twenty_one_lists_and_4045_reaches(zones):
    assert len(zones) == 21  # 20 before Harris Lake's Thomas Creek reach became its own zone (wave 6)
    assert sum(z["n_reaches"] for z in zones) == 4045


def test_pins_asheboro_zone(con, zones, reach_zone):
    seg = con.execute(
        "MATCH (o:Outfall {id: 'NC0026123001'})-[:DISCHARGES_TO]->(s:Seg) RETURN s.id AS id").fetchone()["id"]
    z = zones[reach_zone[seg]]
    assert z["n_systems"] == 77 and z["n_reaches"] == 757 and z["people"] == 1_322_885
    ash = [oid for oid, s in [(r["id"], r["seg"]) for r in con.execute(
        "MATCH (o:Outfall)-[:DISCHARGES_TO]->(s:Seg) WHERE NOT o.stormwater RETURN o.id AS id, s.id AS seg").fetchall()]
        if reach_zone.get(s) == reach_zone[seg]]
    assert len(ash) == 47


def test_zone_sizes_are_the_lists_sizes(zones):
    for z in zones:
        assert z["n_systems"] == len(z["systems"])
        assert z["n_reaches"] == len(z["reaches"])
        assert z["systems"] == sorted(z["systems"])


def test_shipped_zones_match_a_rebuild_from_the_store(con):
    assert ZONES.read_text() == zones_text(con), "web/data/zones.json is stale: run make store"


def test_zones_json_is_tied_to_the_shipped_graph(con):
    # The page draws zones over graph.json; make demo refuses a zones.json built from another graph.
    import hashlib
    graph = hashlib.sha256((ZONES.parent / "graph.json").read_bytes()).hexdigest()
    sweep = json.loads((ZONES.parent / "sweep.json").read_text())
    assert json.loads(ZONES.read_text())["graph_sha256"] == graph == sweep["graph_sha256"]
