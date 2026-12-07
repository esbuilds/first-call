"""An independent check on the call list: a plain-Python walk of web/data/graph.json, with no
Relate and no Cypher, must give the same counts as the Cypher statement for every outfall.

The chain this closes: test_sweep pins web/data/sweep.json to call_list_one on the committed
store, and this file pins the same file to a breadth-first walk written separately. If the
Cypher and the walk ever disagree on an outfall, one of them is wrong and this test names it.

The walk: from the outfall's segment, every segment downstream over FLOWS_TO (no hop limit), the
utilities whose intakes draw from those segments (the river systems), then permanent BUYS_FROM
sales to active buyers, up to three deep (the buyers). People are SDWIS population served.
"""
from __future__ import annotations
import json
from collections import defaultdict, deque
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ASHEBORO = "NC0026123001"


@pytest.fixture(scope="module")
def oracle():
    g = json.loads((ROOT / "web/data/graph.json").read_text())
    nodes, rels = g["nodes"], g["rels"]
    util = {u["pwsid"]: u for u in nodes["Utility"]}
    start_seg = {r["a"]: r["b"] for r in rels["DISCHARGES_TO"]}
    down = defaultdict(list)
    for r in rels["FLOWS_TO"]:
        down[r["a"]].append(r["b"])
    operator = {r["b"]: r["a"] for r in rels["OPERATES"]}  # intake -> utility
    drawers = defaultdict(set)  # segment -> utilities with an intake on it
    for r in rels["DRAWS_FROM"]:
        drawers[r["b"]].add(operator[r["a"]])
    buyers_of = defaultdict(list)  # seller -> buyers on a permanent sale
    for r in rels["BUYS_FROM"]:
        if r["p"].get("availability") == "P":
            buyers_of[r["b"]].append(r["a"])

    def walk(outfall_id):
        seen, queue = {start_seg[outfall_id]}, deque([start_seg[outfall_id]])
        while queue:
            for t in down[queue.popleft()]:
                if t not in seen:
                    seen.add(t)
                    queue.append(t)
        river = set().union(*(drawers[s] for s in seen))
        reached, frontier = set(river), set(river)
        for _ in range(3):
            frontier = {b for u in frontier for b in buyers_of[u] if util[b].get("active") and b not in reached}
            reached |= frontier
        return river, reached - river

    people = lambda ids: sum(util[p].get("population") or 0 for p in ids)
    swept = [o["id"] for o in nodes["Outfall"] if not o["stormwater"] and o["id"] in start_seg]
    notice = {r["b"] for r in rels["NAMED"]}
    return walk, people, swept, notice


def say(capsys, line):
    # Printed even under -q, so the README can quote what a judge sees.
    with capsys.disabled():
        print(f"\n{line}")


def test_oracle_agrees_with_the_cypher_sweep_on_every_outfall(oracle, capsys):
    walk, people, swept, _ = oracle
    sweep = json.loads((ROOT / "web/data/sweep.json").read_text())["outfalls"]
    assert sorted(swept) == sorted(row["id"] for row in sweep), "the oracle and the sweep cover different outfalls"
    assert len(sweep) == 759
    bad = []
    for row in sweep:
        river, buyers = walk(row["id"])
        got = (len(river), people(river), len(buyers), people(buyers))
        if got != (row["river"], row["river_people"], row["buyers"], row["buyer_people"]):
            bad.append((row["id"], got))
    say(capsys, f"{len(sweep) - len(bad)} of {len(sweep)} outfalls agree with call_list_one")
    assert not bad, f"{len(bad)} outfalls where the plain walk and call_list_one disagree, first: {bad[:3]}"


def test_oracle_reproduces_asheboro_and_the_notice(oracle, capsys):
    walk, people, _, notice = oracle
    river, buyers = walk(ASHEBORO)
    say(capsys, f"Asheboro: {len(river & notice)} of {len(notice)} notice systems; "
                f"{len(river | buyers)} systems, {people(river | buyers):,} people")
    assert river == notice, "the river walk should name exactly the ten systems in the July 22 notice"
    assert (len(river), len(buyers), people(river | buyers)) == (10, 67, 1_322_885)
