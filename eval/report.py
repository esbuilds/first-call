"""Render eval rows as a table and check them against the pre-registered pass line.

    python -m eval.report            reads eval/results/full/rows.jsonl, writes eval/results/REPORT.md
    python -m eval.report --pilot    reads eval/results/pilot/rows.jsonl, prints only

The pass line is the one in eval/PREREGISTRATION.md: the relate arm's median recall is at least
0.95 on every event, and on Asheboro the flat arm's median run misses at least 15 systems or
uses at least three times the relate arm's median tool calls.

Notice recall (how many of the systems the state's notice names an answer lists) is reported beside
the pass line as an outside measure and takes no part in it.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"
PREREG = ROOT / "eval" / "PREREGISTRATION.md"
RELATE_RECALL = 0.95
FLAT_MISSED = 15
TOOL_RATIO = 3
COLS = ("event", "arm", "run", "status", "recall", "precision", "missed", "extra", "raleigh", "first", "notice", "tools", "in_tok", "out_tok", "usd")


def _cells(r: dict) -> list[str]:
    return [r["event"], r["arm"], str(r["run"]), r["status"], f"{r['recall']:.2f}",
            "" if r["precision"] is None else f"{r['precision']:.2f}", str(r["missed"]), str(r["extra"]),
            "yes" if r["raleigh_ok"] else "no", "yes" if r["first_ok"] else "no", f"{r['notice_hit']}/{r['notice']}" if r.get("notice") else "", str(r["tool_calls"]),
            f"{r['input_tokens']:,}", f"{r['output_tokens']:,}", f"{r['usd']:.2f}"]


def table(rows: list[dict]) -> str:
    """A fixed-width text table, one line per run."""
    grid = [list(COLS)] + [_cells(r) for r in rows]
    widths = [max(len(row[i]) for row in grid) for i in range(len(COLS))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in grid)


def line(r: dict) -> str:
    return "  ".join(f"{k}={v}" for k, v in zip(COLS, _cells(r)))


def latest(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(the row that counts for each event, arm and run; the errored rows a rerun replaced or that were never rerun)."""
    by_key: dict[tuple, dict] = {}
    for r in rows:
        key = (r["event"], r["arm"], r["run"])
        if key not in by_key or by_key[key]["status"] == "error":
            by_key[key] = r
    kept = list(by_key.values())
    return kept, [r for r in rows if r["status"] == "error"]


