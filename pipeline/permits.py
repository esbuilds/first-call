"""NC wastewater outfalls tied to NHDPlus V2 comids.

Outfall: {id, npdes_id, name, comid, permit_type, major, facility_uin, stormwater, status, terminated, lat, lon}.

Source of the comid is the USGS NLDI `npdes` feature set (see docs/decisions/outfalls.md
for why ECHO's NPDES_CATCHMENTS.csv is not used). load_outfalls reads the GeoJSON that
fetch_nldi_npdes returns for an upstream-tributary walk from a basin outlet, so it covers
the basin above that outlet, not all of NC. Names and permit types come from the NC rows
of ECHO's ICIS_PERMITS.csv and ICIS_FACILITIES.csv.

id is the NLDI identifier: permit number plus 3-digit outfall (NC0026123001), or the bare
permit number (NCG080301) for general-permit coverages, which NLDI carries without an
outfall suffix. npdes_id is the first 9 characters. name is ICIS FACILITY_NAME, falling back
to PERMIT_NAME, then to the id. permit_type is ICIS PERMIT_TYPE_CODE (NPD individual, GPC
general permit coverage, APR, UFT, NGP) or None when the permit is not in ICIS.

Every NLDI feature has a comid, so none are dropped here. Task 6 keeps only outfalls whose
comid is in the loaded reaches when it links DISCHARGES_TO; the picker needs the same filter.

status is ICIS PERMIT_STATUS_CODE: EFF effective, ADC administratively continued, EXP expired, TRM
terminated (also NON not needed, PND pending, RET retired), per ECHO's ICIS-NPDES data element dictionary,
or None when blank or the permit is not in ICIS. terminated is the year of TERMINATION_DATE ("the date the
permit was terminated") when status is TRM, else None. A terminated permit stays in every count; the page
only tags it.

major is ICIS MAJOR_MINOR_STATUS_FLAG == "M". facility_uin is ICIS FACILITY_UIN (ICIS has no
FRS id column; Task 6's Facility node keys on it).

Several ICIS rows can exist per permit (versions). The row with the latest EFFECTIVE_DATE
wins, ties broken by the higher VERSION_NMBR. VERSION_NMBR alone is not used: in the NGP
master rows version 0 is the newest (effective 2024 and later) and 8 is from 2019.

Stormwater rule: npdes_id starts with NCC (construction coverages), NCS (individual
stormwater) or an NCGxx family in STORMWATER_FAMILIES. The families are the NC general
permits whose NGP master permit title in ICIS contains "Stormwater" (or is the construction
"SW" title, NCG25) and does not contain "Wastewater". Mixed families (NCG14 and NCG24,
"Stormwater/Wastewater") stay in the picker so real wastewater dischargers are not hidden.
The decision per family is in docs/decisions/outfalls.md. Blank-title families (NCG22,
NCG54) and the MS4 title (NCG23) are not flagged.
"""
from __future__ import annotations
import csv
import json
from pathlib import Path
from typing import TypedDict

STORMWATER_FAMILIES = tuple(f"NCG{n:02d}" for n in (
    1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 25))
STORMWATER_PREFIXES = ("NCC", "NCS") + STORMWATER_FAMILIES


class Outfall(TypedDict):
    id: str
    npdes_id: str
    name: str
    comid: int
    permit_type: str | None
    major: bool
    facility_uin: str | None
    stormwater: bool
    status: str | None
    terminated: int | None
    lat: float
    lon: float


def is_stormwater(npdes_id: str) -> bool:
    return npdes_id.startswith(STORMWATER_PREFIXES)


def _date(r: dict) -> tuple:
    m, d, y = (r["EFFECTIVE_DATE"] or "0/0/0").split("/")
    return (int(y), int(m), int(d), int(r["VERSION_NMBR"] or 0))


def _terminated(permit: dict) -> int | None:
    date = permit.get("TERMINATION_DATE") if permit.get("PERMIT_STATUS_CODE") == "TRM" else None
    return int(date.split("/")[-1]) if date else None


def _latest_permits(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with Path(path).open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = r["EXTERNAL_PERMIT_NMBR"]
            if k not in out or _date(r) > _date(out[k]):
                out[k] = r
    return out


def _facilities(path: Path) -> dict[str, dict]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        return {r["NPDES_ID"]: r for r in csv.DictReader(f)}


def load_outfalls(nldi_geojson: Path, permits_csv: Path, facilities_csv: Path) -> list[Outfall]:
    permits = _latest_permits(permits_csv)
    facilities = _facilities(facilities_csv)
    out: list[Outfall] = []
    for f in json.loads(Path(nldi_geojson).read_text())["features"]:
        ident = f["properties"]["identifier"]
        npdes_id = ident[:9]
        permit = permits.get(npdes_id, {})
        name = (facilities.get(npdes_id, {}).get("FACILITY_NAME") or permit.get("PERMIT_NAME") or ident)
        lon, lat = f["geometry"]["coordinates"]
        out.append({
            "id": ident,
            "npdes_id": npdes_id,
            "name": name,
            "comid": int(f["properties"]["comid"]),
            "permit_type": permit.get("PERMIT_TYPE_CODE") or None,
            "major": permit.get("MAJOR_MINOR_STATUS_FLAG") == "M",
            "facility_uin": facilities.get(npdes_id, {}).get("FACILITY_UIN") or None,
            "stormwater": is_stormwater(npdes_id),
            "status": permit.get("PERMIT_STATUS_CODE") or None,
            "terminated": _terminated(permit),
            "lat": lat,
            "lon": lon,
        })
    return sorted(out, key=lambda o: o["id"])


def default_picker(outfalls: list[Outfall]) -> list[Outfall]:
    """Outfalls the page's picker lists by default: everything not flagged stormwater."""
    return [o for o in outfalls if not o["stormwater"]]
