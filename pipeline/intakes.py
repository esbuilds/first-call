"""NC DEQ surface-water intakes, snapped to NHDPlus reaches.

Intake: {id, name, pwsid, lat, lon, availability}. id is "PWSID-Facility_ID" (the layer's
PWS_ID carries trailing spaces and one system has several intakes). availability is the
layer's Source_Availability (Permanent or Emergency).
"""
import json
import math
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


def snap_distances(intakes: list[Intake], reaches: dict[int, Reach], tol_km: float = 0.3) -> dict[str, tuple[int, float]]:
    """Reach each intake draws from, as {intake id: (comid, km)}; km is point-to-polyline distance.

    Candidates are reaches within tol_km. A candidate whose GNIS name appears in the intake's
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
        dlat = tol_km / 110.57
        dlon = tol_km / (111.32 * math.cos(math.radians(i["lat"])))
        best = None  # (name miss, km, comid)
        for x0, y0, x1, y1, comid in boxes:
            if not (x0 - dlon <= i["lon"] <= x1 + dlon and y0 - dlat <= i["lat"] <= y1 + dlat):
                continue
            d = min(_point_to_line_km(i["lon"], i["lat"], ln) for ln in _lines(reaches[comid]["geometry"]))
            if d > tol_km:
                continue
            gnis = reaches[comid]["gnis_name"]
            miss = not (gnis and gnis.upper() in i["name"].upper())
            if best is None or (miss, d) < best[:2]:
                best = (miss, d, comid)
        if best:
            out[i["id"]] = (best[2], best[1])
    return out


def snap_intakes(intakes: list[Intake], reaches: dict[int, Reach], tol_km: float = 0.3) -> dict[str, int]:
    """Intake id to the comid of its nearest reach within tol_km; unsnapped intakes are absent."""
    return {k: comid for k, (comid, _) in snap_distances(intakes, reaches, tol_km).items()}
