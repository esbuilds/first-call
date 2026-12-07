"""The basin sweep: call_list_one from every placed outfall that is not stormwater-only (the 759 in
outfall_picker), counted per outfall. Writes web/data/sweep.json, sorted by outfall id:

  {"graph_sha256": <sha256 of web/data/graph.json>, "outfalls": [
    {"id", "river", "river_people", "buyers", "buyer_people"}, ...]}

river is the river rows (kind "intake"), buyers the buyer rows; people count null as 0, as the call
list does. Permanent sales only (include_emergency false). graph_sha256 lets make demo tell a stale
file from a fresh one without trusting file times, which a clone does not keep.

The file is counted by sweep_all, one statement (the page's "Run it in this tab" runs the same one).
The 759 call_list_one statements stay as the reference: --check runs them and fails unless sweep_all
matches row for row, and writes nothing.

Run: .venv/bin/python -m pipeline.sweep (make store runs it after build_store);
     .venv/bin/python -m pipeline.sweep --check
"""
from __future__ import annotations
import hashlib
import json
import sys

import relate

from pipeline.build_store import STORE, WEB_DATA
from pipeline.queries import QUERIES

SWEEP = WEB_DATA / "sweep.json"
ZONES = WEB_DATA / "zones.json"
COUNTS = ("river", "river_people", "buyers", "buyer_people")


def _outfall_ids(con) -> list[str]:
    return sorted(r["id"] for r in con.execute(QUERIES["outfall_picker"]).fetchall())


def sweep_rows(con) -> list[dict]:
    """sweep_all as one row per outfall_picker outfall; an outfall that reaches nothing has no row and counts as zero."""
    found = {r["id"]: r for r in con.execute(QUERIES["sweep_all"]).fetchall()}
    rows = []
    for oid in _outfall_ids(con):
        r = found.get(oid, {})
        rows.append({"id": oid, **{k: r.get(k, 0) for k in COUNTS}})
    return rows


def loop_rows(con) -> list[dict]:
    """The reference: call_list_one from each outfall_picker outfall, counted as the page counts it."""
    rows = []
    for oid in _outfall_ids(con):
        found = con.execute(QUERIES["call_list_one"], {"start_id": oid, "include_emergency": False, "max_sales": 3}).fetchall()
        river = [r for r in found if r["kind"] == "intake"]
        buyers = [r for r in found if r["kind"] == "buyer"]
        rows.append({"id": oid, "river": len(river), "river_people": sum(r["people"] or 0 for r in river),
                     "buyers": len(buyers), "buyer_people": sum(r["people"] or 0 for r in buyers)})
    return rows


def sweep_text(con) -> str:
    rows = sweep_rows(con)
    graph = hashlib.sha256((WEB_DATA / "graph.json").read_bytes()).hexdigest()
    # One outfall per line, so a rebuild that moves one number is a one-line diff.
    return f'{{"graph_sha256": "{graph}", "outfalls": [\n' + ",\n".join(json.dumps(r) for r in rows) + "\n]}\n"


def zone_rows(con) -> list[dict]:
    """call_zones as the 19 call lists, in the statement's order (people, then systems). Each zone:
    its pwsids, the Seg ids of the reaches whose list it is, the placed non-stormwater outfalls on those
    reaches, and the counts. Reaches with no system downstream are in no zone."""
    zones = []
    for i, r in enumerate(con.execute(QUERIES["call_zones"]).fetchall()):
        zones.append({"id": i, "n_systems": r["n_systems"], "people": r["people"] or 0,
                      "n_reaches": r["n_reaches"], "outfalls": 0,
                      "systems": sorted(r["systems"]), "reaches": sorted(r["reaches"])})
    seg_zone = {s: z["id"] for z in zones for s in z["reaches"]}
    for r in con.execute("MATCH (o:Outfall)-[:DISCHARGES_TO]->(s:Seg) WHERE NOT o.stormwater "
                         "RETURN s.id AS seg").fetchall():
        if r["seg"] in seg_zone:
            zones[seg_zone[r["seg"]]]["outfalls"] += 1
    return zones


def zones_text(con) -> str:
    graph = hashlib.sha256((WEB_DATA / "graph.json").read_bytes()).hexdigest()
    # One zone per line; the reaches of a zone sit on its line, so the file reads by list.
    return f'{{"graph_sha256": "{graph}", "zones": [\n' + ",\n".join(json.dumps(z) for z in zone_rows(con)) + "\n]}\n"


def check(con) -> list[str]:
    """Outfall ids where sweep_all and the call_list_one loop disagree (empty when they match)."""
    one, many = {r["id"]: r for r in loop_rows(con)}, {r["id"]: r for r in sweep_rows(con)}
    return [oid for oid in one if one[oid] != many[oid]]


def main(argv: list[str]) -> int:
    con = relate.connect(str(STORE), read_only=True)
    try:
        if "--check" in argv:
            bad = check(con)
            print(f"sweep_all vs the call_list_one loop: {len(bad)} of {len(_outfall_ids(con))} outfalls differ"
                  + (f": {', '.join(bad[:5])}" if bad else ""))
            return 1 if bad else 0
        SWEEP.write_text(sweep_text(con))
        ZONES.write_text(zones_text(con))
    finally:
        con.close()
    print(f"wrote {SWEEP} and {ZONES}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
