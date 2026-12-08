"""SDWIS utilities and the seller-to-buyer chain, from the NC rows of the SDWA bulk files.

Utility: {pwsid, name, population, active, cws, phone, phone_ext}. population is None when SDWIS
reports 0 (Bladen Bluffs does). active is PWS_ACTIVITY_CODE == "A"; cws is PWS_TYPE_CODE == "CWS"
(community water system). phone is PHONE_NUMBER as "(919) 777-1800" when it has exactly 10
digits, else None; phone_ext is PHONE_EXT_NUMBER stripped, or None. These are SDWIS administrative
contacts, not duty lines, and many systems share one operator's number.
Sale: {buyer, seller, availability}. A sale is a facility row of type CC (consecutive
connection) with a SELLER_PWSID, where the facility row is active and the buyer is an active
utility. Rows are deduplicated per (seller, buyer) pair; availability is the best one on any
row, permanent (P) over emergency (E) over seasonal (S) over other (O). With cws_only (the
default) the buyer must also be a community water system, which gives 864 edges; without it
879 (active buyers of any type), 452 P / 424 E / 3 S.
"""
from __future__ import annotations
import csv
import re
from pathlib import Path
from typing import TypedDict


class Utility(TypedDict):
    pwsid: str
    name: str
    population: int | None
    active: bool
    cws: bool
    phone: str | None
    phone_ext: str | None


class Sale(TypedDict):
    buyer: str
    seller: str
    availability: str


def _phone(raw: str | None) -> str | None:
    """PHONE_NUMBER as (919) 777-1800, or None unless it holds exactly ten digits."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) != 10:
        return None
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"


def _ext(raw: str | None) -> str | None:
    return (raw or "").strip() or None


def load_utilities(pws_csv: Path) -> dict[str, Utility]:
    with Path(pws_csv).open(newline="", encoding="utf-8") as f:
        return {
            r["PWSID"]: {
                "pwsid": r["PWSID"],
                "name": r["PWS_NAME"].replace("`", "'"),  # SDWIS spells apostrophes as backticks
                "population": int(r["POPULATION_SERVED_COUNT"] or 0) or None,
                "active": r["PWS_ACTIVITY_CODE"] == "A",
                "cws": r["PWS_TYPE_CODE"] == "CWS",
                "phone": _phone(r["PHONE_NUMBER"]),
                "phone_ext": _ext(r["PHONE_EXT_NUMBER"]),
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


# Facility types that are a system's own source: well, intake, spring. CC (consecutive connection) is a purchase.
OWN_SOURCE_TYPES = {"WL", "IN", "SP"}


def source_tags(pws_csv: Path, fac_csv: Path) -> dict[str, dict]:
    """{pwsid: {"own_source", "primary_source"}} for every system in the SDWA files.

    own_source: the system has a source of its own that is active and permanent, a facility row with
    IS_SOURCE_IND "Y", FACILITY_ACTIVITY_CODE "A", AVAILABILITY_CODE "P" and FACILITY_TYPE_CODE in
    OWN_SOURCE_TYPES. A buyer without one buys all its water. primary_source: PRIMARY_SOURCE_CODE as
    SDWIS gives it (SW, GW, GU; SWP, GWP, GUP when the primary source is purchased), or None when blank.
    A purchased primary source does not mean no own source: some SWP systems run permanent wells too.
    """
    own = set()
    with Path(fac_csv).open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if (r["IS_SOURCE_IND"] == "Y" and r["FACILITY_ACTIVITY_CODE"] == "A" and r["AVAILABILITY_CODE"] == "P"
                    and r["FACILITY_TYPE_CODE"] in OWN_SOURCE_TYPES):
                own.add(r["PWSID"])
    with Path(pws_csv).open(newline="", encoding="utf-8") as f:
        return {r["PWSID"]: {"own_source": r["PWSID"] in own, "primary_source": r["PRIMARY_SOURCE_CODE"] or None}
                for r in csv.DictReader(f)}
