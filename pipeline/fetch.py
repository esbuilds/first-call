"""Fetch NHDPlus V2.1 flowlines from the Esri-hosted service, cached under data/raw/."""
from __future__ import annotations
import csv
import hashlib
import io
import json
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

SERVICE = (
    "https://services5.arcgis.com/7weheFjxuNkGGiZi/arcgis/rest/services/"
    "National_Hydrography_Dataset_Plus_Medium_Resolution/FeatureServer/2/query"
)
INTAKES_SERVICE = (
    "https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/"
    "DWR_PWS_SurfaceWaterSources_NoDoD/FeatureServer/0/query"
)
SDWA_ZIP = "https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip"
NPDES_ZIP = "https://echo.epa.gov/files/echodownloads/npdes_downloads.zip"
NLDI = "https://api.water.usgs.gov/nldi/linked-data"
FIELDS = "COMID,GNIS_NAME,LENGTHKM,TOTMA,VA_MA,Tidal,FTYPE,FromNode,ToNode"
RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
PAGE = 1000
TIMEOUT = 30


def _query(params: dict, service: str = SERVICE) -> dict:
    body = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(urllib.request.Request(service, data=body), timeout=TIMEOUT) as r:
        out = json.load(r)
    if "error" in out:
        raise RuntimeError(f"ArcGIS error: {out['error']}")
    return out


