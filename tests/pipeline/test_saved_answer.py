"""The saved answer in web/index.html (pipeline/saved_answer.py) must be what the committed store returns.

The page shows it at first paint and only then reruns call_list_one in the tab, so a stale block would
put the wrong answer on screen for the first second. This fails before that can ship.
"""
from __future__ import annotations
import pytest
import relate

from pipeline.build_store import STORE
from pipeline.saved_answer import answer_rows, graph_sha, shipped


@pytest.fixture(scope="module")
def saved():
    return shipped()


def test_saved_answer_matches_the_store(saved):
    con = relate.connect(str(STORE), read_only=True)
    try:
        rows = answer_rows(con)
    finally:
        con.close()
    assert saved["rows"] == rows, "web/index.html's saved answer is stale: run make store (or python -m pipeline.saved_answer)"
    assert saved["systems"] == len(rows)
    assert saved["people"] == sum(r["people"] or 0 for r in rows)


def test_saved_answer_names_the_shipped_graph(saved):
    assert saved["graph_sha256"] == graph_sha(), "web/index.html's saved answer was built from another graph.json: run make store"


def test_saved_answer_is_the_asheboro_headline(saved):
    assert (saved["start_id"], saved["systems"], saved["people"]) == ("NC0026123001", 77, 1322885)
    assert sum(r["kind"] == "intake" for r in saved["rows"]) == 10
    assert len({r["pwsid"] for r in saved["rows"]}) == 77
