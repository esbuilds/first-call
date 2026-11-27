"""Run the pre-registered eval: the same question with Relate and with flat files.

    python -m eval.harness --dry-run    scripted stub client, zero API calls, results in a temp folder
    python -m eval.harness --pilot      live: one Asheboro run per arm
    python -m eval.harness --full       live: three events, three runs, two arms (18 runs)

A live run is refused unless eval/PREREGISTRATION.md is committed, unchanged and names one
option on its MISS-OPTION line. The client is a parameter everywhere, so tests drive the loop
with a stub and never touch the network. The harness hosts the loop and the tools; the API key
is read by the SDK from the environment of the shell that runs it and is never written anywhere.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from eval import arms as arms_mod
from eval import grade as grade_mod
from eval import report, truth as truth_mod

ROOT = Path(__file__).resolve().parent.parent
PREREG = "eval/PREREGISTRATION.md"
RESULTS = ROOT / "eval" / "results"
# The files that fix the prompts, questions, tools, loop and grader. A change to any of them
# after a live row exists needs a new commit of the pre-registration (see check_prereg).
BOUND = ("eval/questions.json", "eval/arms.py", "eval/grade.py", "eval/harness.py", "eval/truth.py", "eval/truth.json", "agent/prompt.md")
CLEAN = BOUND + ("eval/report.py", "pipeline/queries.py", "store/first-call.rl")

# US dollars per million tokens, Claude Sonnet 5.5.
PRICES = {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.10}
MAX_TOOL_CALLS = 40
MAX_INPUT_TOKENS = 400_000
MAX_WALL_S = 600
SESSION_CAP_USD = 25.00
SESSION_RESERVE_USD = 1.00
MAX_RESULT_CHARS = 120_000
BETAS = ["server-side-fallback-2026-07-01"]
FATAL = {"AuthenticationError", "PermissionDeniedError", "PaymentRequiredError", "NotFoundError"}
OVER = "Budget used up. No more tool calls will run. Give your final answer now with what you have, in the required format."


class Refused(Exception):
    """A live run that may not start."""


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def miss_option(text: str) -> str | None:
    """'a' or 'b' when exactly one line of the pre-registration names it, else None."""
    lines = [m.group(1) for m in re.finditer(r"^MISS-OPTION:[ \t]*(.*?)[ \t]*$", text, re.M)]
    return lines[0] if len(lines) == 1 and lines[0] in ("a", "b") else None


def fingerprint(root: Path = ROOT) -> str:
    h = hashlib.sha256()
    for rel in BOUND:
        h.update(rel.encode() + b"\0" + (root / rel).read_bytes() + b"\0")
    return h.hexdigest()


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def check_prereg(root: Path = ROOT, results: Path | None = None) -> dict:
    """Gate for a live run. Returns {prereg_commit, code_commit, fingerprint, miss_option} or raises Refused."""
    try:
        _git(root, "ls-files", "--error-unmatch", PREREG)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        raise Refused(f"{PREREG} is not committed. Commit it before a live run.") from e
    if _git(root, "status", "--porcelain", "--", PREREG):
        raise Refused(f"{PREREG} has uncommitted changes. Commit or discard them before a live run.")
    option = miss_option((root / PREREG).read_text())
    if option is None:
        raise Refused(f"{PREREG} does not name what happens on a miss. The owner sets the line to "
                      "'MISS-OPTION: a' or 'MISS-OPTION: b' and commits the file.")
    dirty = _git(root, "status", "--porcelain", "--", *CLEAN)
    if dirty:
        raise Refused("These files have uncommitted changes; a live run needs them committed:\n" + dirty)
    try:
        written = truth_mod.committed(root / "eval" / "truth.json")
    except (OSError, ValueError) as e:
        raise Refused("eval/truth.json is missing or unreadable. Run python -m eval.truth and commit it.") from e
    if truth_mod.all_truth(root / "store" / "first-call.rl") != written:
        raise Refused("eval/truth.json does not match the truth the committed store gives now. "
                      "Run python -m eval.truth, check the change, and commit it with a note in the pre-registration.")
    info = {"prereg_commit": _git(root, "log", "-1", "--format=%H", "--", PREREG), "code_commit": _git(root, "rev-parse", "HEAD"),
            "fingerprint": fingerprint(root), "miss_option": option}
    results = results or root / "eval" / "results"
    for old in [r for mode in ("pilot", "full") for r in load_rows(results / mode / "rows.jsonl")]:
        if not old.get("stub") and old.get("fingerprint") != info["fingerprint"] and old.get("prereg_commit") == info["prereg_commit"]:
            raise Refused("The prompts, questions, tools, loop or grader changed after a live run was recorded. "
                          f"Add a note on the change to {PREREG} and commit it before running again.")
    return info


class Session:
    """Spend across every run of one invocation, with the hard stop."""

    def __init__(self, cap: float = SESSION_CAP_USD, reserve: float = SESSION_RESERVE_USD):
        self.cap, self.reserve, self.usd, self.requests, self.stopped = cap, reserve, 0.0, 0, None

    def can_spend(self) -> bool:
        return self.usd < self.cap - self.reserve


def usage_tokens(usage) -> dict:
    def g(k):
        return int(getattr(usage, k, 0) or 0)
    return {"uncached_input_tokens": g("input_tokens"), "cache_write_tokens": g("cache_creation_input_tokens"),
            "cache_read_tokens": g("cache_read_input_tokens"), "output_tokens": g("output_tokens")}


def cost(t: dict) -> float:
    return (t["uncached_input_tokens"] * PRICES["input"] + t["cache_write_tokens"] * PRICES["cache_write"]
            + t["cache_read_tokens"] * PRICES["cache_read"] + t["output_tokens"] * PRICES["output"]) / 1e6


def _plain(x):
    """A JSON-ready copy of an SDK object, a stub object or plain data."""
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if hasattr(x, "model_dump"):
        return x.model_dump(mode="json", exclude_none=True)
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


def scrub(text: str) -> str:
    """Remove any Anthropic credential held in this process's environment from text bound for disk."""
    for k, v in os.environ.items():
        if k.upper().startswith("ANTHROPIC") and ("KEY" in k.upper() or "TOKEN" in k.upper()) and len(v) >= 8:
            text = text.replace(v, "[REDACTED]")
    return text


