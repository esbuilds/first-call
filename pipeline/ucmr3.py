"""Lab record (wave 10 B): EPA's UCMR 3 survey samples for 1,4-dioxane, counted against Asheboro's list.

Run:  .venv/bin/python -m pipeline.ucmr3 <dir holding UCMR3_All_MA_WY.txt>
Source: EPA, "UCMR 3 occurrence data by state" (public domain), fetched 2026-12-05:
https://www.epa.gov/system/files/other-files/2024-04/ucmr3-occurrence-data-by-state.zip

Writes web/data/lab-record.json: counts of samples and detections per tested system, no result values
and no names. A detection is EPA's AnalyticalResultsSign "=", a result at or above the reporting level.
The join to the list is one Relate statement (LAB_RECORD), run here on the store and again in the tab.
tests/pipeline/test_lab_record.py and tests/web/lab.test.mjs pin both runs to the same rows.
"""
from __future__ import annotations
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "data" / "lab-record.json"
URL = "https://www.epa.gov/system/files/other-files/2024-04/ucmr3-occurrence-data-by-state.zip"
ZIP_SHA256 = "f861cc24acbb9659423b89e057819db50464fb3d5b7cabb6653cad16e42e6a9f"
ASHEBORO = "NC0026123001"
SENTENCE = ("Samples from 2013 to 2016, taken for an EPA survey. Detected at or above EPA's reporting level. "
            "Not a statement about anyone's water today, or about where the chemical came from.")

# Tested systems that no walk from an outfall in DEQ's 1,4-dioxane releases reaches (docs/numbers.md,
# "Five DEQ notices, replayed", plus Reidsville's 2019 release). The test reruns those walks.
CONTROL = ["NC0201010", "NC0241010", "NC0279020", "NC0201018", "NC0368010"]
# Two draw from the Jordan Lake intake segment and one buys from one of them. Off this list, with detections.
JORDAN = ["NC0392020", "NC0392045", "NC0319126"]
# The one buyer whose sample points EPA names for its sellers: point name -> the seller's PWSID.
# Its other points are its own wells (pwsid None).
BUYER = "NC0363108"
BUYER_POINTS = {"EPTDS from EMWD Water": "NC5063011", "EPTDS from Southern Pines Water": "NC0363010",
                "EPTDS from Aberdeen Water": "NC0363020"}

LAB_RECORD = """MATCH (o:Outfall {id: $start_id})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..] WHERE x.active)
WITH collect(DISTINCT b.pwsid) AS on_list
UNWIND $tested AS t
WITH size(on_list) AS list, t, t.pwsid IS NOT NULL AND t.pwsid IN on_list AS listed
RETURN t.set AS set, listed, list, count(*) AS entries,
       sum(CASE WHEN t.det > 0 THEN 1 ELSE 0 END) AS with_detection,
       sum(t.n) AS samples, sum(t.det) AS detections
ORDER BY set, listed DESC"""


def read_ucmr(path: Path) -> list[dict]:
    with open(path, encoding="latin-1", newline="") as f:
        return [r for r in csv.DictReader(f, delimiter="\t")
                if r["Contaminant"] == "1,4-dioxane" and r["State"].strip() == "NC"]


def tested(rows: list[dict], in_graph: set[str]) -> list[dict]:
    """{pwsid, set, n, det} entries: every tested system in the graph ("survey"), the control and Jordan
    systems again under their own set, and the buyer's sample points ("points", pwsid = the seller)."""
    per = defaultdict(lambda: [0, 0])
    pts = defaultdict(lambda: [0, 0])
    for r in rows:
        hit = r["AnalyticalResultsSign"] == "="
        per[r["PWSID"]][0] += 1
        per[r["PWSID"]][1] += hit
        if r["PWSID"] == BUYER:
            pts[r["SamplePointName"]][0] += 1
            pts[r["SamplePointName"]][1] += hit
    out = [{"pwsid": k, "set": "survey", "n": n, "det": d} for k, (n, d) in sorted(per.items()) if k in in_graph]
    out += [{"pwsid": k, "set": name, "n": per[k][0], "det": per[k][1]}
            for name, ids in (("control", CONTROL), ("jordan", JORDAN)) for k in ids]
    out += [{"pwsid": BUYER_POINTS.get(p), "set": "points", "n": n, "det": d} for p, (n, d) in sorted(pts.items())]
    return out


def run(con, entries: list[dict]) -> dict:
    result = [dict(r) for r in con.execute(LAB_RECORD, {"start_id": ASHEBORO, "tested": entries}).fetchall()]
    up = [dict(con.execute(QUERIES["upstream_count"], {"pwsid": k, "include_emergency": False}).fetchall()[0])
          for k in JORDAN]
    return {"result": result, "jordan_upstream": up}


def build(ucmr_dir: Path) -> dict:
    rows = read_ucmr(ucmr_dir / "UCMR3_All_MA_WY.txt")
    years = sorted({int(r["CollectionDate"].rsplit("/", 1)[1]) for r in rows})
    graph = json.loads((ROOT / "web" / "data" / "graph.json").read_text())
    entries = tested(rows, {u["pwsid"] for u in graph["nodes"]["Utility"]})
    con = relate.connect(str(STORE), read_only=True)
    return {"source": {"title": "EPA UCMR 3 occurrence data by state", "url": URL, "fetched": "2026-12-05",
                       "sha256": ZIP_SHA256, "license": "public domain"},
            "years": [years[0], years[-1]], "sentence": SENTENCE, "start_id": ASHEBORO, "jordan": JORDAN,
            "cypher": LAB_RECORD, "tested": entries, **run(con, entries)}


if __name__ == "__main__":
    data = build(Path(sys.argv[1]))
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    for r in data["result"]:
        print(r)
    print("jordan upstream:", data["jordan_upstream"], "years:", data["years"])
