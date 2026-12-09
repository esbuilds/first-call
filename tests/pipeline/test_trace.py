"""trace_candidates and trace_next (pipeline/queries.py): river samples narrow the outfalls above a tap.

The reference is brute force from each outfall reach's own downstream set (one ANY SHORTEST expand per
reach). Every non-stormwater outfall above the start takes a turn as the hidden answer and the loop is
answered truthfully from its downstream set. Sources that get the same answers share a state, so the
engine runs once per node of the decision tree, and at every node its split and candidates must equal
the brute count.
"""
from __future__ import annotations
import json
import subprocess
from pathlib import Path

import pytest
import relate

from pipeline.build_store import STORE
from pipeline.queries import QUERIES, shipped_before

ROOT = Path(__file__).resolve().parents[2]
ASHEBORO = "NC0026123001"
LOCK1 = "s8834932"  # the lowest intake reach on the river: Cape Fear at Lock 1
KINGS_BLUFF = "s8831848"  # Oak Island's (NC0410020) only intake reach, through its sellers
HAW = "s8898016"  # Haw River just above the confluence: the first sample from both starts
REACHES = """MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg) WHERE NOT o.stormwater
WITH s0, collect(o.id) AS outfalls
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(m:Seg)
RETURN s0.id AS seg, outfalls, collect(m.id) AS down"""


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="module")
def world(con):
    """{reach: (outfalls, downstream set)}, plus every Seg's river km for the tie-break."""
    reaches = {r["seg"]: (r["outfalls"], set(r["down"])) for r in con.execute(REACHES, {}).fetchall()}
    km = {r["id"]: r["km"] for r in con.execute("MATCH (s:Seg) RETURN s.id AS id, s.river_km_to_mouth AS km", {}).fetchall()}
    return reaches, km


def run(con, name, within, found, clear):
    return [dict(r) for r in con.execute(QUERIES[name], {"within": within, "found": found, "clear": clear}).fetchall()]


def brute(world, within, found, clear):
    """(candidate reaches, n, best next sample or None, its tie or None) by hand, ordered as trace_next orders.
    best and tie are (score, km, reach, above); a tie splits as evenly into a different set of candidate reaches."""
    reaches, km = world
    cand = {s: o for s, (o, d) in reaches.items()
            if any(x in d for x in within) and all(x in d for x in found) and not any(x in d for x in clear)}
    n = sum(len(o) for o in cand.values())
    above, ups = {}, {}
    for s, o in cand.items():
        for m in reaches[s][1]:
            above[m] = above.get(m, 0) + len(o)
            ups.setdefault(m, set()).add(s)
    split = sorted((abs(2 * a - n), km[m] if km[m] is not None else float("inf"), m, a) for m, a in above.items() if a < n)
    if not split:
        return cand, n, None, None
    best = split[0]
    tie = next((x for x in split if x[0] == best[0] and ups[x[2]] != ups[best[2]]), None)
    return cand, n, best, tie


def test_one_shared_filter():
    a, b = QUERIES["trace_candidates"], QUERIES["trace_next"]
    assert a.split("\n")[0] == b.split("\n")[0] == "// pattern: (:Outfall)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{0,200}(:Seg)"
    head = a[: a.index("RETURN")]
    assert b.startswith(head) and head.count("ANY SHORTEST") == 3
    assert "((" not in a + b  # no group-variable quantified path (it hangs on relate-wasm 1.1.0)


def test_step_one_from_lock1_matches_a_per_outfall_count(con, world):
    [r] = run(con, "trace_next", [LOCK1], [], [])
    assert (r["sample"], r["name"], r["n"], r["above"], r["rest"]) == (HAW, "Haw River", 610, 381, 229)
    reaches, _ = world
    per_outfall = sum(len(o) for o, d in reaches.values() if LOCK1 in d and HAW in d)
    assert per_outfall == 381


def trace(con, within, down):
    """Answer trace_next truthfully from one source's downstream set; [(sample, n, above, found)], final rows."""
    found, clear, steps = [], [], []
    while rows := run(con, "trace_next", within, found, clear):
        r = rows[0]
        hit = r["sample"] in down
        (found if hit else clear).append(r["sample"])
        steps.append((r["sample"], r["n"], r["above"], hit))
    return steps, run(con, "trace_candidates", within, found, clear)


