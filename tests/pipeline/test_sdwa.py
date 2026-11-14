from collections import Counter

import pytest

from pipeline.fetch import fetch_sdwa_nc
from pipeline.sdwa import load_sales, load_utilities


@pytest.fixture(scope="module")
def sdwa():
    pws_csv, fac_csv = fetch_sdwa_nc()
    utilities = load_utilities(pws_csv)
    return utilities, fac_csv


def test_sales_counts(sdwa):
    utilities, fac_csv = sdwa
    cws = load_sales(fac_csv, utilities)
    assert len({(s["seller"], s["buyer"]) for s in cws}) == len(cws) == 864
    assert all(utilities[s["buyer"]]["active"] and utilities[s["buyer"]]["cws"] for s in cws)
    everyone = load_sales(fac_csv, utilities, cws_only=False)
    assert len(everyone) == 879
    assert Counter(s["availability"] for s in everyone) == {"P": 452, "E": 424, "S": 3}


def test_bladen_population_not_reported(sdwa):
    utilities, _ = sdwa
    bladen = utilities["NC5009012"]
    assert bladen["name"] == "BLADEN BLUFFS WATER SYSTEM"
    assert bladen["population"] is None
    assert bladen["active"] is True
    assert utilities["NC0353010"]["population"] == 48350  # Sanford


def test_backtick_apostrophes_normalized(sdwa):
    utilities, _ = sdwa
    assert utilities["NC0353130"]["name"] == "PILGRIM'S PRIDE WATER SYSTEM"
    assert not any("`" in u["name"] for u in utilities.values())
