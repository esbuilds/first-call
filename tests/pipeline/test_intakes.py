import pytest
from test_nhd import CAPE_FEAR_BBOX
from test_segments import INTAKES

from pipeline.fetch import fetch_flowlines, fetch_intakes
from pipeline.intakes import load_intakes, snap_intakes
from pipeline.nhd import load_reaches

# Intake ids ("PWSID-Facility_ID" in the NC DEQ layer) of the ten notice systems.
# Fayetteville also has Glenville Lake (S02) and CFPUA a second Kings Bluff row (LCF);
# the ones below are the Cape Fear River intakes.
NOTICE = {
    "Pilgrim's Pride": "NC0353130-S01",  # Pilgrim's Pride Water System
    "Sanford": "NC0353010-S01",  # City of Sanford
    "Harnett Regional": "NC0343045-S01",  # Harnett Regional Water
    "Dunn": "NC0343010-S01",  # City of Dunn
    "Fayetteville PWC": "NC0326010-S01",  # Fayetteville PWC
    "Bladen Bluffs": "NC5009012-S01",  # Bladen Bluffs Water System
    "Brunswick County": "NC0410045-S01",
    "CFPUA": "NC0465010-KB1",  # Cape Fear Public Utility Authority
    "Pender County": "NC7071011-S02",
    "International Paper": "NC0424820-S01",  # International Paper Co.
}
RAMSEUR = "NC0276020-001"  # Sandy Creek Reservoir, 1.06 km from the Deep River


@pytest.fixture(scope="module")
def intakes():
    return load_intakes(fetch_intakes())


@pytest.fixture(scope="module")
def reaches():
    return load_reaches(fetch_flowlines(CAPE_FEAR_BBOX))


def test_intake_count_and_ids(intakes):
    assert len(intakes) == 185
    assert len({i["id"] for i in intakes}) == 185
    assert all(i["pwsid"] == "".join(i["pwsid"].split()) and i["pwsid"].startswith("NC") for i in intakes)


def test_asheboro_ten_snap(intakes, reaches):
    snapped = snap_intakes(intakes, reaches)
    assert {name: snapped[iid] for name, iid in NOTICE.items()} == INTAKES
    # Ramseur draws from Sandy Creek Reservoir, a tributary 1.06 km from the Deep River:
    # it snaps to Sandy Creek, never to a Deep River comid.
    assert reaches[snapped[RAMSEUR]]["gnis_name"] == "Sandy Creek"
    assert snapped[NOTICE["Brunswick County"]] == snapped[NOTICE["CFPUA"]] == snapped[NOTICE["Pender County"]] == 8834930
    # nothing outside the Cape Fear coverage is invented: each snapped comid is a real reach
    assert set(snapped.values()) <= set(reaches)