def question_for(cfg: dict, event: dict) -> str:
    return cfg["question"].format(name=event["name"], outfall=event["outfall"]) + "\n\n" + cfg["answer_format"]


def run_one(client, arm, question: str, cfg: dict, session: Session, clock=time.monotonic) -> tuple[dict, dict]:
    """One run of the manual tool loop. Returns (measurements, transcript)."""
    messages = [{"role": "user", "content": question}]
    tot = {"uncached_input_tokens": 0, "cache_write_tokens": 0, "cache_read_tokens": 0, "output_tokens": 0}
    turns, models = [], []
    tool_calls = requests = 0
    status = reason = None
    final_text = ""
    closing = fallback = False
    t0 = clock()

    def input_tokens() -> int:
        return tot["uncached_input_tokens"] + tot["cache_write_tokens"] + tot["cache_read_tokens"]

    while True:
        if clock() - t0 >= MAX_WALL_S:
            status, reason = "budget", "wall_time"
            break
        if not session.can_spend():
            status, reason = "budget", "session_usd"
            session.stopped = f"session spend reached ${session.usd:.2f}, inside the ${session.reserve:.2f} reserve under the ${session.cap:.2f} cap"
            break
        try:
            resp = client.beta.messages.create(
                model=cfg["model"], max_tokens=cfg["max_tokens"], system=arm.system, tools=arm.tools, messages=messages,
                cache_control={"type": "ephemeral"}, output_config={"effort": cfg["effort"]},
                betas=BETAS, fallbacks="default", timeout=max(1.0, MAX_WALL_S - (clock() - t0)))
        except Exception as e:  # every failure of the request ends the run the same way: one row marked "error"
            status, reason = "error", scrub(f"{type(e).__name__}: {e}")[:500]
            if type(e).__name__ in FATAL:
                session.stopped = reason
            break
        requests += 1
        session.requests += 1
        t = usage_tokens(resp.usage)
        for k in tot:
            tot[k] += t[k]
        session.usd += cost(t)
        if resp.model not in models:
            models.append(resp.model)
        fallback = fallback or resp.model != cfg["model"] or any(
            getattr(i, "type", None) == "fallback_message" for i in (getattr(resp.usage, "iterations", None) or []))
        turns.append({"stop_reason": resp.stop_reason, "model": resp.model, **t})
        messages.append({"role": "assistant", "content": resp.content})
        final_text = "".join(b.text for b in resp.content if b.type == "text")

        if resp.stop_reason == "pause_turn":
            continue
        if resp.stop_reason != "tool_use":
            status = status or {"end_turn": "ok"}.get(resp.stop_reason, resp.stop_reason or "unknown")
            break
        if closing:  # asked for tools again on the closing request
            break
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            if tool_calls >= MAX_TOOL_CALLS or input_tokens() >= MAX_INPUT_TOKENS:
                text, is_error = OVER, True
            else:
                text, is_error = arm.call(b.name, b.input)
                tool_calls += 1
                if len(text) > MAX_RESULT_CHARS:
                    text = text[:MAX_RESULT_CHARS] + f"\n[result cut at {MAX_RESULT_CHARS:,} of {len(text):,} characters]"
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": text, "is_error": is_error})
        over = [why for why, hit in (("tool_calls", tool_calls >= MAX_TOOL_CALLS), ("input_tokens", input_tokens() >= MAX_INPUT_TOKENS)) if hit]
        left = f"[budget: {tool_calls} of {MAX_TOOL_CALLS} tool calls used; {input_tokens():,} of {MAX_INPUT_TOKENS:,} input tokens used]"
        results.append({"type": "text", "text": left + (" " + OVER if over else "")})
        messages.append({"role": "user", "content": results})
        if over:
            closing, status, reason = True, "budget", over[0]

    measured = {"status": status, "reason": reason, "tool_calls": tool_calls, "requests": requests, "input_tokens": input_tokens(), **tot,
                "usd": round(cost(tot), 6), "wall_s": round(clock() - t0, 1), "models_served": models, "fallback": fallback,
                "final_text": final_text if status != "error" else ""}
    return measured, {"tools": [t["name"] for t in arm.tools], "system_sha256": hashlib.sha256(arm.system.encode()).hexdigest(),
                      "turns": turns, "messages": _plain(messages)}


