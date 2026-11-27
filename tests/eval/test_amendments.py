"""The Nov 27 pre-registration amendments: committed truth, notice recall, the flat arm's join depth."""
import json
from collections import defaultdict, deque

import pytest

from eval import grade, harness, report, truth
from tests.eval.test_eval import EVENTS, ROOT, fixture_rows, git, repo, set_option  # noqa: F401 (repo is a fixture)

RAW = ROOT / "data" / "raw"


def test_committed_truth_equals_the_store_and_pins_the_counts():
    t = truth.committed()
    assert t == truth.all_truth()
    assert [len(t[e]["pwsids"]) for e in EVENTS] == [77, 14, 78]
    assert len(t["asheboro"]["notice"]) == 10 and set(t["asheboro"]["notice"]) <= set(t["asheboro"]["pwsids"])
    assert t["chemours"]["notice"] == [] and t["osborne"]["notice"] == []


def test_notice_recall_is_graded_against_the_notice_and_blank_without_one():
    t = truth.committed()["asheboro"]
    text = "```json\n" + json.dumps({"pwsids": t["notice"][:7] + ["NC9999999"], "raleigh_reached": False, "first_system": "x"}) + "\n```"
    s = grade.grade(text, t)
    assert (s["notice"], s["notice_hit"], s["notice_recall"]) == (10, 7, 0.7)
    assert grade.grade(text, truth.committed()["chemours"])["notice_recall"] is None
    assert grade.grade(None, t)["notice_recall"] == 0.0


def test_report_shows_notice_recall_beside_rows_and_medians():
    rows = fixture_rows()
    for r in rows:
        r.update(notice=10 if r["event"] == "asheboro" else 0, notice_hit=6 if r["arm"] == "flat" else 10)
        r["notice_recall"] = r["notice_hit"] / 10 if r["notice"] else None
    text = report.render(rows, EVENTS, "b")
    assert "| $1.20 | 0.60 |" in text and "| $0.30 | 1.00 |" in text  # asheboro medians, flat then relate
    assert "| 6/10 |" in text and "| ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  |" in text
    assert report.verdict(rows, EVENTS)["passed"] is True  # the outside measure leaves the pass line alone


def test_a_live_run_is_refused_when_the_committed_truth_differs_from_the_store(repo):  # noqa: F811
    set_option(repo, "b")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "prereg")
    assert harness.check_prereg(repo)["miss_option"] == "b"
    p = repo / "eval" / "truth.json"
    t = json.loads(p.read_text())
    t["asheboro"]["pwsids"].pop()
    p.write_text(truth.dumps(t))
    git(repo, "commit", "-q", "-am", "a hand edit")
    with pytest.raises(harness.Refused, match="does not match"):
        harness.check_prereg(repo)


@pytest.mark.skipif(not (RAW / "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson").exists(), reason="data/raw is not committed")
def test_the_flat_arms_join_depth_stated_in_the_preregistration():
    from pipeline.nhd import bridge_gaps, downstream_edges, load_reaches

    reaches = load_reaches(RAW / "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson")
    comid = {f["properties"]["identifier"]: int(f["properties"]["comid"])
             for f in json.loads((RAW / "nldi_npdes_UT_8832748.geojson").read_text())["features"]}
    edges = downstream_edges(reaches)
    down = defaultdict(list)
    for a, b in edges + bridge_gaps(reaches, edges):
        down[a].append(b)

    def walk(outfall):
        depth = {comid[outfall]: 0}
        todo = deque(depth)
        while todo:
            u = todo.popleft()
            for v in down[u]:
                if v not in depth:
                    depth[v] = depth[u] + 1
                    todo.append(v)
        return len(depth), max(depth.values())

    assert [walk(o) for o in ("NC0026123001", "NC0003573002", "NC0047384001")] == [(621, 463), (252, 193), (625, 448)]
    text = (ROOT / harness.PREREG).read_text()
    assert "621 flowlines lie downstream and the farthest is 463 joins away" in text and "40 tool calls" in text
