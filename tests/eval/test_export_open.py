"""tools/export_open.py: the open-weights section's data, from eval/open/results/ (no model, no weights)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import export_open  # noqa: E402


def test_export_keeps_every_line_and_the_list_each_graph_run_composed():
    data = export_open.export()
    rows = [json.loads(x) for x in (ROOT / "eval/open/results/rows.jsonl").read_text().splitlines() if x.strip()]
    assert len(data["rows"]) == len(rows) == 19
    assert [r["status"] for r in data["rows"]].count("error") == 1
    for r, rec in zip(data["rows"], rows):
        assert (r["event"], r["arm"], r["run"]) == (rec["event"], rec["arm"], rec["run"])
        assert r["transcript"] == f"eval/open/results/{rec['transcript']}"
        if rec["arm"] == "graph" and rec["rows_grade"] is not None:
            assert len(r["list"]["pwsids"]) == rec["rows_grade"]["answered"]
            assert r["list"]["args"].get("start_id") == rec["outfall"]
        else:
            assert r["list"] is None


def test_the_pre_registration_maps_to_the_pushed_commit_with_the_same_tree():
    data = export_open.export()
    assert data["prereg"] == [{"recorded": "1ebf3a35c4e52e3ff8552b228e571df4499eb118",
                               "public": "8d408934b874a9167c194194791736140166db5a"}]
    try:
        trees = subprocess.run(["git", "rev-parse", "1ebf3a3^{tree}", "8d40893^{tree}"], cwd=ROOT, capture_output=True,
                               text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git or the pushed commit is not available here")
    assert trees[0] == trees[1]


def test_an_unmapped_pre_registration_is_refused(tmp_path):
    src = ROOT / "eval/open/results"
    for name in ("rows.jsonl", "setup.json"):
        (tmp_path / name).write_text((src / name).read_text())
    (tmp_path / "transcripts").symlink_to(src / "transcripts")
    lines = [json.loads(x) for x in (tmp_path / "rows.jsonl").read_text().splitlines()]
    lines[0]["prereg_commit"] = "ffff" * 10
    (tmp_path / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in lines))
    with pytest.raises(ValueError, match="no public commit"):
        export_open.export(tmp_path)


def test_the_committed_data_is_the_export():
    committed = json.loads((ROOT / "web/data/eval-open.json").read_text())
    assert committed == export_open.export()
