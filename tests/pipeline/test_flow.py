"""The flow clock (pipeline/flow.py, QUERIES clock_at): the method, its Elk River gate, and the store."""
from __future__ import annotations
import json
from pathlib import Path

import pytest
import relate

from pipeline import flow, replay
from pipeline.build_store import STORE
from pipeline.queries import QUERIES, call_list

ROOT = Path(__file__).resolve().parents[2]
ASHEBORO = "NC0026123001"
SANFORD = "NC0353010"


def test_factor_is_one_at_mean_flow_and_grows_as_flow_drops():
    assert flow.factor(1.0, 1400, 1434) == pytest.approx(1.0)
    assert flow.factor(0.2, 1400, 1434) > flow.factor(0.5, 1400, 1434) > 1 > flow.factor(2.0, 1400, 1434)


def test_elk_river_gate_louisville_near_usgs_day_8():
    # USGS first measured the chemical at Louisville about day 8; mean flow says 10.6 days. The flow
    # clock steps through the January 2014 gauge readings in Relate, with nothing fitted to the answer.
    rows, at = replay.run_flow()
    louisville = next(r for r in rows if r["pwsid"] == "KY0560258")
    assert louisville["hours"] / 24 == pytest.approx(10.56, abs=0.05)
    assert 7.5 < at["KY0560258"] / 24 < 8.5


@pytest.fixture(scope="module")
def con():
    c = relate.connect(str(STORE), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="module")
def graph():
    return json.loads((ROOT / "web" / "data" / "graph.json").read_text())


def test_seg_gix_is_its_gauged_by_gauge(con):
    rows = con.execute("MATCH (s:Seg)-[:GAUGED_BY]->(g:Gauge) RETURN s.gix AS gix, g.ix AS ix").fetchall()
    assert rows and all(r["gix"] == r["ix"] for r in rows)
    loose = con.execute("MATCH (s:Seg) WHERE s.gix IS NOT NULL AND NOT (s)-[:GAUGED_BY]->() RETURN count(s) AS n").fetchall()
    assert loose[0]["n"] == 0


def test_every_gauge_has_a_reading_for_every_day(con):
    want = sum(len(flow.days(a, b)) for a, b in flow.WINDOWS)
    rows = con.execute("MATCH (g:Gauge)-[:READ]->(r:Reading) RETURN g.site AS site, count(r) AS n").fetchall()
    assert len(rows) == len(flow.GAUGES) and all(r["n"] == want for r in rows)


def _oracle(graph, path_segs, d_hours, date):
    """The day-stepped clock in plain Python over graph.json: no Relate, no Cypher."""
    gix = {s["id"]: s["gix"] for s in graph["nodes"]["Seg"]}
    by_gauge = {}
    for g in graph["nodes"]["Gauge"]:
        rs = sorted((r for r in graph["nodes"]["Reading"] if r["id"].startswith(g["site"] + ":") and r["date"] >= date),
                    key=lambda r: r["date"])
        by_gauge[g["ix"]] = [r["factor"] for r in rs]
    hours = {(e["a"], e["b"]): e["p"]["hours"] for e in graph["rels"]["FLOWS_TO"]}

    def f(seg, t):
        fs = by_gauge[gix[seg]]
        return fs[min(int(t // 24), len(fs) - 1)]

    t = 0.0 if d_hours == 0 else d_hours * f(path_segs[0], 0.0)
    for a, b in zip(path_segs, path_segs[1:]):
        h = hours[(a, b)]
        if h:
            t += h * f(b, t)
    return t


@pytest.mark.parametrize("date", ["2026-07-10", "2026-11-24"])
def test_clock_at_matches_the_call_list_and_a_python_oracle(con, graph, date):
    cl = call_list(con, ASHEBORO)
    river = {r["pwsid"]: r for r in cl["rows"] if r["kind"] == "intake"}
    clock = {r["pwsid"]: r for r in con.execute(QUERIES["clock_at"], {"start_id": ASHEBORO, "date": date}).fetchall()}
    assert set(clock) == set(river)
    d_hours = next(e["p"]["hours"] for e in graph["rels"]["DISCHARGES_TO"] if e["a"] == ASHEBORO)
    for pwsid, row in river.items():
        if row["hours"] is not None:  # None on tidal rows, where the page shows no estimate
            assert clock[pwsid]["hours"] == pytest.approx(row["hours"], abs=1e-6)
        segs = row["path"][1:-2]  # [start_id, segs..., intake id, pwsid]
        assert clock[pwsid]["hours_at"] == pytest.approx(_oracle(graph, segs, d_hours, date), rel=1e-9), pwsid


def test_sanford_at_july_flows(con):
    # Mean flow says 110 h. At the flows USGS recorded from July 10, 2026, about 285 h (11.9 days).
    row = next(r for r in con.execute(QUERIES["clock_at"], {"start_id": ASHEBORO, "date": "2026-07-10"}).fetchall()
               if r["pwsid"] == SANFORD)
    assert row["hours"] == pytest.approx(109.94, abs=0.01)
    assert row["hours_at"] == pytest.approx(284.5, abs=0.5)
