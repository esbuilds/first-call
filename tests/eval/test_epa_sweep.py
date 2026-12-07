"""The README's "all 879 sale records in the graph" matched EPA: recomputed from the committed Dec 2 sweep
(eval/second/epa-sweep-2026-12-02.json, EPA's responses as sent) and web/data/graph.json, with no network."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import epa_sweep  # noqa: E402

SWEEP = ROOT / "eval/second/epa-sweep-2026-12-02.json"


def test_every_sale_record_in_the_graph_is_on_epas_record():
    graph = json.loads((ROOT / "web/data/graph.json").read_text())
    live = json.loads(SWEEP.read_text())
    assert len(live) == len({b for _, b in epa_sweep.sales(graph)}) == 340  # one response per seller
    ok, total, off, missing = epa_sweep.tally(graph, live)
    assert (ok, total, off, missing) == (879, 879, [], [])
    readme = (ROOT / "README.md").read_text()
    assert f"all {ok}" in readme and "sale records in the graph" in readme


def test_the_tally_can_say_no():
    graph = {"rels": {"BUYS_FROM": [{"a": "NC1", "b": "NC2"}, {"a": "NC3", "b": "NC2"}]}}
    row = {"facility_type_code": "CC", "facility_activity_code": "A", "pws_activity_code": "A"}
    live = {"NC2": [dict(row, pwsid="NC1"), dict(row, pwsid="NC3", facility_activity_code="I"), dict(row, pwsid="NC4")]}
    assert epa_sweep.tally(graph, live) == (1, 2, [("NC3", "NC2")], [("NC4", "NC2")])
