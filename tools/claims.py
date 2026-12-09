"""Write web/data/claims.json: the expected value of every headline number the page's "Check every number" panel
reruns (web/claims.js), read from the store with the same statements, never typed by hand.

    .venv/bin/python -m tools.claims

graph_sha256 is the hash of web/data/graph.json, the tab's copy of the store; tests/web/claims.test.mjs fails when
it no longer matches (rerun this) and when any claim rerun in relate-wasm differs from this file.
"""
import hashlib
import json

import relate

from pipeline.build_store import NOTICE, STORE, WEB_DATA
from pipeline.queries import QUERIES

OUT = WEB_DATA / "claims.json"
ASHEBORO = "NC0026123001"
STRIKE = "NC0351070>NC0343045"  # Johnston Co-West's sale record with Harnett Regional
OAK_ISLAND, RALEIGH, SANFORD = "NC0410020", "NC0392010", "NC0353010"
JULY_10 = "2026-07-10"


def counts(rows):
    return [len(rows), sum(r["people"] or 0 for r in rows)]


def expected(con):
    run = lambda name, **p: con.execute(QUERIES[name], p).fetchall()
    one = lambda **p: run("call_list_one", **{"start_id": ASHEBORO, "include_emergency": False, "max_sales": 3, **p})
    river = sorted(r["pwsid"] for r in one(max_sales=0))
    named = sorted(r["pwsid"] for r in con.execute(
        "MATCH (:Notice {id: $id})-[:NAMED]->(u:Utility) RETURN u.pwsid AS pwsid", {"id": NOTICE["id"]}).fetchall())
    up = run("upstream_count", pwsid=OAK_ISLAND, include_emergency=False)[0]
    sanford = next(r for r in run("clock_at", start_id=ASHEBORO, date=JULY_10) if r["pwsid"] == SANFORD)
    outfalls = len(run("outfall_picker"))
    return {
        "call_list": counts(one()),
        "river_only": len(river),
        # The river-only set and the notice's named set are one set: the value is that set, or null if they differ.
        "named": river if river == named else None,
        "emergency": len(one(include_emergency=True)),
        "strike": counts(run("call_list_cut", start_id=ASHEBORO, include_emergency=False, max_sales=3, cut=[STRIKE])),
        "oak_island": [up["outfalls"], up["major"]],
        "raleigh": len(run("reach_check_row", start_id=ASHEBORO, pwsid=RALEIGH, include_emergency=False, max_sales=3)),
        "sanford_jul10": round(sanford["hours_at"], 1),
        # sweep_all against sweep.json, and the plain walk against sweep_all: both agree on every swept outfall.
        "sweep": outfalls,
        "referee": outfalls,
        "zones": len(run("call_zones")),
        # Wave 13 (J7 step 5): the listed numbers (phone and extension) that reach Asheboro's list, By number's header.
        "listed_numbers": len(run("listed_numbers", pwsids=[r["pwsid"] for r in one()])),
    }


def main():
    con = relate.connect(str(STORE), read_only=True)
    out = {"graph_sha256": hashlib.sha256((WEB_DATA / "graph.json").read_bytes()).hexdigest(),
           "ids": {"asheboro": ASHEBORO, "strike": STRIKE, "oak_island": OAK_ISLAND, "raleigh": RALEIGH,
                   "sanford": SANFORD, "date": JULY_10, "notice": NOTICE["id"]},
           "expect": expected(con)}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["expect"]))


if __name__ == "__main__":
    main()
