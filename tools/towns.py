"""The town of each permit in the starting-point picker, for Find by town name (wave 13, cold judge 7 B6).

    .venv/bin/python tools/towns.py

Reads data/raw/NC_ICIS_FACILITIES.csv (EPA ECHO's ICIS-NPDES download, fetched 2026-11-13 by pipeline/fetch.py) and writes
web/data/towns.json: {npdes_id: town} for every permit an outfall in web/data/graph.json carries, town being ICIS CITY in
title case. The page loads it on the first focus of the Find box (never on a cold load) and matches a typed town against
it, so "sanford" offers BIG BUFFALO WWTP. Every result is still an outfall from the graph's outfall_picker statement; the
town only widens what a name matches. A permit with no ICIS row, or a blank CITY, gets no town.
"""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    graph = json.load(open(os.path.join(ROOT, "web/data/graph.json")))
    ids = {o["npdes_id"] for o in graph["nodes"]["Outfall"] if not o["stormwater"]}
    towns = {}
    with open(os.path.join(ROOT, "data/raw/NC_ICIS_FACILITIES.csv"), newline="") as f:
        for r in csv.DictReader(f):
            city = r["CITY"].strip()
            if r["NPDES_ID"] in ids and city:
                towns[r["NPDES_ID"]] = city.title()
    out = {
        "source": "EPA ECHO ICIS-NPDES download (npdes_downloads.zip), ICIS_FACILITIES.csv, CITY, fetched 2026-11-13 by pipeline/fetch.py",
        "permits": len(ids),
        "towns": dict(sorted(towns.items())),
    }
    with open(os.path.join(ROOT, "web/data/towns.json"), "w") as f:
        json.dump(out, f, indent=0, separators=(",", ":"))
        f.write("\n")
    print(f"towns.json: {len(towns)} of {len(ids)} picker permits have a town")


if __name__ == "__main__":
    main()
