"""NC DEQ surface-water intakes, snapped to NHDPlus reaches.

Intake: {id, name, pwsid, lat, lon, availability}. id is "PWSID-Facility_ID" (the layer's
PWS_ID carries trailing spaces and one system has several intakes). availability is the
layer's Source_Availability (Permanent or Emergency).
"""
from __future__ import annotations
import json
import math
import re
from pathlib import Path
from typing import TypedDict

from pipeline.nhd import Reach


class Intake(TypedDict):
    id: str
    name: str
    pwsid: str
    lat: float
    lon: float
    availability: str


def load_intakes(path: Path) -> list[Intake]:
    out: list[Intake] = []
    for f in json.loads(Path(path).read_text())["features"]:
        p = f["properties"]
        pwsid = p["PWS_ID"].strip()
        lon, lat = f["geometry"]["coordinates"][:2]
        out.append({
            "id": f"{pwsid}-{p['Facility_ID'].strip()}",
            "name": p["Source_Name"].strip(),
            "pwsid": pwsid,
            "lat": lat,
            "lon": lon,
            "availability": p["Source_Availability"],
        })
    return out


def _lines(geometry: dict) -> list[list]:
    return [geometry["coordinates"]] if geometry["type"] == "LineString" else geometry["coordinates"]


def _point_to_line_km(lon: float, lat: float, line: list) -> float:
    """Distance from a point to a polyline in km, on a local equirectangular plane."""
    kx = 111.32 * math.cos(math.radians(lat))
    ky = 110.57
    px, py = lon * kx, lat * ky
    best = math.inf
    for (x1, y1, *_), (x2, y2, *_) in zip(line, line[1:]):
        ax, ay, bx, by = x1 * kx, y1 * ky, x2 * kx, y2 * ky
        dx, dy = bx - ax, by - ay
        seg = dx * dx + dy * dy
        t = 0.0 if seg == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg))
        best = min(best, math.hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return best


LAKE = re.compile(r"LAKE|RESERV")  # source names of lake and reservoir intakes
# 1.0 km (wave 6, was 0.5). At 1.0 km no intake that snapped at 0.5 km moves; only unsnapped lake intakes gain a
# reach: Harris Lake S01 and S02 in the Cape Fear, and five more statewide. Lake Norman is a hand snap (HAND_SNAPS).
LAKE_TOL_KM = 1.0

# Permanent intakes inside the Cape Fear basin that snap to no reach, each with the reason.
# tests/pipeline/test_intakes.py fails if one appears that is neither snapped nor listed here.
# Empty since the 1.0 km lake rule: Harris Lake S01 (0.60 km) and S02 (0.81 km) snap to Thomas Creek.
UNSNAPPED: dict[str, str] = {}

# Intakes placed by hand on a reach whose NHDPlus name is the intake's own source name, the same river under
# another name, or the river through the lake it names. A hand snap wins over the rule. Only applied where that
# reach is in the network being built, so the Cape Fear store (none is in the basin) is unchanged by them.
# tests/pipeline/test_intakes.py pins each reason.
HAND_SNAPS: dict[str, tuple[int, str]] = {
    "NC0160010-S06": (9755484, "Charlotte Water's LAKE NORMAN intake: the Catawba River line through Lake Norman, "
                               "ending at Cowans Ford Dam, 3.81 km from DEQ's point. The 1.0 km rule alone takes an "
                               "unnamed creek 0.82 km away that joins McDowell Creek below the dam, outside the lake."),
    "NC0160010-S05": (9755528, "Charlotte Water's MT ISLAND LAKE/CAT RIVER intake: the Catawba River line through "
                               "Mountain Island Lake from the Gar Creek mouth to Mountain Island Dam, 0.57 km from DEQ's "
                               "point. The rule alone took Gar Creek, an arm whose water enters the lake on this reach, "
                               "so the Catawba itself never reached the intake."),
    "NC0157015-S03": (19736371, "Highlands' LAKE SEQUOIA intake: Middle Creek, 0.86 km, the reach the 1.0 km rule takes; "
                                "its water reaches the Little Tennessee River."),
    "NC0158010-S01": (22161566, "Mars Hill's LAUREL CREEK RESERVIOR intake: Big Laurel Creek, 0.65 km, the reach the "
                                "1.0 km rule takes; its water reaches the French Broad River."),
    "NC0377109-S01": (9215534, "Richmond County's PEE DEE RIVER intake: the Pee Dee River reach 0.49 km away, "
                               "past the 0.3 km river tolerance."),
    "NC0149010-S01": (9235261, "Statesville's SOUTH FORK YADKIN RIVER intake: the nearest reach NHDPlus names South "
                               "Yadkin River (the same river), 1.89 km from DEQ's point; nothing nearer carries a name."),
}


def snap_distances(intakes: list[Intake], reaches: dict[int, Reach], tol_km: float = 0.3,
                   lake_tol_km: float = LAKE_TOL_KM) -> dict[str, tuple[int, float]]:
    """Reach each intake draws from, as {intake id: (comid, km)}; km is point-to-polyline distance.

    Candidates are reaches within tol_km, or lake_tol_km (1.0 km) when the source name is a lake or
    reservoir: the point sits out on open water, often farther from the NHDPlus line through
    the lake than a river intake is from its river. Cary's and Chatham Co-North's Jordan Lake
    intakes are 0.31 and 0.36 km from the New Hope River reach. A candidate whose GNIS name appears in the intake's
    source name ("CAPE FEAR RIVER") wins; otherwise the nearest wins. The name preference
    matters at Sanford and Harnett, where unnamed artificial-path stubs a few metres closer
    than the Cape Fear River reach hang off the same pool.
    """
    boxes = []
    for comid, r in reaches.items():
        pts = [c for line in _lines(r["geometry"]) for c in line]
        xs, ys = [c[0] for c in pts], [c[1] for c in pts]
        boxes.append((min(xs), min(ys), max(xs), max(ys), comid))
    out: dict[str, tuple[int, float]] = {}
    for i in intakes:
        tol = lake_tol_km if LAKE.search(i["name"].upper()) else tol_km
        dlat = tol / 110.57
        dlon = tol / (111.32 * math.cos(math.radians(i["lat"])))
        best = None  # (name miss, km, comid)
        for x0, y0, x1, y1, comid in boxes:
            if not (x0 - dlon <= i["lon"] <= x1 + dlon and y0 - dlat <= i["lat"] <= y1 + dlat):
                continue
            d = min(_point_to_line_km(i["lon"], i["lat"], ln) for ln in _lines(reaches[comid]["geometry"]))
            if d > tol:
                continue
            gnis = reaches[comid]["gnis_name"]
            miss = not (gnis and gnis.upper() in i["name"].upper())
            if best is None or (miss, d) < best[:2]:
                best = (miss, d, comid)
        if best:
            out[i["id"]] = (best[2], best[1])
    return out


def snap_intakes(intakes: list[Intake], reaches: dict[int, Reach], tol_km: float = 0.3,
                 lake_tol_km: float = LAKE_TOL_KM) -> dict[str, int]:
    """Intake id to the comid of its reach within tolerance (see snap_distances), with HAND_SNAPS in place of the rule
    wherever the hand reach is in reaches; unsnapped intakes are absent."""
    out = {k: comid for k, (comid, _) in snap_distances(intakes, reaches, tol_km, lake_tol_km).items()}
    ids = {i["id"] for i in intakes}
    out.update({k: c for k, (c, _) in HAND_SNAPS.items() if k in ids and c in reaches})
    return out