def fetch_flowlines(bbox: tuple[float, float, float, float]) -> Path:
    """Fetch every flowline intersecting bbox (west, south, east, north) as GeoJSON.

    Pages with resultOffset until the service returns an empty page. The merged
    FeatureCollection is cached in data/raw/ keyed by bbox; a cached file is reused.
    """
    path = RAW_DIR / ("nhd_flowlines_" + "_".join(f"{v:g}" for v in bbox) + ".geojson")
    if path.exists():
        return path
    features = []
    while True:
        page = _query({
            "where": "1=1",
            "geometry": ",".join(str(v) for v in bbox),
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": FIELDS,
            "outSR": 4326,
            "orderByFields": "COMID",
            "resultOffset": len(features),
            "resultRecordCount": PAGE,
            "f": "geojson",
        })
        if not page.get("features"):
            break
        features.extend(page["features"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    tmp.replace(path)
    return path


def fetch_intakes() -> Path:
    """Fetch the NC DEQ surface-water intake layer (every feature) as GeoJSON, cached."""
    path = RAW_DIR / "nc_surface_intakes.geojson"
    if path.exists():
        return path
    features = []
    while True:
        page = _query({
            "where": "1=1",
            "outFields": "*",
            "outSR": 4326,
            "orderByFields": "OBJECTID",
            "resultOffset": len(features),
            "resultRecordCount": PAGE,
            "f": "geojson",
        }, INTAKES_SERVICE)
        if not page.get("features"):
            break
        features.extend(page["features"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    tmp.replace(path)
    return path


class _RangeFile(io.RawIOBase):
    """Read-only seekable view of a remote file over HTTP range requests."""

    def __init__(self, url: str, chunk: int = 8 * 1024 * 1024):
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            self.size = int(r.headers["Content-Length"])
        self.url, self.chunk, self.pos = url, chunk, 0
        self.buf_start, self.buf = -1, b""

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = (off, self.pos + off, self.size + off)[whence]
        return self.pos

    def _fetch(self, start: int) -> bytes:
        end = min(start + self.chunk, self.size) - 1
        for attempt in range(4):
            try:
                req = urllib.request.Request(self.url, headers={"Range": f"bytes={start}-{end}"})
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    return r.read()
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(2)

    def readinto(self, b):
        out = bytearray()
        n = len(b)
        while n > 0 and self.pos < self.size:
            if not (self.buf_start <= self.pos < self.buf_start + len(self.buf)):
                self.buf_start, self.buf = self.pos, self._fetch(self.pos)
            o = self.pos - self.buf_start
            piece = self.buf[o:o + n]
            out += piece
            self.pos += len(piece)
            n -= len(piece)
        b[:len(out)] = out
        return len(out)


def _range_nc(zip_url: str, members: dict[str, str]) -> tuple[Path, ...]:
    """NC rows of CSV members of a remote zip, cached as data/raw/NC_<member>.

    members maps member filename to the ID column whose value starts with NC for the
    rows to keep. The zip is never downloaded whole: its central directory and the
    members are range-read. Cached files are reused.
    """
    paths = tuple(RAW_DIR / ("NC_" + n) for n in members)
    if all(p.exists() for p in paths):
        return paths
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(_RangeFile(zip_url))
    for (name, col), path in zip(members.items(), paths):
        if path.exists():
            continue
        info = next(i for i in z.infolist() if i.filename.endswith(name))
        tmp = path.with_suffix(".tmp")
        with z.open(info) as f, tmp.open("w", newline="", encoding="utf-8") as out:
            rows = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
            w = csv.writer(out)
            header = next(rows)
            w.writerow(header)
            i = header.index(col)
            w.writerows(r for r in rows if r[i].startswith("NC"))
        tmp.replace(path)
    return paths


def fetch_sdwa_nc() -> tuple[Path, Path]:
    """NC rows of SDWA_PUB_WATER_SYSTEMS.csv and SDWA_FACILITIES.csv from the ECHO zip.

    The 558 MB zip is never downloaded whole; only rows whose PWSID starts with NC are
    kept (see _range_nc).
    """
    return _range_nc(SDWA_ZIP, {"SDWA_PUB_WATER_SYSTEMS.csv": "PWSID", "SDWA_FACILITIES.csv": "PWSID"})


def fetch_icis_nc() -> tuple[Path, Path]:
    """NC rows of ICIS_PERMITS.csv and ICIS_FACILITIES.csv from ECHO's npdes_downloads.zip."""
    return _range_nc(NPDES_ZIP, {"ICIS_PERMITS.csv": "EXTERNAL_PERMIT_NMBR", "ICIS_FACILITIES.csv": "NPDES_ID"})


def fetch_nldi_npdes(comid: int) -> Path:
    """GeoJSON of every NLDI npdes feature upstream of comid (UT, distance 9999 km), cached."""
    path = RAW_DIR / f"nldi_npdes_UT_{comid}.geojson"
    if path.exists():
        return path
    url = f"{NLDI}/comid/{comid}/navigation/UT/npdes?distance=9999"
    with urllib.request.urlopen(urllib.request.Request(url), timeout=TIMEOUT * 4) as r:
        data = r.read()
    json.loads(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path


CENSUS_STATES_KML = "https://www2.census.gov/geo/tiger/GENZ2024/kml/cb_2024_us_state_5m.zip"
SERVICE_AREAS = (
    "https://services.arcgis.com/cJ9YHowT8TU7DUyn/arcgis/rest/services/"
    "Water_System_Boundaries/FeatureServer/0/query"
)


def _fetch_file(url: str, name: str) -> Path:
    """Download url to data/raw/name once; a cached file is reused."""
    path = RAW_DIR / name
    if path.exists():
        return path
    with urllib.request.urlopen(urllib.request.Request(url), timeout=TIMEOUT * 4) as r:
        data = r.read()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path


def fetch_state_outlines() -> Path:
    """US Census 2024 cartographic boundary file, states at 1:5,000,000, as zipped KML (public domain)."""
    return _fetch_file(CENSUS_STATES_KML, "cb_2024_us_state_5m.zip")


def fetch_service_areas_nc() -> Path:
    """Centroid of each NC community water system's service area, from US EPA's Community Water
    System Service Area Boundaries layer: {pwsid: [lat, lon]}, cached as JSON."""
    path = RAW_DIR / "epa_cws_service_area_centroids_nc.json"
    if path.exists():
        return path
    out: dict[str, list[float]] = {}
    seen = 0
    while True:
        page = _query({
            "where": "PWSID LIKE 'NC%'",
            "outFields": "PWSID",
            "returnGeometry": "false",
            "returnCentroid": "true",
            "outSR": 4326,
            "orderByFields": "OBJECTID",
            "resultOffset": seen,
            "resultRecordCount": PAGE,
            "f": "json",
        }, SERVICE_AREAS)
        if not page.get("features"):
            break
        seen += len(page["features"])
        for f in page["features"]:
            c = f.get("centroid")
            if c:
                out[f["attributes"]["PWSID"]] = [c["y"], c["x"]]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, sort_keys=True))
    tmp.replace(path)
    return path


KY_INTAKES_SERVICE = (
    "https://services3.arcgis.com/ghsX9CKghMvyYjBU/arcgis/rest/services/"
    "DOW_Drinking_Water_System_Intakes/FeatureServer/0/query"
)


def fetch_nldi_downstream(comid: int, distance_km: float) -> Path:
    """GeoJSON of the NLDI downstream mainstem (navigation/DM) from comid, out to distance_km, cached.

    Each feature carries nhdplus_comid; the attributes come from fetch_nhdplus_attrs.
    """
    path = RAW_DIR / f"nldi_dm_{comid}_{distance_km:g}km.geojson"
    if path.exists():
        return path
    url = f"{NLDI}/comid/{comid}/navigation/DM/flowlines?distance={distance_km:g}"
    with urllib.request.urlopen(urllib.request.Request(url), timeout=TIMEOUT * 4) as r:
        data = r.read()
    json.loads(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path


def _attrs_name(comids) -> str:
    ids = sorted({int(c) for c in comids})
    digest = hashlib.sha1(",".join(map(str, ids)).encode()).hexdigest()[:12]
    return f"nhdplus_attrs_{len(ids)}_{digest}.geojson"


def fetch_nhdplus_attrs(comids) -> Path:
    """NHDPlus FIELDS and geometry for each comid, from the same service as fetch_flowlines, cached.

    The cache name is keyed by the sorted, de-duplicated comid set, so a different list is a different file.
    """
    path = RAW_DIR / _attrs_name(comids)
    if path.exists():
        return path
    ids = sorted({int(c) for c in comids})
    features = []
    for i in range(0, len(ids), 200):
        chunk = ",".join(str(c) for c in ids[i:i + 200])
        features += _query({"where": f"COMID IN ({chunk})", "outFields": FIELDS, "outSR": 4326,
                            "f": "geojson"})["features"]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    tmp.replace(path)
    return path


def fetch_kentucky_intakes() -> Path:
    """Kentucky DOW drinking-water surface-water intake points (every feature) as GeoJSON, cached."""
    path = RAW_DIR / "ky_surface_intakes.geojson"
    if path.exists():
        return path
    features = []
    while True:
        page = _query({
            "where": "1=1",
            "outFields": "*",
            "outSR": 4326,
            "orderByFields": "OBJECTID",
            "resultOffset": len(features),
            "resultRecordCount": PAGE,
            "f": "geojson",
        }, KY_INTAKES_SERVICE)
        if not page.get("features"):
            break
        features.extend(page["features"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    tmp.replace(path)
    return path