def _median_or_none(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return median(xs) if xs else None


def medians(rows: list[dict]) -> dict[tuple[str, str], dict]:
    cells: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        if r["status"] != "error":
            cells.setdefault((r["event"], r["arm"]), []).append(r)
    return {k: {"runs": len(v), "recall": median(r["recall"] for r in v), "missed": median(r["missed"] for r in v),
                "tool_calls": median(r["tool_calls"] for r in v), "input_tokens": median(r["input_tokens"] for r in v),
                "output_tokens": median(r["output_tokens"] for r in v), "usd": sum(r["usd"] for r in v),
                "notice_recall": _median_or_none([r.get("notice_recall") for r in v])}
            for k, v in sorted(cells.items())}


def verdict(rows: list[dict], events: list[str], runs: int = 3) -> dict:
    """{complete, relate_ok, flat_ok, passed, why[]} for the pass line. passed is None until every cell has its runs."""
    m = medians(rows)
    need = [(e, a) for e in events for a in ("flat", "relate")]
    complete = all(m.get(k, {}).get("runs", 0) >= runs for k in need)
    why = []
    relate_ok = all((e, "relate") in m and m[(e, "relate")]["recall"] >= RELATE_RECALL for e in events)
    for e in events:
        if (e, "relate") in m:
            why.append(f"relate median recall on {e}: {m[(e, 'relate')]['recall']:.2f} (needs {RELATE_RECALL:.2f} or more)")
    flat, rel = m.get(("asheboro", "flat")), m.get(("asheboro", "relate"))
    flat_ok = False
    if flat and rel:
        by_missed = flat["missed"] >= FLAT_MISSED
        by_tools = flat["tool_calls"] >= TOOL_RATIO * rel["tool_calls"] and rel["tool_calls"] > 0
        flat_ok = by_missed or by_tools
        why.append(f"flat median missed on asheboro: {flat['missed']:g} (needs {FLAT_MISSED} or more)")
        why.append(f"flat median tool calls on asheboro: {flat['tool_calls']:g} against relate's {rel['tool_calls']:g} (needs {TOOL_RATIO} times or more)")
    return {"complete": complete, "relate_ok": relate_ok, "flat_ok": flat_ok, "passed": (relate_ok and flat_ok) if complete else None, "why": why}


def render(rows: list[dict], events: list[str], miss_option: str | None = None, runs: int = 3) -> str:
    """The report as Markdown."""
    kept, errored = latest(rows)
    kept.sort(key=lambda r: (events.index(r["event"]) if r["event"] in events else 99, r["arm"], r["run"]))
    out = ["# With Relate and with flat files: results", ""]
    if any(r.get("stub") for r in rows):
        out += ["These rows came from the scripted stub client. They test the harness and measure nothing.", ""]
    commits = sorted({r["prereg_commit"] for r in rows if r.get("prereg_commit")})
    if commits:
        out += [f"Pre-registration commit: {', '.join(c[:12] for c in commits)}. Model: {kept[0]['model']}, effort {kept[0]['effort']}.", ""]
    if len(commits) > 1:
        out += ["Rows from more than one pre-registration are present. Read the notes in eval/PREREGISTRATION.md before comparing them.", ""]
    v = verdict(kept, events, runs)
    if v["passed"] is None:
        out += [f"Pass line: not decided. Fewer than {runs} finished runs in at least one cell.", ""]
    else:
        out += [f"Pass line: {'met' if v['passed'] else 'missed'}.", ""]
        if not v["passed"] and miss_option:
            out += [{"a": "The pre-registration names option a for a miss: publish nothing.",
                     "b": "The pre-registration names option b for a miss: keep the rows and state the result in one sentence under Limits."}[miss_option], ""]
    out += [f"- {w}" for w in v["why"]] + [""]
    out += ["## Medians", "", "| event | arm | runs | recall | missed | tool calls | input tokens | output tokens | spend, all runs | notice recall |", "|---|---|---|---|---|---|---|---|---|---|"]
    for (e, a), c in medians(kept).items():
        out.append(f"| {e} | {a} | {c['runs']} | {c['recall']:.2f} | {c['missed']:g} | {c['tool_calls']:g} | {c['input_tokens']:,.0f} | {c['output_tokens']:,.0f} | ${c['usd']:.2f} | {'' if c['notice_recall'] is None else f"{c['notice_recall']:.2f}"} |")
    out += ["", "Notice recall is the outside measure: the share of the systems the state's notice about the outfall names "
            "(for Asheboro, the July 22, 2026 DEQ release's ten) that the answer lists. It is not part of the pass line.", ""]
    out += ["", "## Every run", "", "| " + " | ".join(COLS) + " |", "|" + "---|" * len(COLS)]
    out += ["| " + " | ".join(_cells(r)) + " |" for r in kept]
    flagged = [r for r in kept if r.get("fallback")]
    if flagged:
        out += ["", "A fallback model served at least one turn of: " + ", ".join(f"{r['event']} {r['arm']} run {r['run']}" for r in flagged) + "."]
    if errored:
        out += ["", "Runs that ended in an API or transport error (kept in rows.jsonl): "
                + ", ".join(f"{r['event']} {r['arm']} run {r['run']} ({r['reason']})" for r in errored) + "."]
    out += ["", f"Total computed spend: ${sum(r['usd'] for r in rows):.2f}. Transcripts are beside rows.jsonl.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m eval.report", description=__doc__.split("\n\n")[0])
    p.add_argument("--pilot", action="store_true", help="report the pilot rows; prints only")
    p.add_argument("--rows", type=Path, help="a rows.jsonl to report instead; prints only")
    args = p.parse_args(argv)
    path = args.rows or RESULTS / ("pilot" if args.pilot else "full") / "rows.jsonl"
    if not path.exists():
        print(f"No rows at {path}. Run python -m eval.harness first.", file=sys.stderr)
        return 2
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    cfg = json.loads((ROOT / "eval" / "questions.json").read_text())
    m = re.findall(r"^MISS-OPTION:[ \t]*(a|b)[ \t]*$", PREREG.read_text(), re.M)
    text = render(rows, [e["id"] for e in cfg["events"]], m[0] if len(m) == 1 else None, cfg["runs"])
    print(text)
    if not args.pilot and not args.rows:
        (RESULTS / "REPORT.md").write_text(text)
        print(f"Written to {RESULTS / 'REPORT.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
