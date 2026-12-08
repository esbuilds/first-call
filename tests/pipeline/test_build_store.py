from __future__ import annotations
import json

import pytest
import relate
from test_intakes import NOTICE as NOTICE_INTAKES

from pipeline.build_store import NOTICE, NOTICE_PWSIDS, STORE, WEB_DATA, simplify, write_store
from pipeline.queries import call_list

ASHEBORO = "NC0026123001"
# Node and relationship totals of the built store. Notice adds 1 node and 11 relationships
# (10 NAMED, 1 ABOUT) to the 11,850 / 12,987 that the store had before Wave 1.
NODES, RELS = 12_874, 19_046  # 19,044 before Harris Lake S01 and S02 snapped (wave 6)

TINY = {
    "load": {"indexes": [], "nodes": {"Seg": "UNWIND $rows AS r CREATE (n:Seg) SET n = r"}, "rels": {}},
    "nodes": {"Seg": [{"id": "a"}, {"id": "b"}]},
    "rels": {},
}


def test_write_store_leaves_the_agent_work_copy_alone(tmp_path):
    # make agent keeps saved Runs in <store>.work.rl; a rebuild must never touch it.
    store = tmp_path / "first-call.rl"
    work = tmp_path / "first-call.work.rl"
    work.write_bytes(b"\x07sentinel")
    counted = write_store(TINY, store, lambda con: con.execute("MATCH (n:Seg) RETURN count(n) AS n").fetchone()["n"])
    assert counted == 2
    assert work.read_bytes() == b"\x07sentinel"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["first-call.rl", "first-call.work.rl"]  # no build file left
    con = relate.connect(str(store), read_only=True)
    assert con.execute("MATCH (n:Seg) RETURN count(n) AS n").fetchone()["n"] == 2
    con.close()


def test_simplify_keeps_ends_and_corners():
    line = [[0, 0], [1, 0.00001], [2, -0.00001], [3, 0], [3, 1], [3, 2]]
    # Points within tol of the straight run go; the corner at (3, 0) and both ends stay.
    assert simplify(line, 0.001) == [[0, 0], [3, 0], [3, 2]]
    # Zero tolerance keeps every point off the line; (3, 1) sits exactly on (3, 0)-(3, 2) and goes.
    assert simplify(line, 0.0) == line[:4] + line[5:]
    assert simplify([[0, 0], [1, 1]], 5) == [[0, 0], [1, 1]]
    assert simplify([[0, 0], [1, 5], [0, 0]], 0.1) == [[0, 0], [1, 5], [0, 0]]  # closed loop keeps its far point


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def count(con, q):
    return con.execute(q).fetchone()["n"]


def test_notice_node_and_edges(con):
    row = con.execute("MATCH (n:Notice {id: 'deq-2026-07-22-asheboro'}) RETURN n.date AS date, n.title AS title, "
                      "n.url AS url").fetchone()
    assert row["date"] == "2026-07-22"
    assert row["title"] == "DEQ notifies water systems of elevated 1,4-dioxane levels in Asheboro's wastewater"
    assert row["url"] == ("https://www.deq.nc.gov/news/press-releases/2026/07/22/"
                          "deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater")
    named = {r["pwsid"] for r in con.execute("MATCH (:Notice)-[:NAMED]->(u:Utility) RETURN u.pwsid AS pwsid").fetchall()}
    assert named == set(NOTICE_PWSIDS) and len(NOTICE_PWSIDS) == 10
    about = con.execute("MATCH (:Notice)-[:ABOUT]->(o:Outfall) RETURN o.id AS id").fetchall()
    assert [r["id"] for r in about] == [ASHEBORO]
    assert count(con, "MATCH (n:Notice) RETURN count(n) AS n") == 1


def test_notice_pwsids_are_the_intake_notice_systems():
    intake_pwsids = {iid.split("-")[0] for iid in NOTICE_INTAKES.values()}
    assert set(NOTICE_PWSIDS) == intake_pwsids
    assert NOTICE["id"] == "deq-2026-07-22-asheboro"


def test_every_node_key_is_a_uniqueness_constraint(con):
    graph = json.loads((WEB_DATA / "graph.json").read_text())
    keys = graph["schema"]["nodes"]
    assert "CREATE CONSTRAINT notice_id IF NOT EXISTS FOR (n:Notice) REQUIRE n.id IS UNIQUE" in graph["load"]["indexes"]
    got = {(r["labelsOrTypes"][0], r["properties"][0]) for r in con.execute("SHOW CONSTRAINTS").fetchall()
           if r["type"] == "NODE_PROPERTY_UNIQUENESS"}
    assert got == set(keys.items()) and len(keys) == 9
    # what the constraint is for: a duplicated key fails the load instead of doubling a system's rows
    dup = relate.connect(":memory:")
    for q in graph["load"]["indexes"]:
        dup.execute(q)
    with pytest.raises(Exception, match="ConstraintValidationFailed"):
        dup.execute(graph["load"]["nodes"]["Utility"], {"rows": [{"pwsid": "NC0000000"}, {"pwsid": "NC0000000"}]})


def test_counts_in_graph_json_match_the_store(con):
    graph = json.loads((WEB_DATA / "graph.json").read_text())
    labels = graph["schema"]["nodes"]
    rel_types = graph["schema"]["rels"]
    expected_nodes = sum(count(con, f"MATCH (n:{label}) RETURN count(n) AS n") for label in labels)
    expected_rels = sum(count(con, f"MATCH ()-[r:{t}]->() RETURN count(r) AS n") for t in rel_types)
    assert graph["counts"] == {"nodes": expected_nodes, "relationships": expected_rels}
    assert graph["counts"] == {"nodes": NODES, "relationships": RELS}


def test_every_asheboro_call_list_system_has_a_phone(con):
    rows = call_list(con, ASHEBORO)["rows"]
    assert len(rows) == 77
    missing = [r["pwsid"] for r in rows
               if not con.execute("MATCH (u:Utility {pwsid: $p}) RETURN u.phone AS phone", {"p": r["pwsid"]})
               .fetchone()["phone"]]
    assert missing == []


def test_sanford_phone_in_store_and_utilities_json(con):
    assert con.execute("MATCH (u:Utility {pwsid: 'NC0353010'}) RETURN u.phone AS phone").fetchone()["phone"] \
        == "(919) 777-1800"
    utilities = {u["pwsid"]: u for u in json.loads((WEB_DATA / "utilities.json").read_text())}
    assert utilities["NC0353010"]["phone"] == "(919) 777-1800"
