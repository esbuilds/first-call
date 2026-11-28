"""tools/export_eval.py: the board's data from a results folder (here, a dry run in a temp folder)."""
import json
import sys
from pathlib import Path

import pytest

from eval import harness

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import export_eval  # noqa: E402


def test_export_keeps_the_words_the_harness_graded_and_picks_the_median_run(tmp_path):
    rows = harness.run_session(harness.ScriptedClient(), "dry-run", tmp_path, stub=True, schema_only=True, log=lambda s: None)
    data = export_eval.export(tmp_path, dry_run=True)
    assert len(data["rows"]) == len(rows) == 27 and data["dry_run"] and data["arms"] == ["flat", "relate", "relate-schema-only"]
    by_key = {(r["event"], r["arm"], r["run"]): r for r in rows}
    for r in data["rows"]:
        h = by_key[(r["event"], r["arm"], r["run"])]
        assert r["words"].startswith("Scripted stub answer.") and r["transcript"] is None
        assert r["harness"] == {k: h[k] for k in export_eval.GRADE_KEYS}
    assert set(data["median_run"].values()) == {2}  # three equal runs: the middle one
    cell = [{"status": "ok", "recall": x, "run": i} for i, x in ((1, 0.9), (2, 0.1), (3, 0.5))] + [{"status": "error", "recall": 0, "run": 4}]
    assert export_eval.median_run(cell) == 3


def test_the_committed_board_data_is_a_labelled_dry_run_or_a_live_set():
    data = json.loads((ROOT / "web" / "data" / "eval.json").read_text())
    if data["dry_run"]:
        assert all(r["words"].startswith("Scripted stub answer.") and r["prereg_commit"] is None for r in data["rows"])
    else:
        assert all(r["prereg_commit"] and r["prereg_public"] == export_eval.PUBLIC_COMMIT[r["prereg_commit"]] and r["transcript"] for r in data["rows"])


def test_live_rows_link_the_public_commit_and_unmapped_ones_are_refused(tmp_path):
    rows = harness.run_session(harness.ScriptedClient(), "pilot", tmp_path, stub=False, schema_only=False, log=lambda s: None)
    assert export_eval.PUBLIC_COMMIT == {"d45fdbc5a7179ba56245e5ca405990d77a85634f": "6f60168be92c9d120ad7daae388a77396b8c6426"}
    path = tmp_path / "rows.jsonl"
    for commit, ok in ((None, False), ("ffff" * 10, False), ("d45fdbc5a7179ba56245e5ca405990d77a85634f", True)):
        path.write_text("".join(json.dumps({**r, "prereg_commit": commit, "started_at": f"2026-11-27T15:3{i}:00+00:00"}) + "\n" for i, r in enumerate(rows)))
        if not ok:
            with pytest.raises(ValueError, match="no public commit"):
                export_eval.export(tmp_path, dry_run=False, rel_to=tmp_path)
            continue
        data = export_eval.export(tmp_path, dry_run=False, rel_to=tmp_path)
        assert data["prereg_commits"] == [{"recorded": commit, "public": "6f60168be92c9d120ad7daae388a77396b8c6426",
                                           "pushed_at": "2026-11-27T15:28:15+00:00", "pushed_before_rows": True}]
        assert all(r["prereg_public"] == "6f60168be92c9d120ad7daae388a77396b8c6426" and r["transcript"].startswith("transcripts/") for r in data["rows"])

    # One row that started before the push (10:20 Eastern is 15:20 UTC) takes "before the first live row" off the page.
    path.write_text("".join(json.dumps({**r, "prereg_commit": commit, "started_at": "2026-11-27T10:20:00-05:00" if i == 1 else "2026-11-27T15:40:00+00:00"}) + "\n"
                            for i, r in enumerate(rows)))
    assert export_eval.export(tmp_path, dry_run=False, rel_to=tmp_path)["prereg_commits"][0]["pushed_before_rows"] is False