@pytest.mark.parametrize("within", [[LOCK1], [KINGS_BLUFF]], ids=["lock1", "oak_island"])
def test_asheboro_in_nine_samples(con, world, within):
    steps, fin = trace(con, within, world[0]["s8869838"][1])
    left = [n for _, n, _, _ in steps] + [len(fin[0]["outfalls"])]
    assert left[0] == (610 if within == [LOCK1] else 609)
    assert left[1:] == [229 if within == [LOCK1] else 228, 132, 65, 29, 19, 9, 5, 3, 2]
    assert steps[0][0] == HAW and not steps[0][3]
    assert [(r["seg"], r["name"], sorted(r["outfalls"])) for r in fin] == [("s8869838", "Hasketts Creek", [ASHEBORO, "NCL026123"])]


def test_every_source_ends_on_its_own_reach(con, world):
    """Every outfall above Lock 1 as the hidden answer: the engine matches brute force at every step, the loop
    ends with all candidates on one reach, and that reach holds the source. Pins the most samples any source needs."""
    reaches, _ = world
    sources = [s for s, (o, d) in reaches.items() if LOCK1 in d]
    assert sum(len(reaches[s][0]) for s in sources) == 610
    ties = 0
    seen = {}  # (found, clear) -> engine's next sample row, or None
    samples = {}
    for src in sources:
        down = reaches[src][1]
        found, clear = [], []
        while True:
            key = (tuple(found), tuple(clear))
            if key not in seen:
                rows = run(con, "trace_next", [LOCK1], found, clear)
                cand, n, best, tie = brute(world, [LOCK1], found, clear)
                if best is None:
                    assert rows == []
                    assert [r["seg"] for r in run(con, "trace_candidates", [LOCK1], found, clear)] == list(cand)
                else:
                    r = rows[0]
                    assert (r["sample"], r["above"], r["n"], r["tie"]) == (best[2], best[3], n, tie and tie[2]), key
                    ties += tie is not None
                seen[key] = rows[0]["sample"] if rows else None
            m = seen[key]
            if m is None:
                break
            (found if m in down else clear).append(m)
        cand, _, _, _ = brute(world, [LOCK1], found, clear)
        assert list(cand) == [src]
        samples[src] = len(found) + len(clear)
    per_outfall = sorted(samples[s] for s in sources for _ in reaches[s][0])
    assert (per_outfall[0], per_outfall[len(per_outfall) // 2], per_outfall[-1]) == (6, 9, 14)
    assert ties > 0  # the tie column is exercised, not always null


def test_new_keys_only():
    """queries.json gains the trace keys and nothing else changes (wave 5 contract)."""
    try:
        base = json.loads(subprocess.run(["git", "show", "4a01849:agent/queries.json"], cwd=ROOT, capture_output=True,
                                         text=True, check=True).stdout)
    except (OSError, subprocess.CalledProcessError):
        # the public repo has no private history; test_watch_queries pins those keys by sha256 instead
        pytest.skip("commit 4a01849 is not in this clone")
    now = json.loads((ROOT / "agent" / "queries.json").read_text())
    # call_list_one(_seg) changed on 2026-12-08 by two edits; undone (shipped_before), every byte is 4a01849's
    assert {k: shipped_before(now[k]) for k in base} == base
    assert {"trace_candidates", "trace_next", "trace_down"} <= set(now) - set(base)
    assert now == QUERIES


def test_oak_island_first_sample_ties_the_new_hope(con):
    [r] = run(con, "trace_next", [KINGS_BLUFF], [], [])
    assert (r["sample"], r["above"], r["n"], r["tie"], r["tie_name"]) == (HAW, 381, 609, "s8897974", "New Hope River")
    assert (r["gauge"], r["gauge_name"]) == ("02098206", "Haw River near Moncure")


def test_trace_down_is_the_reaches_below_the_outfall(con, world):
    [r] = [dict(x) for x in con.execute(QUERIES["trace_down"], {"start_id": ASHEBORO}).fetchall()]
    assert set(r["down"]) == world[0]["s8869838"][1]
