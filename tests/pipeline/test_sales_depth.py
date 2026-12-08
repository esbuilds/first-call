"""Asheboro's call list at sales depth 0 to 5 (README, "Reading the numbers honestly").

call_list_one bounds the sales chain at {0,3}; depths 4 and 5 run a copy with only that bound raised to
{0,5}, built here so pipeline/queries.py stays as it is.
"""
from __future__ import annotations
import sys
from pathlib import Path

import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import sales_depth  # noqa: E402

ASHEBORO = "NC0026123001"
PINNED = [(0, 10, 806_849), (1, 50, 1_216_155), (2, 75, 1_322_339),
          (3, 77, 1_322_885), (4, 77, 1_322_885), (5, 77, 1_322_885)]


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


def run(con, statement, depth):
    rows = [dict(r) for r in con.execute(statement, {"start_id": ASHEBORO, "include_emergency": False,
                                                     "max_sales": depth}).fetchall()]
    return len(rows), sum(r["people"] or 0 for r in rows), {r["pwsid"] for r in rows}


@pytest.mark.parametrize("depth,systems,people", PINNED)
def test_asheboro_at_each_sales_depth(con, depth, systems, people):
    statement = QUERIES["call_list_one"]
    deep = sales_depth.deep_statement()  # only the sales chain's bound raised, {0,3} to {0,5}
    assert deep.replace(sales_depth.BOUND5, sales_depth.BOUND3) == statement
    n, p, pwsids = run(con, deep, depth)
    assert (n, p) == (systems, people)
    if depth <= 3:  # the shipped statement gives the same systems at the depths it can reach
        assert run(con, statement, depth)[2] == pwsids


def test_depth_4_and_5_add_no_system(con):
    deep = sales_depth.deep_statement()
    assert run(con, deep, 5)[2] == run(con, QUERIES["call_list_one"], 3)[2]


def test_readme_carries_the_scripts_table(con):
    rows = sales_depth.rows(con)
    assert rows == PINNED
    assert sales_depth.table(rows) in (ROOT / "docs" / "numbers.md").read_text()  # moved from the README
