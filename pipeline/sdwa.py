"""SDWIS utilities and the seller-to-buyer chain, from the NC rows of the SDWA bulk files.

Utility: {pwsid, name, population, active, cws}. population is None when SDWIS reports 0
(Bladen Bluffs does). active is PWS_ACTIVITY_CODE == "A"; cws is PWS_TYPE_CODE == "CWS"
(community water system).
Sale: {buyer, seller, availability}. A sale is a facility row of type CC (consecutive
connection) with a SELLER_PWSID, where the facility row is active and the buyer is an active
utility. Rows are deduplicated per (seller, buyer) pair; availability is the best one on any
row, permanent (P) over emergency (E) over seasonal (S) over other (O). With cws_only (the
default) the buyer must also be a community water system, which gives 864 edges; without it
879 (active buyers of any type), 452 P / 424 E / 3 S.
"""
import csv
from pathlib import Path
from typing import TypedDict


class Utility(TypedDict):
    pwsid: str
    name: str
    population: int | None
    active: bool
    cws: bool


class Sale(TypedDict):
    buyer: str
    seller: str
    availability: str


def load_utilities(pws_csv: Path) -> dict[str, Utility]:
    with Path(pws_csv).open(newline="", encoding="utf-8") as f:
        return {
            r["PWSID"]: {
                "pwsid": r["PWSID"],
                "name": r["PWS_NAME"].replace("`", "'"),  # SDWIS spells apostrophes as backticks
                "population": int(r["POPULATION_SERVED_COUNT"] or 0) or None,
                "active": r["PWS_ACTIVITY_CODE"] == "A",
                "cws": r["PWS_TYPE_CODE"] == "CWS",
            }
            for r in csv.DictReader(f)
        }


def load_sales(fac_csv: Path, utilities: dict[str, Utility], cws_only: bool = True) -> list[Sale]:
    rank = "PESO"
    best: dict[tuple[str, str], str] = {}
    with Path(fac_csv).open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            buyer = utilities.get(r["PWSID"])
            if (r["FACILITY_TYPE_CODE"] != "CC" or not r["SELLER_PWSID"] or r["FACILITY_ACTIVITY_CODE"] != "A"
                    or not buyer or not buyer["active"] or (cws_only and not buyer["cws"])):
                continue
            key, a = (r["SELLER_PWSID"], r["PWSID"]), r["AVAILABILITY_CODE"]
            if key not in best or rank.find(a) < rank.find(best[key]):
                best[key] = a
    return [{"buyer": b, "seller": s, "availability": a} for (s, b), a in best.items()]
