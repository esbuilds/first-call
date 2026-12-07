"""Every water sale in the graph against EPA's live SDWIS record (Envirofacts), the sweep behind the README's 879 of 879.

    .venv/bin/python tools/epa_sweep.py eval/second/epa-sweep-new.json   # fetch (about 340 calls, ~5 min), then tally
    .venv/bin/python tools/epa_sweep.py --tally eval/second/epa-sweep-2026-12-02.json   # tally a saved sweep, no network

One WATER_SYSTEM_FACILITY call per seller in web/data/graph.json's BUYS_FROM, one at a time, 0.5 s apart
(data.epa.gov/efservice has no Disallow in robots.txt). The output file holds each seller's response as
EPA sent it, keyed by seller PWSID; a seller already in it isn't asked again, so a rerun retries only the
ones that failed. A sale record is confirmed when EPA lists a consecutive connection (CC) from that seller
to that buyer with the facility and the buying system both active. tests/eval/test_epa_sweep.py recomputes
the tally from the committed sweep with no network.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://data.epa.gov/efservice/WATER_SYSTEM_FACILITY/SELLER_PWSID/{}/JSON"


def sales(graph):
    """{(buyer, seller)} for every BUYS_FROM in graph.json, any availability."""
    return {(e["a"], e["b"]) for e in graph["rels"]["BUYS_FROM"]}


def active(r):
    return r["facility_activity_code"] == "A" and r["pws_activity_code"] == "A"


def tally(graph, live):
    """(confirmed, total, not_confirmed, missing): sale records EPA confirms active, out of all; the pairs it
    doesn't; and active NC CC rows at EPA, from a seller in the graph, that the graph has no record of."""
    edges = sales(graph)
    errors = sorted(s for s, v in live.items() if not isinstance(v, list))
    assert not errors, f"sellers with no EPA answer; rerun to retry them: {errors}"
    rows = {}
    for s, v in live.items():
        for r in v:
            if r.get("facility_type_code") == "CC":
                rows.setdefault((r["pwsid"], s), []).append(r)
    not_confirmed = sorted(k for k in edges if not any(active(r) for r in rows.get(k, [])))
    missing = sorted(k for k, rs in rows.items() if k not in edges and k[0].startswith("NC") and any(map(active, rs)))
    return len(edges) - len(not_confirmed), len(edges), not_confirmed, missing


def fetch(graph, out):
    live = json.loads(out.read_text()) if out.exists() else {}
    for s in sorted({b for _, b in sales(graph)}):
        if isinstance(live.get(s), list):
            continue
        try:
            req = urllib.request.Request(URL.format(s), headers={"User-Agent": "first-call-check"})
            live[s] = json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:  # kept as an error entry; a rerun asks again
            live[s] = {"error": str(e)}
        out.write_text(json.dumps(live))
        time.sleep(0.5)
    return live


def main(argv):
    graph = json.loads((ROOT / "web/data/graph.json").read_text())
    if argv[:1] == ["--tally"]:
        live = json.loads(Path(argv[1]).read_text())
    else:
        live = fetch(graph, Path(argv[0]))
    ok, total, off, missing = tally(graph, live)
    print(f"{ok} of {total} sale records confirmed active at EPA; {len(missing)} active NC CC rows at EPA missing from the graph")
    for k in off:
        print("not confirmed:", *k)
    for k in missing:
        print("missing from the graph:", *k)


if __name__ == "__main__":
    main(sys.argv[1:])
