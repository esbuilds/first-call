"""Flow clock: scale the mean-flow river clock to the flow USGS gauges recorded.

The store's hours are NHDPlus travel time at mean annual flow (pipeline/nhd.py). Water moves slower in a
drought and faster in a flood. Jobson (1996), USGS Water-Resources Investigations Report 96-4013, eq. 12
(printed p. 14) gives the velocity of the peak concentration of a spill as a function of discharge:

    Vp = 0.094 + 0.0143 (D'a)^0.919 (Q'a)^-0.469 S^0.159 Q/Da,   D'a = Da^1.25 sqrt(g) / Qa,   Q'a = Q/Qa

(SI units: m/s, m3/s, m2). A reach's travel time at a day's flow is its mean-flow time times
factor = Vp(Qa) / Vp(Q), with Q = R * Qa and R that day's discharge over the long-term mean at the
segment's gauge. Only the ratio is used, so NHDPlus keeps the reach-by-reach shape of the clock.

Checked against the 2014 Elk River spill (tests/pipeline/test_flow.py): stepping day by day through the
January 2014 flows moves Louisville from 10.6 days at mean flow to about 8, where USGS measured it.

Limits: eq. 12 is a regression on 939 tracer measurements, mostly at flows well above the Cape Fear's
drought lows, so very low R is an extrapolation; one gauge stands for every segment assigned to it; S is
fixed at 1e-3 because the factor moves under 8 percent between 1e-4 and 1e-2.
"""
from __future__ import annotations
import csv
import io
import json
import math
import urllib.request
from collections import deque
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "usgs"
NLDI = "https://api.water.usgs.gov/nldi/linked-data"
NWIS = "https://waterservices.usgs.gov/nwis"
TIMEOUT = 60

# Every active Cape Fear basin (HUC 030300) stream gauge with daily discharge and at least 150 sq mi,
# from the NWIS site service on 2026-11-25, largest first. Fayetteville (02104000) has no daily values, and
# Northeast Cape Fear near Burgaw (02108566) has no annual statistics (tide-affected), so neither is here.
GAUGES = [
    ("02105769", "Cape Fear River at Lock 1 near Kelly"),
    ("02105500", "Cape Fear River at Huske Lock near Tar Heel"),
    ("02102500", "Cape Fear River at Lillington"),
    ("02098206", "Haw River near Moncure"),
    ("02102000", "Deep River at Moncure"),
    ("02096960", "Haw River near Bynum"),
    ("02106500", "Black River near Tomahawk"),
    ("02096500", "Haw River at Haw River"),
    ("02108000", "Northeast Cape Fear River near Chinquapin"),
    ("02100500", "Deep River at Ramseur"),
    ("02103000", "Little River at Manchester"),
]
# The days the store carries: the Asheboro release (sample July 10, 2026) with seven weeks to travel,
# and the last 30 complete days before this build. A start date outside these has no flow clock.
WINDOWS = [("2026-07-01", "2026-08-31"), ("2026-10-26", "2026-11-24")]

CFS = 0.0283168466  # m3/s per ft3/s
SQMI = 2_589_988.11  # m2 per sq mi
G = 9.80665
SLOPE = 1e-3


def vp(q: float, qa: float, da: float, s: float = SLOPE) -> float:
    """Jobson 1996 eq. 12, peak-concentration velocity in m/s. q, qa in m3/s; da in m2."""
    dpa = da ** 1.25 * math.sqrt(G) / qa
    return 0.094 + 0.0143 * dpa ** 0.919 * (q / qa) ** -0.469 * s ** 0.159 * q / da


def factor(r: float, qa_cfs: float, da_sqmi: float) -> float:
    """Travel time at flow ratio r over travel time at mean flow (r = 1 gives 1; below 1 is slower)."""
    qa, da = qa_cfs * CFS, da_sqmi * SQMI
    return vp(qa, qa, da) / vp(r * qa, qa, da)


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url), timeout=TIMEOUT) as r:
        return r.read()


def _rdb(text: str) -> list[dict]:
    lines = [l for l in text.splitlines() if l and not l.startswith("#")]
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter="\t"))
    return [dict(zip(rows[0], r)) for r in rows[2:]]


