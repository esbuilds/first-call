from __future__ import annotations
import pytest
from test_nhd import CAPE_FEAR_BBOX

from pipeline.fetch import fetch_flowlines, fetch_icis_nc, fetch_nldi_npdes
from pipeline.nhd import load_reaches
from pipeline.permits import default_picker, is_stormwater, load_outfalls

CAPE_FEAR_MOUTH = 8832748  # outlet comid; NLDI UT from here returns the whole basin


@pytest.fixture(scope="module")
def outfalls():
    permits, facilities = fetch_icis_nc()
    return load_outfalls(fetch_nldi_npdes(CAPE_FEAR_MOUTH), permits, facilities)


def test_asheboro_outfall_comid(outfalls):
    reaches = load_reaches(fetch_flowlines(CAPE_FEAR_BBOX))
    o = next(o for o in outfalls if o["id"] == "NC0026123001")
    assert o["npdes_id"] == "NC0026123"
    assert o["comid"] == 8869804
    assert o["comid"] in reaches
    assert o["name"] == "ASHEBORO WWTP"
    assert o["permit_type"] == "NPD"
    assert not o["stormwater"]
    assert o in default_picker(outfalls)


def test_stormwater_flag(outfalls):
    storm = [o for o in outfalls if o["stormwater"]]
    assert storm
    assert any(o["npdes_id"].startswith("NCG08") for o in storm)  # industrial stormwater
    picked = default_picker(outfalls)
    assert not any(o["stormwater"] for o in picked)
    assert len(picked) == len(outfalls) - len(storm)


def test_stormwater_prefixes_synthetic():
    def mk(i):
        return {"stormwater": is_stormwater(i)}
    assert mk("NCC200123")["stormwater"]  # construction coverage
    assert mk("NCS000046")["stormwater"]  # individual stormwater
    assert mk("NCG080301")["stormwater"]  # industrial stormwater family
    assert not mk("NCG550123")["stormwater"]  # single-family domestic wastewater
    assert not mk("NCG510094")["stormwater"]  # groundwater remediation
    assert not mk("NC0026123")["stormwater"]  # individual wastewater permit


def test_major_uin_and_latest_version(outfalls, tmp_path):
    o = next(o for o in outfalls if o["id"] == "NC0026123001")
    assert o["major"] and o["facility_uin"] == "110000570944"
    permits = tmp_path / "p.csv"
    permits.write_text(
        "EXTERNAL_PERMIT_NMBR,VERSION_NMBR,EFFECTIVE_DATE,PERMIT_TYPE_CODE,MAJOR_MINOR_STATUS_FLAG,PERMIT_NAME\n"
        "NC0000001,3,01/01/2010,NPD,N,old\nNC0000001,0,01/01/2024,NPD,M,new\n")
    fac = tmp_path / "f.csv"
    fac.write_text("NPDES_ID,FACILITY_NAME,FACILITY_UIN\n")
    geo = tmp_path / "g.geojson"
    geo.write_text('{"features":[{"geometry":{"coordinates":[-79,35]},"properties":{"identifier":"NC0000001001","comid":1}}]}')
    (r,) = load_outfalls(geo, permits, fac)
    assert r["name"] == "new" and r["major"]


def test_mixed_family_stays_unflagged():
    assert not is_stormwater("NCG140123")  # Ready Mix Concrete Stormwater/Wastewater
    assert not is_stormwater("NCG240123")  # Compost Stormwater/Wastewater
    assert is_stormwater("NCG250123")  # construction SW
