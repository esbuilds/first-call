"""Build web/data/snapshots.json: the SDWIS sale records and system activity as four archived EPA files had them.

    .venv/bin/python tools/build_snapshots.py          # fetch what is missing, then build
    .venv/bin/python tools/build_snapshots.py --fetch  # fetch only

Sources: EPA ECHO's SDWA_latest_downloads.zip as the Wayback Machine archived it (raw id_ form; without id_ the
archive serves an HTML page). Downloads run one at a time and are cached in data/raw/snapshots/ (gitignored),
with the archive's headers beside each zip. Only NC rows of the two files the store reads are kept as CSVs.

Rivers and intakes stay as the store has them. Per snapshot the output lists only what differs from now
(web/data/graph.json): permanent sale records present then and not now, and the reverse, and systems whose
activity code differs. The date on every label is the file's own Last-Modified date as EPA served it
(x-archive-orig-last-modified), not the day the archive captured it.
"""
import csv
import io
import json
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict, deque
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.sdwa import load_sales, load_utilities  # noqa: E402

RAW = ROOT / "data/raw/snapshots"
OUT = ROOT / "web/data/snapshots.json"
FIXTURE = ROOT / "tests/fixtures/time_asheboro.json"  # the Python replay the Node check compares Relate against
ASHEBORO = "NC0026123001"
ECHO = "https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip"
# Wayback capture timestamps (checked with HEAD on 2026-12-02; the archive resolves to these exact captures).
CAPTURES = {"2021": "20211101110421", "2022": "20220428205140", "2024": "20240707075245", "2025": "20250521083741"}
FILES = ("SDWA_PUB_WATER_SYSTEMS.csv", "SDWA_FACILITIES.csv")
csv.field_size_limit(10**9)


def fetch(tag):
    RAW.mkdir(parents=True, exist_ok=True)
    zpath, meta = RAW / f"sdwa-{tag}.zip", RAW / f"sdwa-{tag}.headers.json"
    if not zpath.exists():
        url = f"http://web.archive.org/web/{CAPTURES[tag]}id_/{ECHO}"
        req = urllib.request.Request(url, headers={"User-Agent": "first-call-check"})
        with urllib.request.urlopen(req, timeout=900) as r, open(f"{zpath}.part", "wb") as f:
            meta.write_text(json.dumps({"url": r.geturl(), **dict(r.headers)}, indent=1))
            while chunk := r.read(1 << 20):
                f.write(chunk)
        Path(f"{zpath}.part").rename(zpath)
        print(tag, "fetched", zpath.stat().st_size, "bytes", flush=True)
    for want in FILES:
        dst = RAW / f"{tag}-NC_{want}"
        if dst.exists():
            continue
        z = zipfile.ZipFile(zpath)
        src = next(n for n in z.namelist() if n.endswith(want))
        with z.open(src) as fin, open(f"{dst}.part", "w", newline="") as fout:
            rd = csv.reader(io.TextIOWrapper(fin, encoding="utf-8", errors="replace"))
            wr = csv.writer(fout)
            head = next(rd)
            wr.writerow(head)
            pi = head.index("PWSID")
            wr.writerows(row for row in rd if row[pi].startswith("NC"))
        Path(f"{dst}.part").rename(dst)


def quarter(pws_csv):
    with open(pws_csv, newline="") as f:
        return Counter(r["SUBMISSIONYEARQUARTER"] for r in csv.DictReader(f)).most_common(1)[0][0]


def records(tag):
    """(utilities, {(buyer, seller)} permanent sale records) as one snapshot's NC files have them, by the store's own rule."""
    util = load_utilities(RAW / f"{tag}-NC_{FILES[0]}")
    sales = load_sales(RAW / f"{tag}-NC_{FILES[1]}", util, cws_only=False)
    return util, {(s["buyer"], s["seller"]) for s in sales if s["availability"] == "P"}


