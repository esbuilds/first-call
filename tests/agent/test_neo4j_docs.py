"""docs/neo4j.md's statements and counts, run on the committed store (no Neo4j needed).

The Neo4j side (Browser, push, pull) was run by hand on 2026-12-03 and gave these same counts; this pins the
doc to the store, so a rebuild that moves a number, or a call_list_one edit not copied into the doc, fails here.
"""
from __future__ import annotations
import re
import shutil
from pathlib import Path

import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES

ROOT = Path(__file__).resolve().parents[2]
DOC = (ROOT / "docs" / "neo4j.md").read_text()
PARAMS = {"start_id": "NC0026123001", "include_emergency": False, "max_sales": 3}
SALE = "MATCH p = (:Utility {pwsid: 'NC0410020'})-[:BUYS_FROM]->(:Utility {pwsid: 'NC0410045'})"


def blocks(lang):
    return re.findall(rf"```{lang}\n(.*?)\n```", DOC, re.S)


def one(con, q, p=None):
    return dict(con.execute(q, p or {}).fetchall()[0])


def test_doc_carries_the_pages_statement_verbatim():
    assert QUERIES["call_list_one"] in blocks("cypher")
    assert ":params {start_id: 'NC0026123001', include_emergency: false, max_sales: 3}" in DOC


def test_doc_counts_come_from_the_store(tmp_path):
    con = relate.connect(str(STORE), read_only=True)
    store = one(con, "MATCH (n) WITH count(n) AS nodes MATCH ()-[r]->() RETURN nodes, count(r) AS rels")
    assert f"{store['nodes']:,} nodes and {store['rels']:,} relationships" in DOC  # what push left in Neo4j

    rows = con.execute(QUERIES["call_list_one"], PARAMS).fetchall()
    people = sum(r["people"] or 0 for r in rows)
    river = sum(r["kind"] == "intake" for r in rows)
    assert (len(rows), people, river) == (77, 1322885, 10)
    assert f"{len(rows)} systems, {people:,} people, {river} with an intake on the river" in DOC
    assert f"streams {len(rows)} records" in DOC

    # The notice graph: what Browser counts in its overview.
    g = one(con, """MATCH (n:Notice)-[:NAMED]->(u:Utility) OPTIONAL MATCH (u)<-[r:BUYS_FROM]-(b:Utility)
        WITH collect(DISTINCT u) + collect(DISTINCT b) AS us, count(DISTINCT u) AS named, count(DISTINCT r) AS sales
        UNWIND us AS x RETURN count(DISTINCT x) AS utilities, named, sales""")
    assert f"{2 + g['utilities']} nodes (1 notice, 1 outfall, {g['utilities']} utilities)" in DOC
    assert f"{1 + g['named'] + g['sales']} relationships (1 ABOUT, {g['named']} NAMED, {g['sales']} BUYS_FROM)" in DOC

    # The Supporting records example: Oak Island's only sale record, and the list without it.
    assert SALE in DOC
    assert one(con, "MATCH (:Utility {pwsid: 'NC0410020'})-[r:BUYS_FROM]->() RETURN count(r) AS n")["n"] == 1
    con.close()
    copy = tmp_path / "cut.rl"
    shutil.copy(STORE, copy)
    cut = relate.connect(str(copy))
    cut.execute(SALE.replace("MATCH p = (", "MATCH (").replace("-[:BUYS_FROM]->", "-[r:BUYS_FROM]->") + " DELETE r")
    after = [r["pwsid"] for r in cut.execute(QUERIES["call_list_one"], PARAMS).fetchall()]
    cut.close()
    assert len(after) == 76 and "NC0410020" not in after
    assert "list has 76 systems and Oak Island isn't on it" in DOC