def plan(cfg: dict, mode: str, schema_only: bool) -> list[tuple[int, dict, str]]:
    """(run, event, arm) in pre-registered order: run 1 of every event and arm, then run 2, then run 3."""
    arm_names = list(cfg["arms"]) + (["relate-schema-only"] if schema_only else [])
    events = cfg["events"][:1] if mode == "pilot" else cfg["events"]
    runs = 1 if mode == "pilot" else cfg["runs"]
    return [(n, e, a) for n in range(1, runs + 1) for e in events for a in arm_names]


def run_session(client, mode: str, out: Path, *, stub: bool, meta: dict | None = None, schema_only: bool = False,
                resume: bool = False, session: Session | None = None, arm_factory=arms_mod.make_arm,
                truths: dict | None = None, clock=time.monotonic, log=print) -> list[dict]:
    """Run the plan for a mode, appending one row per run to out/rows.jsonl and one transcript per run."""
    cfg = truth_mod.config()
    session = session or Session()
    truths = truths or truth_mod.all_truth()
    rows_path = out / "rows.jsonl"
    old = load_rows(rows_path)
    if old and not resume:
        raise Refused(f"{rows_path} already holds {len(old)} rows. Use --resume to run only what is missing or errored; rows are never replaced.")
    done = {(r["event"], r["arm"], r["run"]) for r in old if r["status"] != "error"}
    tries = {}
    for r in old:
        tries[(r["event"], r["arm"], r["run"])] = tries.get((r["event"], r["arm"], r["run"]), 0) + 1
    (out / "transcripts").mkdir(parents=True, exist_ok=True)
    (out / "prompts").mkdir(exist_ok=True)
    made, rows = {}, []
    try:
        for n, event, arm_name in plan(cfg, mode, schema_only):
            key = (event["id"], arm_name, n)
            if key in done or tries.get(key, 0) >= 2:  # an errored run is rerun once, not more
                continue
            if session.stopped:
                log(f"Stopped before {event['id']} {arm_name} run {n}: {session.stopped}")
                break
            started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            try:
                if arm_name not in made:
                    made[arm_name] = arm_factory(arm_name)
                    (out / "prompts" / f"{arm_name}.md").write_text(made[arm_name].system)
            except Exception as e:  # the arm could not start (no relate binary, no store)
                measured = {"status": "error", "reason": f"{type(e).__name__}: {e}"[:500], "tool_calls": 0, "requests": 0, "input_tokens": 0,
                            "uncached_input_tokens": 0, "cache_write_tokens": 0, "cache_read_tokens": 0, "output_tokens": 0, "usd": 0.0,
                            "wall_s": 0.0, "models_served": [], "fallback": False, "final_text": ""}
                transcript = {"tools": [], "system_sha256": None, "turns": [], "messages": []}
            else:
                measured, transcript = run_one(client, made[arm_name], question_for(cfg, event), cfg, session, clock)
            final_text = measured.pop("final_text")
            attempt = tries.get(key, 0) + 1
            name = f"{event['id']}-{arm_name}-{n}" + (f"-try{attempt}" if attempt > 1 else "") + ".json"
            row = {"event": event["id"], "outfall": event["outfall"], "arm": arm_name, "run": n, "mode": mode, "stub": stub,
                   "model": cfg["model"], "effort": cfg["effort"], **measured, **grade_mod.grade(final_text, truths[event["id"]]),
                   "started_at": started, "transcript": f"transcripts/{name}", **(meta or {})}
            (out / "transcripts" / name).write_text(scrub(json.dumps({**row, "question": question_for(cfg, event), **transcript}, indent=1)))
            with rows_path.open("a") as f:
                f.write(scrub(json.dumps(row)) + "\n")
            rows.append(row)
            log(report.line(row))
    finally:
        for arm in made.values():
            arm.close()
    return rows


