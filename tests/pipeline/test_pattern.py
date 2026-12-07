"""The "// pattern:" line on the call-list statements (pipeline/queries.py), which the page's #proof box shows.

It must name only labels and relationship types the store has, each of them used by the statement it sits
on, and as a comment it must change no row (relate-db here; relate-wasm in tests/web/calllist.test.mjs,
the CLI's MCP serve in tests/agent/test_mcp.py).
"""
from __future__ import annotations
import re

import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES

NAMES = ("call_list_one", "call_list_one_seg", "call_list_many")
ASHEBORO = "NC0026123001"


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def pattern(name):
    first, body = QUERIES[name].split("\n", 1)
    assert first.startswith("// pattern: "), f"{name} has no pattern line"
    return first[len("// pattern: "):], body


@pytest.mark.parametrize("name", NAMES)
def test_pattern_names_only_the_stores_labels_and_types(con, name):
    pat, body = pattern(name)
    labels = {r["label"] for r in con.execute("CALL db.labels() YIELD label RETURN label").fetchall()}
    types = {r["t"] for r in con.execute("CALL db.relationshipTypes() YIELD relationshipType AS t RETURN t").fetchall()}
    used_labels = set(re.findall(r"\(:(\w+)\)", pat))
    used_types = set(re.findall(r"\[:(\w+)\]", pat))
    assert used_labels and used_types
    assert used_labels <= labels, used_labels - labels
    assert used_types <= types, used_types - types
    for x in used_labels:
        assert f":{x}" in body, f"{name}'s pattern names :{x}, which the statement does not use"
    for t in used_types:
        assert f":{t}]" in body, f"{name}'s pattern names :{t}, which the statement does not use"


def _rows(con, cypher, params):
    return [dict(r) for r in con.execute(cypher, params).fetchall()]


def test_the_comment_changes_no_row(con):
    seg = con.execute("MATCH (:Outfall {id: $id})-[d:DISCHARGES_TO]->(s:Seg) RETURN s.id AS seg, d.km AS km, d.hours AS hours",
                      {"id": ASHEBORO}).fetchall()[0]
    cases = {
        "call_list_one": {"start_id": ASHEBORO, "include_emergency": False, "max_sales": 3},
        "call_list_one_seg": {"start_id": "pin:test", "seg_id": seg["seg"], "km": seg["km"], "hours": seg["hours"],
                              "velocity_missing": False, "missing_km": 0.0, "include_emergency": False, "max_sales": 3},
        "call_list_many": {"ids": [ASHEBORO, "NC0047384001"], "include_emergency": False, "max_sales": 3},
    }
    for name, params in cases.items():
        _, body = pattern(name)
        rows = _rows(con, QUERIES[name], params)
        assert rows and rows == _rows(con, body, params), name
