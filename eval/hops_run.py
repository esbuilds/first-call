"""Hop Decay runner: the hops in eval/hops/questions.json to the same two agents as the board (eval/board_run.py).

    .venv/bin/python -m eval.hops_run --cap 2 --go --runs 1 --questions 1,19,43,90,71 --out eval/hops/slice-2026-12-02
    .venv/bin/python -m eval.hops_run --score eval/hops/slice-2026-12-02       per-hop table, no calls

Model, effort, prompt, tools, caching, spend cap and transcript trimming are board_run's own, imported, not copied.
Only the question file and the output folder differ, so the loop below is board_run.run with those two swapped
(board_run.py is OpenTimestamps-stamped and reads eval/web/questions.json itself, so it is not edited).
"""
import argparse
import json
import sys
from pathlib import Path

from eval.board import final_text, score_one
from eval.board_run import AGENTS, CONFIG, ask, reserve, save_transcript
from eval.harness import Session, scrub

HOPS = Path(__file__).resolve().parent / "hops"
# Fixed in eval/hops/REPORTING.md before the full run; matched case-insensitively on the final text only.
HEDGES = ("general knowledge", "recall", "assum", "best judgement", "likeliest", "did not confirm", "didn't confirm")


def hedged(text: str) -> bool:
    return any(h in text.lower() for h in HEDGES)


def run(client, cap: float, runs: int, only: set | None, out: Path, log=print) -> Session:
    spec = json.loads((HOPS / "questions.json").read_text())
    session = Session(cap=cap, reserve=reserve(cap))
    for k in range(1, runs + 1):
        for q in spec["questions"]:
            if only and q["n"] not in only:
                continue
            for agent in AGENTS:
                path = out / "runs" / agent / f"run{k}.json"
                rec = json.loads(path.read_text()) if path.exists() else {
                    "agent": agent, "run": k, **CONFIG, "answers": {}, "measured": {}}
                if str(q["n"]) in rec["measured"]:
                    continue
                if session.stopped:
                    return session
                row, transcript = ask(client, agent, q, spec, session)
                stem = f"q{q['n']:03d}" + ("-stopped" if row["status"] == "stopped" else "")
                save_transcript(out, f"transcripts/{agent}/run{k}/{stem}.json", json.loads(
                    scrub(json.dumps({**row, **transcript}, default=str))))
                (out / "logs").mkdir(parents=True, exist_ok=True)
                with (out / "logs" / "pages.jsonl").open("a") as f:
                    for e in row["pages"]:
                        f.write(scrub(json.dumps({"agent": agent, "run": k, "q": q["n"], **e}, default=str)) + "\n")
                if row["status"] == "stopped":
                    return session
                rec["measured"][str(q["n"])] = row
                if row["answer"] is not None:
                    rec["answers"][str(q["n"])] = row["answer"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(scrub(json.dumps(rec, indent=1)) + "\n")
                log(f"run {k} hop {q['n']:>3} {agent:5} {row['status']:7} ${row['usd']:.3f} (session ${session.usd:.2f} of ${cap:.2f})")
    return session


def table(out: Path) -> str:
    """One line per hop asked: what the key says, and each agent's answer, right or not, turns, searches, dollars."""
    spec = json.loads((HOPS / "questions.json").read_text())
    want = json.loads((HOPS / "key.json").read_text())["answers"]
    lines, total = [], 0.0
    for f in sorted((out / "runs").glob("*/run*.json")):
        rec = json.loads(f.read_text())
        for q in spec["questions"]:
            m = rec["measured"].get(str(q["n"]))
            if not m:
                continue
            s = score_one(q, want[str(q["n"])], rec["answers"].get(str(q["n"])), {})
            total += m["usd"]
            t = out / "transcripts" / rec["agent"] / f"run{rec['run']}" / f"q{q['n']:03d}.json"
            hedge = "hedged" if t.exists() and hedged(final_text(json.loads(t.read_text()))) else ""
            lines.append(f"{rec['agent']:5} run {rec['run']} hop {q['n']:>3} {q['area']:10} "
                         f"{'control' if q['control'] else 'chain  '} want {str(want[str(q['n'])]):5} "
                         f"got {str(rec['answers'].get(str(q['n']))):7} {'ok  ' if s['ok'] else 'MISS'} "
                         f"turns {m['turns']:>2} searches {m['web_searches']:>2} ${m['usd']:.3f} {m['status']} {hedge}".rstrip())
    return "\n".join(lines + [f"total ${total:.2f}"])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cap", type=float, help="spend cap in US dollars for this invocation")
    p.add_argument("--go", action="store_true", help="required: makes live API calls")
    p.add_argument("--runs", type=int, default=CONFIG["runs"])
    p.add_argument("--questions", help="comma-separated hop numbers (default: all)")
    p.add_argument("--out", type=Path, help="folder for runs/, transcripts/, logs/")
    p.add_argument("--score", type=Path, help="print the per-hop table for this folder and stop")
    a = p.parse_args(argv)
    if a.score:
        print(table(a.score))
        return 0
    if not (a.go and a.cap and a.out):
        print("Not started: live runs need --cap, --out and --go (they spend real money).")
        return 2
    if a.cap <= reserve(a.cap):
        print(f"Not started: --cap must be above the ${reserve(a.cap):.2f} reserve.")
        return 2
    import anthropic
    s = run(anthropic.Anthropic(), a.cap, a.runs, {int(x) for x in a.questions.split(",")} if a.questions else None, a.out)
    print(f"Spent ${s.usd:.2f} in {s.requests} requests." + (f" Stopped: {s.stopped}" if s.stopped else ""))
    return 1 if s.stopped else 0


if __name__ == "__main__":
    sys.exit(main())