# --- The scripted stub that stands in for the API in --dry-run and in tests -------------------


class Obj(dict):
    """A dict with attribute access, shaped like the SDK objects the loop reads."""
    __getattr__ = dict.get


def stub_reply(content: list[dict], stop_reason: str, input_tokens: int = 1000, output_tokens: int = 100, model: str = "claude-sonnet-5-5") -> Obj:
    return Obj(content=[Obj(c) for c in content], stop_reason=stop_reason, model=model,
               usage=Obj(input_tokens=input_tokens, output_tokens=output_tokens, cache_creation_input_tokens=0, cache_read_input_tokens=0))


def _tool_text(message: dict) -> str:
    return "\n".join(b["content"] for b in message["content"] if isinstance(b, dict) and b.get("type") == "tool_result")


def _answer(pwsids: list[str], raleigh: bool, first: str | None) -> str:
    return "Scripted stub answer.\n\n```json\n" + json.dumps({"pwsids": pwsids, "raleigh_reached": raleigh, "first_system": first}) + "\n```"


def dry_script(kwargs: dict, n: int) -> Obj:
    """The stub's fixed behaviour: the relate arm runs the one-statement call list and reads it back;
    the flat arm lists the files, looks up the outfall and hands in whatever one lookup returned."""
    from pipeline.queries import QUERIES

    messages = kwargs["messages"]
    turn = sum(1 for m in messages if m["role"] == "assistant")
    outfall = re.search(r"NPDES outfall (\w+)", messages[0]["content"]).group(1)
    size = len(json.dumps(_plain(messages))) // 4

    def use(name, args):
        return stub_reply([{"type": "tool_use", "id": f"toolu_stub_{n}", "name": name, "input": args}], "tool_use", size)

    if any(t["name"] == "read_cypher" for t in kwargs["tools"]):
        if turn == 0:
            return use("read_cypher", {"statement": QUERIES["call_list_one"], "parameters": {"start_id": outfall, "include_emergency": False, "max_sales": 3}})
        try:
            data = json.loads(_tool_text(messages[-1]))
            ids = [r["pwsid"] for r in (data["rows"] if isinstance(data, dict) else data)]
        except (ValueError, KeyError, TypeError):
            ids = []
        return stub_reply([{"type": "text", "text": _answer(ids, "NC0392010" in ids, ids[0] if ids else None)}], "end_turn", size, 900)
    if turn == 0:
        return use("list_files", {})
    if turn == 1:
        return use("csv_rows", {"file": "nldi_npdes_UT_8832748.geojson", "column": "identifier", "equals": outfall, "limit": 5})
    if turn == 2:
        return use("csv_rows", {"file": "nc_surface_intakes.geojson", "column": "County", "equals": "CHATHAM", "columns": ["PWS_ID", "System_Name"]})
    ids = sorted(set(re.findall(r'"PWS_ID":"(NC\d{7})', _tool_text(messages[-1]))))
    return stub_reply([{"type": "text", "text": _answer(ids, False, ids[0] if ids else None)}], "end_turn", size, 300)