def fetch_gauge(site: str, name: str, windows=WINDOWS) -> dict:
    """One gauge's COMID, drainage area, long-term mean and daily discharge in windows, cached as JSON."""
    path = RAW / f"{site}.json"
    if path.exists():
        return json.loads(path.read_text())
    comid = int(json.loads(_get(f"{NLDI}/nwissite/USGS-{site}"))["features"][0]["properties"]["comid"])
    info = _rdb(_get(f"{NWIS}/site/?format=rdb&sites={site}&siteOutput=expanded").decode())[0]
    years = _rdb(_get(f"{NWIS}/stat/?format=rdb&sites={site}&statReportType=annual&statTypeCd=mean"
                      f"&parameterCd=00060").decode())
    means = [float(y["mean_va"]) for y in years if y.get("mean_va")]
    daily = {}
    for start, end in windows:
        dv = json.loads(_get(f"{NWIS}/dv/?format=json&sites={site}&parameterCd=00060&statCd=00003"
                             f"&startDT={start}&endDT={end}"))
        for ts in dv["value"]["timeSeries"]:
            for v in ts["values"][0]["value"]:
                if float(v["value"]) >= 0:
                    daily[v["dateTime"][:10]] = float(v["value"])
    out = {"site": site, "name": name, "comid": comid, "da_sqmi": float(info["drain_area_va"]),
           "lat": round(float(info["dec_lat_va"]), 5), "lon": round(float(info["dec_long_va"]), 5),
           "qa_cfs": round(sum(means) / len(means), 1), "years": len(means), "daily": daily,
           "source": f"{NWIS}/dv/ and /stat/", "windows": windows}
    RAW.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, sort_keys=True))
    return out


def days(start: str, end: str) -> list[str]:
    from datetime import date, timedelta
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    return [(a + timedelta(n)).isoformat() for n in range((b - a).days + 1)]


def readings(g: dict, windows=WINDOWS) -> list[dict]:
    """A reading for every day of every window. A day the gauge didn't report carries the last day it did
    (filled: true), so position n in a window is always n days after its start."""
    out = []
    for start, end in windows:
        last = None
        for d in days(start, end):
            cfs, filled = g["daily"].get(d), False
            if cfs is None:
                cfs, filled = last, True
            if cfs is None:
                continue  # nothing reported yet in this window: the window starts later for this gauge
            last = cfs
            r = cfs / g["qa_cfs"]
            out.append({"date": d, "cfs": cfs, "ratio": round(r, 4), "factor": round(factor(r, g["qa_cfs"], g["da_sqmi"]), 4),
                        "filled": filled})
    return out


def assign(seg_edges: list[dict], owner: dict, gauges: list[dict]) -> dict:
    """Each segment's gauge index: the first gauge downstream of it, or else the nearest one upstream.
    A gauge sits in the segment that owns its NHDPlus reach (owner: comid -> segment id)."""
    at = {owner[g["comid"]]: ix for ix, g in enumerate(gauges)}
    down, up = {}, {}
    for e in seg_edges:
        down.setdefault(e["a"], []).append(e["b"])
        up.setdefault(e["b"], []).append(e["a"])

    def bfs(sid, nxt):
        seen, q = {sid}, deque([sid])
        while q:
            s = q.popleft()
            if s in at:
                return at[s]
            for n in nxt.get(s, []):
                if n not in seen:
                    seen.add(n)
                    q.append(n)
        return None

    segs = set(owner.values())
    return {s: ix for s in segs if (ix := bfs(s, down) if bfs(s, down) is not None else bfs(s, up)) is not None}


if __name__ == "__main__":
    assert abs(factor(1.0, 1400, 1434) - 1) < 1e-12
    assert factor(0.2, 1400, 1434) > factor(0.5, 1400, 1434) > 1 > factor(2.0, 1400, 1434)
    for site, name in GAUGES:
        g = fetch_gauge(site, name)
        rs = readings(g)
        print(site, name, "comid", g["comid"], "Qa", g["qa_cfs"], "Da", g["da_sqmi"], "years", g["years"],
              "readings", len(rs), "filled", sum(r["filled"] for r in rs),
              "Jul10", next((r["factor"] for r in rs if r["date"] == "2026-07-10"), None),
              "Nov24", next((r["factor"] for r in rs if r["date"] == "2026-11-24"), None))
