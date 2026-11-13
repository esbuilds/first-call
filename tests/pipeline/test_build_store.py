import relate

from pipeline.build_store import simplify, write_store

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
