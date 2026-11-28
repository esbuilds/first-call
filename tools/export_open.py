"""Write web/data/eval-open.json, the open-weights section of web/eval.html, from eval/open/results/.

    .venv/bin/python tools/export_open.py

Every line of rows.jsonl is kept, the errored attempt too, in line order (the line number is the key the
parity test uses). Per row: the model's words (the last reply in the transcript, as recorded), the last
successful downstream_call_list call's arguments and pwsids (taken from the transcript's own tool results),
and the setup from setup.json. The page grades the words and the list again in the tab; the recorded
grade fields stay in rows.jsonl, and tests/web/eval-open.test.mjs holds the tab's grade to them line by line.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS = ROOT / "eval" / "open" / "results"
OUT = ROOT / "web" / "data" / "eval-open.json"
QUESTIONS = ROOT / "eval" / "questions.json"
CALL_LIST = "downstream_call_list"
RESULT_PREFIX = f"Result of {CALL_LIST}:\n"
# Rows record the local commit of eval/open/PREREGISTRATION.md. The pushed commit has the identical tree
# (checked with `git rev-parse <commit>^{tree}`: d71fc112f3d762672a13bbd1927a4db8fa6cca34 on both).
PUBLIC_COMMIT = {"1ebf3a35c4e52e3ff8552b228e571df4499eb118": "8d408934b874a9167c194194791736140166db5a"}


def last_reply(transcript: dict) -> str:
    """The model's last reply, as the recorder graded it (the final answer object when there is one)."""
    turns = transcript.get("turns") or []
    return (turns[-1].get("text") or "") if turns else ""


def last_list(transcript: dict) -> dict | None:
    """Arguments and pwsids of the last downstream_call_list that returned rows, as the recorder kept them."""
    args = None
    for c in transcript.get("calls", []):
        if c["tool"] == CALL_LIST and not c["err"]:
            args = c["args"]
    pwsids = None
    for m in transcript.get("messages", []):
        if m["role"] == "user" and m["content"].startswith(RESULT_PREFIX):
            body = m["content"][len(RESULT_PREFIX):].rsplit("\n\nTool calls used", 1)[0]
            pwsids = [r["pwsid"] for r in json.loads(body).get("rows", [])]
    if args is None or pwsids is None:
        return None
    return {"args": args, "pwsids": pwsids}


def export(results: Path = RESULTS) -> dict:
    rows = [json.loads(x) for x in (results / "rows.jsonl").read_text().splitlines() if x.strip()]
    setup = {r["line"]: r["setup"] for r in json.loads((results / "setup.json").read_text())["rows"]}
    questions = json.loads(QUESTIONS.read_text())
    unmapped = sorted({r["prereg_commit"] for r in rows if r["prereg_commit"] not in PUBLIC_COMMIT})
    if unmapped:
        raise ValueError(f"no public commit is known for pre-registration {', '.join(unmapped)}; add it to PUBLIC_COMMIT")
    out_rows = []
    for line, r in enumerate(rows, 1):
        t = json.loads((results / r["transcript"]).read_text())
        out_rows.append({
            "line": line, "setup": setup[line], "event": r["event"], "arm": r["arm"], "run": r["run"],
            "status": r["status"], "reason": r.get("reason"), "tool_calls": r["tool_calls"], "requests": r["requests"],
            "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"], "wall_s": r["wall_s"],
            "started_at": r["started_at"], "transcript": f"eval/open/results/{r['transcript']}",
            "words": last_reply(t),
            "list": last_list(t) if r["arm"] == "graph" else None,
        })
    commits = sorted({r["prereg_commit"] for r in rows})
    return {
        "model": rows[0]["model"], "runner": rows[0]["runner"], "webllm": rows[0]["webllm"], "chrome": rows[0]["chrome"],
        "weights_bytes": 2387837141,
        "recorded": max(r["started_at"] for r in rows),
        "raleigh_pwsid": questions["raleigh_pwsid"],
        "prereg": [{"recorded": c, "public": PUBLIC_COMMIT[c]} for c in commits],
        "events": [{"id": e["id"], "name": e["name"], "outfall": e["outfall"]} for e in questions["events"]],
        "rows": out_rows,
    }


def main() -> int:
    data = export()
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(f"Wrote {OUT}: {len(data['rows'])} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