class ScriptedClient:
    """Has the one method the loop calls, client.beta.messages.create, and answers from a script."""

    def __init__(self, script=dry_script):
        self.script, self.calls, self.requests = script, 0, []
        self.beta = Obj(messages=Obj(create=self._create))

    def _create(self, **kwargs) -> Obj:
        self.calls += 1
        self.requests.append(kwargs)
        return self.script(kwargs, self.calls)


# --- Command line ----------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m eval.harness", description=__doc__.split("\n\n")[0])
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="scripted stub client, zero API calls, results in a temp folder")
    mode.add_argument("--pilot", action="store_true", help="live: one Asheboro run per arm")
    mode.add_argument("--full", action="store_true", help="live: every event, three runs, both arms")
    p.add_argument("--with-schema-only", action="store_true", help="add the relate-schema-only arm")
    p.add_argument("--resume", action="store_true", help="run only what is missing or errored in an existing results folder")
    args = p.parse_args(argv)

    if args.dry_run:
        out = Path(tempfile.mkdtemp(prefix="first-call-eval-dry-"))
        client = ScriptedClient()
        rows = run_session(client, "dry-run", out, stub=True, schema_only=args.with_schema_only, log=lambda s: None)
        print("DRY RUN. Scripted stub client. These rows test the harness and measure nothing.")
        print(report.table(rows))
        print(f"{len(rows)} runs, {client.calls} stub replies, 0 API calls. Rows and transcripts: {out}")
        return 1 if any(r["status"] == "error" for r in rows) else 0

    name = "pilot" if args.pilot else "full"
    try:
        meta = check_prereg(ROOT)  # before anything that could reach the network
    except Refused as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 2
    try:
        import anthropic  # eval/requirements.txt; nothing else in the repo needs it
    except ImportError:
        print("The anthropic package is missing. Install eval/requirements.txt into the environment that runs this.", file=sys.stderr)
        return 2
    try:
        client = anthropic.Anthropic()  # the SDK reads the credential from the environment
        session = Session()
        rows = run_session(client, name, RESULTS / name, stub=False, schema_only=args.with_schema_only, resume=args.resume, session=session,
                           meta={k: meta[k] for k in ("prereg_commit", "code_commit", "fingerprint")})
    except Refused as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 2
    print(report.table(rows))
    print(f"{len(rows)} runs, {session.requests} API requests, ${session.usd:.2f} computed spend. Pre-registration {meta['prereg_commit'][:7]}.")
    if session.stopped:
        print(f"Stopped early: {session.stopped}")
    print(f"Rows and transcripts: {RESULTS / name}. Next: python -m eval.report" + ("" if args.full else " --pilot"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