def build():
    g = json.loads((ROOT / "web/data/graph.json").read_text())
    now_util = {u["pwsid"]: u for u in g["nodes"]["Utility"]}
    now_edges = {(r["a"], r["b"]) for r in g["rels"]["BUYS_FROM"] if r["p"]["availability"] == "P"}
    snaps, then = [], {}
    for tag, ts in CAPTURES.items():
        h = json.loads((RAW / f"sdwa-{tag}.headers.json").read_text())
        then[tag] = records(tag)
        snaps.append({
            "tag": tag,
            "date": parsedate_to_datetime(h["x-archive-orig-last-modified"]).date().isoformat(),
            "quarter": quarter(RAW / f"{tag}-NC_{FILES[0]}"),
            "captured": f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}",
            "source": f"https://web.archive.org/web/{ts}/{ECHO}",
            "bytes": int(h["Content-Length"]),
        })
    tags = [s["tag"] for s in snaps] + ["now"]
    # Edges whose permanent-sale validity is not every tag; systems whose activity is not the same in every tag.
    edges = sorted(now_edges.union(*(e for _, e in then.values())))
    p_in = {e: [t for t in tags if e in (now_edges if t == "now" else then[t][1])] for e in edges}
    edge_rows = [{"buyer": b, "seller": s, "p_in": p_in[(b, s)]} for b, s in edges if p_in[(b, s)] != tags]
    touched = set(now_util) | {x for r in edge_rows for x in (r["buyer"], r["seller"])}

    def active(t, p):
        if t == "now":
            return bool(now_util.get(p, {}).get("active"))
        u = then[t][0].get(p)
        return bool(u and u["active"])

    sys_rows = []
    for p in sorted(touched):
        a_in = [t for t in tags if active(t, p)]
        new = p not in now_util
        if a_in == [t for t in tags if active("now", p)] and not new:
            continue
        latest = next((then[t][0][p] for t in reversed(tags[:-1]) if p in then[t][0]), None)
        row = {"pwsid": p, "active_in": a_in}
        if new:  # not in the store today: the newest snapshot that names it supplies the name
            row |= {"name": latest["name"] if latest else p, "population": latest["population"] if latest else None}
        sys_rows.append(row)
    out = {
        "note": "SDWIS sale records and system activity as archived EPA files had them; only what differs from "
                "now. Rivers and intakes are the store's. Built by tools/build_snapshots.py.",
        "now": {"tag": "now", "quarter": "2026Q3"},  # the store's SDWA files (pipeline/build_store.py says so)
        "snapshots": snaps,
        "tags": tags,
        "edges": edge_rows,
        "systems": sys_rows,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(OUT, OUT.stat().st_size, "bytes;", len(edge_rows), "edges,", len(sys_rows), "systems")
    return out, then


def replay(g, then, outfall=ASHEBORO):
    """The coordinator's kill-test walk (build-2026-12-02/time-killtest/diff.py) straight from each snapshot's raw rows:
    river roots from the store, then up to 3 permanent sales to active buyers. {tag: sorted pwsids}."""
    start = {r["a"]: r["b"] for r in g["rels"]["DISCHARGES_TO"]}
    down = defaultdict(list)
    for r in g["rels"]["FLOWS_TO"]:
        down[r["a"]].append(r["b"])
    op = {r["b"]: r["a"] for r in g["rels"]["OPERATES"]}
    draw = defaultdict(set)
    for r in g["rels"]["DRAWS_FROM"]:
        draw[r["b"]].add(op[r["a"]])
    seen, q = {start[outfall]}, deque([start[outfall]])
    while q:
        for t in down[q.popleft()]:
            if t not in seen:
                seen.add(t)
                q.append(t)
    river = set().union(*(draw[s] for s in seen))
    now = ({u["pwsid"]: {"active": bool(u.get("active"))} for u in g["nodes"]["Utility"]},
           {(r["a"], r["b"]) for r in g["rels"]["BUYS_FROM"] if r["p"]["availability"] == "P"})
    out = {}
    for tag, (util, edges) in {**then, "now": now}.items():
        buyers_of = defaultdict(list)
        for b, s in edges:
            buyers_of[s].append(b)
        reached, fr = set(river), set(river)
        for _ in range(3):
            fr = {b for u in fr for b in buyers_of[u] if (util.get(b) or {}).get("active") and b not in reached}
            reached |= fr
        out[tag] = sorted(reached)
    return out


if __name__ == "__main__":
    for i, tag in enumerate(CAPTURES):
        if i and not (RAW / f"sdwa-{tag}.zip").exists():
            time.sleep(10)  # one at a time, a pause between, as echo.epa.gov's Crawl-delay asks of its own host
        fetch(tag)
    if "--fetch" not in sys.argv:
        _, then = build()
        lists = replay(json.loads((ROOT / "web/data/graph.json").read_text()), then)
        FIXTURE.write_text(json.dumps({"outfall": ASHEBORO, "lists": lists}, indent=1) + "\n")
        print(FIXTURE, {t: len(v) for t, v in lists.items()})
