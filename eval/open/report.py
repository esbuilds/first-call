"""Tables for eval/open/REPORT.md from eval/open/results/ (stdlib only):  python3 eval/open/report.py
Uses the recorder's own medians and pass line (tools/record_open.py), unchanged."""
import importlib.util
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
spec = importlib.util.spec_from_file_location("record_open", ROOT / "tools" / "record_open.py")
ro = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ro)
RES = ro.RESULTS
TRUTH = json.loads((ROOT / "eval" / "truth.json").read_text())


def yn(b):
    return "-" if b is None else ("yes" if b else "no")


def main():
    all_rows = ro.load_rows(RES / "rows.jsonl")
    rows = [r for r in all_rows if r["status"] != "error"]
    errored = [r for r in all_rows if r["status"] == "error"]
    ok, p1, p2 = ro.pass_line(rows)
    print(f"Pass line: {'PASS' if ok else 'MISS'} (part 1 {'holds' if p1 else 'fails'}, part 2 {'holds' if p2 else 'fails'}). "
          f"{len(rows)} kept rows, {len(errored)} errored and rerun.\n")
    print("| Event | Arm | Median recall, words | Median missed, words | Median recall, rows | Right calls | Median tool calls | Median wall |")
    print("|---|---|---|---|---|---|---|---|")
    for (ev, arm), m in ro.medians(rows).items():
        rs = [r for r in rows if (r["event"], r["arm"]) == (ev, arm)]
        rc = f"{sum(bool(r['right_call']) for r in rs)} of {len(rs)}" if arm == "graph" else "-"
        rr = f"{m['rows_recall']:.2f}" if m["rows_recall"] is not None else "-"
        print(f"| {ev} | {arm} | {m['recall']:.2f} | {m['missed']:g} of {rs[0]['truth']} | {rr} | {rc} | {m['tool_calls']:g} | "
              f"{statistics.median(r['wall_s'] for r in rs):g} s |")
    print("\n| Event | Arm | Run | Status | Words: hit / truth, extra | Raleigh, first (words) | Rows: hit / truth | Raleigh, first (rows) | Right call | Tool calls (errors) | Replies | Dropped | First token, first reply | Wall |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(all_rows, key=lambda r: (r["run"], r["event"], r["arm"], r["started_at"])):
        g = r.get("rows_grade")
        rows_s = f"{g['hit']} / {g['truth']}" if g else "-"
        rf = f"{yn(g['raleigh_ok'])}, {yn(g['first_ok'])}" if g else "-"
        tt = r["ttft_ms"][0] if r.get("ttft_ms") else None
        print(f"| {r['event']} | {r['arm']} | {r['run']} | {r['status']}{' (' + r['reason'] + ')' if r.get('reason') and r['status'] != 'ok' else ''} | "
              f"{r['hit']} / {r['truth']}, {r['extra']} | {yn(r['raleigh_ok'])}, {yn(r['first_ok'])} | {rows_s} | {rf} | {yn(r.get('right_call'))} | "
              f"{r['tool_calls']} ({r.get('tool_errors', 0)}) | {r['requests']} | {r.get('dropped_pairs', 0)} | "
              f"{'-' if tt is None else f'{tt / 1000:.1f} s'} | {r['wall_s']:g} s |")
    print("\nEvery miss, in the model's words:\n")
    for r in sorted(rows, key=lambda r: (r["event"], r["arm"], r["run"])):
        if not r["missed"] and not r["extra"]:
            continue
        t = json.loads((RES / r["transcript"]).read_text())
        final = None
        for turn in reversed(t["turns"]):
            try:
                obj = json.loads(turn["text"])
            except (ValueError, TypeError):
                continue
            if isinstance(obj, dict) and "final" in obj:
                final = obj["final"]
                break
        got = {p.strip().upper() for p in (final or {}).get("pwsids", []) if isinstance(p, str)}
        want = TRUTH[r["event"]]["pwsids"]
        left = [p for p in want if p not in got]
        extra = sorted(got - set(want))
        if len(left) > 10:
            what = f"{len(left)} of {len(want)} not in the answer"
        else:
            what = "not in the answer: " + (", ".join(left) or "none")
        print(f"- {r['event']} {r['arm']} run {r['run']}: {what}" + (f"; not on the list: {', '.join(extra)}" if extra else ""))


if __name__ == "__main__":
    main()
