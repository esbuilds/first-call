"""B2, the Elk River 2014 replay: fetch caches (no network in these tests) and the corridor walk."""
from __future__ import annotations
import json
from collections import defaultdict

import pytest

from pipeline import fetch, replay
from pipeline.intakes import snap_intakes
from pipeline.nhd import downstream_edges, load_reaches


class _Response:
    def __init__(self, data: bytes):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.data


@pytest.fixture
def raw(tmp_path, monkeypatch):
    """The fetch cache in a temp dir, and a recorder for every urlopen call (no network)."""
    monkeypatch.setattr(fetch, "RAW_DIR", tmp_path)
    calls = []
    body = {"data": json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature"}]}).encode()}

    def fake_urlopen(req, timeout=None):
        calls.append(req.full_url)
        return _Response(body["data"])

    monkeypatch.setattr(fetch.urllib.request, "urlopen", fake_urlopen)
    return tmp_path, calls, body


def test_nldi_downstream_is_cached_by_comid_and_distance(raw):
    tmp, calls, _ = raw
    p = fetch.fetch_nldi_downstream(19325143, 1400)
    assert p == tmp / "nldi_dm_19325143_1400km.geojson"
    assert calls == ["https://api.water.usgs.gov/nldi/linked-data/comid/19325143/navigation/DM/flowlines?distance=1400"]
    assert fetch.fetch_nldi_downstream(19325143, 1400) == p
    assert len(calls) == 1


def test_nhdplus_attrs_query_by_sorted_comids_and_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RAW_DIR", tmp_path)
    queries = []

    def fake_query(params, service=fetch.SERVICE):
        queries.append((params, service))
        ids = params["where"].split("(")[1].rstrip(")").split(",")
        return {"features": [{"type": "Feature", "properties": {"COMID": int(i)}, "geometry": None} for i in ids]}

    monkeypatch.setattr(fetch, "_query", fake_query)
    p = fetch.fetch_nhdplus_attrs([30, 10, 20, 10])
    assert p.parent == tmp_path and p.suffix == ".geojson"
    assert [f["properties"]["COMID"] for f in json.loads(p.read_text())["features"]] == [10, 20, 30]
    assert queries[0][0]["outFields"] == fetch.FIELDS and queries[0][1] == fetch.SERVICE
    assert fetch.fetch_nhdplus_attrs([10, 20, 30]) == p
    assert len(queries) == 1


def test_kentucky_intakes_page_until_empty_and_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RAW_DIR", tmp_path)
    pages = [{"features": [{"type": "Feature", "properties": {"PWSID": "0560258"}},
                           {"type": "Feature", "properties": {"PWSID": "0100011"}}]},
             {"features": []}]
    services = []

    def fake_query(params, service=fetch.SERVICE):
        services.append(service)
        return pages.pop(0)

    monkeypatch.setattr(fetch, "_query", fake_query)
    p = fetch.fetch_kentucky_intakes()
    assert p == tmp_path / "ky_surface_intakes.geojson"
    assert len(json.loads(p.read_text())["features"]) == 2
    assert services == [fetch.KY_INTAKES_SERVICE, fetch.KY_INTAKES_SERVICE]
    assert fetch.fetch_kentucky_intakes() == p
    assert len(services) == 2


# --- the Elk River corridor, walked in Relate -------------------------------------------------


@pytest.fixture(scope="module")
def elk():
    """The Relate walk from the Freedom Industries reach, built from the cached sources."""
    return replay.run()


def _row(rows, pwsid):
    return next(r for r in rows if r["pwsid"] == pwsid)


def test_louisville_water_is_at_river_km_626_7(elk):
    assert abs(_row(elk, "KY0560258")["river_km"] - 626.7) <= 1.0


def test_first_kentucky_system_is_ashland(elk):
    assert elk[0]["pwsid"] == "KY0100011"


def test_walk_is_monotone_in_km(elk):
    kms = [r["river_km"] for r in elk]
    hours = [r["hours"] for r in elk]
    assert kms == sorted(kms) and kms[0] > 0
    assert all(h is not None for h in hours)
    assert hours == sorted(hours)


def test_relate_walk_matches_the_reach_walk(elk):
    """Oracle: walk the reach chain in Python and snap the same way; km per system must agree."""
    start = replay.ELK_START
    reaches = load_reaches(fetch.fetch_nhdplus_attrs(
        [f["properties"]["nhdplus_comid"] for f in json.loads(
            fetch.fetch_nldi_downstream(start, replay.ELK_DISTANCE_KM).read_text())["features"]]))
    nxt = defaultdict(list)
    for a, b in downstream_edges(reaches):
        nxt[a].append(b)
    order, cur, seen = [], start, set()
    while cur is not None and cur not in seen:
        seen.add(cur)
        order.append(cur)
        cands = [b for b in nxt[cur] if b in reaches and b not in seen]
        cur = min(cands) if cands else None
    km, total = {}, 0.0
    for c in order:
        total += reaches[c]["length_km"]
        km[c] = total
    intakes = replay.load_ky_intakes(fetch.fetch_kentucky_intakes())
    snapped = snap_intakes(intakes, {c: reaches[c] for c in order}, tol_km=replay.SNAP_KM, lake_tol_km=replay.SNAP_KM)
    oracle = {}
    for i in intakes:
        if i["id"] in snapped:
            p, c = i["pwsid"], snapped[i["id"]]
            oracle[p] = min(oracle.get(p, km[c]), km[c])
    assert set(oracle) == {r["pwsid"] for r in elk}
    for r in elk:
        assert abs(r["river_km"] - oracle[r["pwsid"]]) < 0.01


def test_kentucky_intake_layer_maps_to_the_intake_shape():
    feat = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-85.7, 38.2]},
            "properties": {"PWSID": "0560258", "WWID": " 1234 ", "Facility": "Louisville Water Co. "}}
    out = replay.load_ky_intakes_from_features([feat])
    assert out == [{"id": "KY0560258-1234", "name": "Louisville Water Co.", "pwsid": "KY0560258",
                    "lat": 38.2, "lon": -85.7, "availability": "Permanent"}]
