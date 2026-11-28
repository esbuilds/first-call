"""Write web/data/eval.json, the data behind web/eval.html, from the eval's rows and transcripts.

    .venv/bin/python tools/export_eval.py             from eval/results/full (the live rows)
    .venv/bin/python tools/export_eval.py --from DIR  from another results folder holding rows.jsonl
    .venv/bin/python tools/export_eval.py --dry-run   runs the scripted stub (no API calls) and exports
                                                      that; the page labels it as dry-run data

Per run it keeps what the harness measured (arm, status, tool calls, tokens, prereg commit, the
transcript's path) and the model's final words as recorded. It keeps the harness's grade only so
tests can hold the page's own grade to it: the page grades the words again in the tab and shows
its own result.
"""
import argparse
import json
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval import harness, report, truth  # noqa: E402

OUT = ROOT / "web" / "data" / "eval.json"
ARMS = ("flat", "relate", "relate-schema-only")
# Rows record the local commit of eval/PREREGISTRATION.md (harness.check_prereg). GitHub never sees local
# commits: its main is the squashed publish branch. Each pre-registration commit a row may carry maps to the
# pushed commit with the identical tree (checked when the mapping was added: tree 0bb5dae on both,
# PREREGISTRATION.md blob 79da0e0), so the board can link a page GitHub serves.
PUBLIC_COMMIT = {"d45fdbc5a7179ba56245e5ca405990d77a85634f": "6f60168be92c9d120ad7daae388a77396b8c6426"}
# When GitHub received each public commit on main, from its own record (repos/esbuilds/first-call/activity).
# The board says "before the first live row" only when every row started after this.
PUSHED_AT = {"6f60168be92c9d120ad7daae388a77396b8c6426": "2026-11-27T15:28:15+00:00"}
GRADE_KEYS = ("parsed", "answered", "truth", "hit", "missed", "extra", "raleigh_ok", "first_ok", "notice", "notice_hit")


def final_words(transcript: dict) -> str:
    """The text of the last assistant message, as the harness graded it."""
    for m in reversed(transcript.get("messages", [])):
        if m.get("role") == "assistant":
            content = m["content"]
            return content if isinstance(content, str) else "".join(b.get("text", "") for b in content if b.get("type") == "text")
    return ""


def median_run(rows: list[dict]) -> int | None:
    """The run whose recall is the median of the cell's finished runs (ties go to the lower run number)."""
    done = sorted((r for r in rows if r["status"] != "error"), key=lambda r: (r["recall"], r["run"]))
    return done[(len(done) - 1) // 2]["run"] if done else None


def export(results: Path, *, dry_run: bool, rel_to: Path | None = ROOT) -> dict:
    cfg = truth.config()
    rows, _ = report.latest(harness.load_rows(results / "rows.jsonl"))
    if not dry_run:
        unmapped = sorted({str(r.get("prereg_commit")) for r in rows if r.get("prereg_commit") not in PUBLIC_COMMIT})
        if unmapped:
            raise ValueError(f"no public commit is known for pre-registration {', '.join(unmapped)}; add it to PUBLIC_COMMIT")
    out_rows = []
    for r in sorted(rows, key=lambda r: (r["event"], ARMS.index(r["arm"]) if r["arm"] in ARMS else 9, r["run"])):
        t = json.loads((results / r["transcript"]).read_text())
        path = results / r["transcript"]
        out_rows.append({
            "event": r["event"], "arm": r["arm"], "run": r["run"], "status": r["status"], "reason": r.get("reason"),
            "tool_calls": r["tool_calls"], "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"],
            "usd": r["usd"], "fallback": r.get("fallback", False), "started_at": r["started_at"],
            "prereg_commit": r.get("prereg_commit"), "prereg_public": PUBLIC_COMMIT.get(r.get("prereg_commit")),
            "transcript": None if dry_run or rel_to is None else str(path.relative_to(rel_to)),
            "words": final_words(t),
            "harness": {k: r.get(k) for k in GRADE_KEYS},
        })
    cells = {}
    for r in rows:
        cells.setdefault(f"{r['event']}/{r['arm']}", []).append(r)
    def entry(c):
        public = PUBLIC_COMMIT[c]
        pushed = datetime.fromisoformat(PUSHED_AT[public])
        first = min(datetime.fromisoformat(r["started_at"]) for r in out_rows if r["prereg_commit"] == c)
        return {"recorded": c, "public": public, "pushed_at": PUSHED_AT[public], "pushed_before_rows": pushed < first}

    commits = [entry(c) for c in sorted({r["prereg_commit"] for r in out_rows if r["prereg_commit"]})]
    return {
        "dry_run": dry_run,
        "recorded": max((r["started_at"] for r in out_rows), default=None),
        "model": cfg["model"], "effort": cfg["effort"], "raleigh_pwsid": cfg["raleigh_pwsid"],
        "prereg_commits": commits,
        "events": [{"id": e["id"], "name": e["name"], "outfall": e["outfall"], "question": harness.question_for(cfg, e)} for e in cfg["events"]],
        "arms": [a for a in ARMS if any(r["arm"] == a for r in out_rows)],
        "median_run": {k: median_run(v) for k, v in sorted(cells.items())},
        "rows": out_rows,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tools/export_eval.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--from", dest="src", type=Path, default=ROOT / "eval" / "results" / "full")
    p.add_argument("--dry-run", action="store_true", help="run the scripted stub with the schema-only arm and export that")
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args(argv)
    tmp = None
    if args.dry_run:
        tmp = Path(tempfile.mkdtemp(prefix="first-call-eval-export-"))
        harness.run_session(harness.ScriptedClient(), "dry-run", tmp, stub=True, schema_only=True, log=lambda s: None)
        src = tmp
    else:
        src = args.src
    if not (src / "rows.jsonl").exists():
        print(f"No rows at {src / 'rows.jsonl'}.", file=sys.stderr)
        return 2
    try:
        data = export(src, dry_run=args.dry_run)
    except ValueError as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 2
    finally:
        if tmp:
            shutil.rmtree(tmp)
    args.out.write_text(json.dumps(data, indent=1) + "\n")
    print(f"Wrote {args.out}: {len(data['rows'])} runs" + (" (DRY RUN, scripted stub)" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
