"""Record the open-weights eval (eval/open/PREREGISTRATION.md): Qwen3.5-4B in a Chrome tab on
WebGPU, asked the eval's question with the page's graph tools and with the eval's flat files.

    /usr/bin/python3 tools/record_open.py --dry-run   stub model, 0 model calls, rows in a temp folder
    /usr/bin/python3 tools/record_open.py --full      live: 3 events x 2 arms x 3 runs, eval/open/results/
    /usr/bin/python3 tools/record_open.py --full --resume

Needs Playwright for Python and Google Chrome (the system python3 has it), and the repo's .venv
for the flat tools and the grader, which run in a child process (`--bridge`) because they need a
newer Python. No key is read and no hosted model is called: the model runs in the tab. A live run
downloads WebLLM from npm and the model weights (about 2.4 GB) from the model host once, into a
cache folder outside the repo, and is refused unless the pre-registration is committed and clean.
Written for Python 3.9 so the system python3 can run it.
"""
import argparse
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPEN = ROOT / "eval" / "open"
PREREG = "eval/open/PREREGISTRATION.md"
RESULTS = OPEN / "results"
VENV = ROOT / ".venv" / "bin" / "python"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "first-call-open"
# The files that fix the model, prompts, questions, tools, loop and grader. A change to any of them
# after a live row exists needs a new commit of the pre-registration.
BOUND = ("eval/questions.json", "eval/truth.json", "eval/grade.py", "eval/arms.py", "tools/record_open.py",
         "eval/open/tab.js", "web/agent/tools.js", "web/db.js", "web/data/graph.json", "web/data/queries.json")

MODEL = "Qwen3.5-4B-q4f16_1-MLC"
WEBLLM = "0.2.89"
CTX = 16384
MAX_TOKENS = 1100
MAX_TOOL_CALLS = 40
MAX_WALL_S = 300
FLAT_CAP = 6000
TEMPERATURE, TOP_P = 0.7, 0.8
RUNS = 3
ARMS = ("flat", "graph")
CALL_LIST = "downstream_call_list"
OVER = "Budget used up. No more tool calls will run. Give your final answer now with what you have, in the required format."

GRAPH_SYSTEM = """You are First Call, a dispatcher for North Carolina's Cape Fear basin. You answer only from tool results. You do not guess, and you never write a PWSID that a tool did not return.

To build the call list for an outfall, call downstream_call_list with from "outfall" and start_id set to the outfall id. The rows it returns are the whole call list in the order the water arrives: river systems and the systems that buy from them, permanent sales only, up to three sales deep. The first row is the system the water reaches first. A system is reached only if its pwsid is in the rows. Copy every pwsid from the rows into your final answer."""

ANSWER = ("Your final answer must be the JSON object with the key \"final\" described in the system message: \"pwsids\" is a list "
          "with the PWSID of every system on the call list, buyers included; \"raleigh_reached\" is true or false; "
          "\"first_system\" is the PWSID of the system the water reaches first.")


# --- What the model sees ------------------------------------------------------------------------


def protocol(tools):
    lines = ["## How to reply", "",
             "Reply with exactly one JSON object and nothing else.",
             'To call a tool: {"tool": "<tool name>", "arguments": {...}}',
             'To give the final answer: {"final": {"pwsids": ["..."], "raleigh_reached": true or false, "first_system": "..."}}',
             "Call one tool at a time. After each call you get its result and may call again or answer.", "", "## Tools", ""]
    lines += [json.dumps({"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}) for t in tools]
    return "\n".join(lines)


FINAL = {"type": "object", "properties": {"final": {"type": "object", "properties": {
    "pwsids": {"type": "array", "items": {"type": "string"}}, "raleigh_reached": {"type": "boolean"},
    "first_system": {"type": "string"}}, "required": ["pwsids", "raleigh_reached", "first_system"]}}, "required": ["final"]}


def schema(tools, allow_final, loose=False):
    """The grammar for one reply: one tool call (with that tool's own argument schema, or any object
    when loose), or, once a tool has run, the final answer."""
    if loose:
        opts = [{"type": "object", "properties": {"tool": {"type": "string", "enum": [t["name"] for t in tools]},
                                                  "arguments": {"type": "object"}}, "required": ["tool", "arguments"]}]
    else:
        opts = [{"type": "object", "properties": {"tool": {"type": "string", "enum": [t["name"]]}, "arguments": t["input_schema"]},
                 "required": ["tool", "arguments"], "additionalProperties": False} for t in tools]
    return {"anyOf": opts + ([FINAL] if allow_final else [])}


def compact(name, out):
    """What the model is shown of a graph tool's result: the call list's rows cut to four fields."""
    if name == CALL_LIST and "rows" in out:
        keep = {k: v for k, v in out.items() if k != "rows"}
        keep["rows"] = [{"pwsid": r["pwsid"], "name": r["name"], "kind": r["kind"], "river_km": r["river_km"]} for r in out["rows"]]
        out = keep
    return json.dumps(out, separators=(",", ":"))


def question_for(cfg, event):
    return cfg["question"].format(name=event["name"], outfall=event["outfall"]) + "\n\n" + ANSWER


def est_tokens(messages):
    return sum(len(m["content"]) for m in messages) / 2.0  # ponytail: chars/2 over-counts on purpose; the engine's own count is in usage


def trim(messages):
    """Drop the oldest tool exchange (call and result) until the prompt fits the context with room to reply."""
    dropped = 0
    while est_tokens(messages) > CTX - MAX_TOKENS - 300 and len(messages) > 4:
        del messages[2:4]
        dropped += 1
    return dropped


# --- One run ------------------------------------------------------------------------------------


def run_one(gen, call_tool, system, tools, question, opts, clock=time.monotonic):
    """The tool loop for one run. gen(messages, opts) -> {text, ttft_ms, total_ms, usage} or {error};
    call_tool(name, args) -> (text shown to the model, is_error, call-list pwsids or None)."""
    messages = [{"role": "system", "content": system + "\n\n" + protocol(tools)}, {"role": "user", "content": question}]
    calls, turns, t0 = [], [], clock()
    final, status, reason, last_list, closing, dropped, loose_used = None, None, None, None, False, 0, False
    while True:
        dropped += trim(messages)
        o = dict(opts, max_tokens=MAX_TOKENS, schema=schema(tools, bool(calls)))
        g = gen(messages, o)
        while g.get("error") and "exceed" in g["error"] and len(messages) > 4:  # the engine's count is the one that holds
            del messages[2:4]
            dropped += 1
            g = gen(messages, o)
        if g.get("error") and "grammar" in g["error"].lower():
            loose_used = True
            g = gen(messages, dict(o, schema=schema(tools, bool(calls), loose=True)))
        usage = g.get("usage") or {}
        text = (g.get("text") or "").split("</think>")[-1].strip()
        turns.append({"ttft_ms": g.get("ttft_ms"), "total_ms": g.get("total_ms"), "prompt_tokens": usage.get("prompt_tokens"),
                      "completion_tokens": usage.get("completion_tokens"),
                      "decode_tps": (usage.get("extra") or {}).get("decode_tokens_per_s"), "error": g.get("error"), "text": text})
        if g.get("error"):
            status, reason = "error", g["error"][:300]
            break
        try:
            obj = json.loads(text)
        except ValueError:
            status, reason = "unparseable", text[:300]
            break
        if isinstance(obj, dict) and "final" in obj:
            final, status = obj["final"], status or "ok"
            break
        if closing:  # asked for a tool again on the closing request
            break
        name, args = obj.get("tool"), obj.get("arguments") or {}
        t1 = clock()
        shown, err, ids = call_tool(name, args)
        calls.append({"tool": name, "args": args, "err": bool(err), "chars": len(shown), "ms": round((clock() - t1) * 1000)})
        if name == CALL_LIST and not err and ids is not None:
            last_list = {"args": args, "pwsids": ids}
        messages.append({"role": "assistant", "content": text})
        messages.append({"role": "user", "content": f"Result of {name}{' (error)' if err else ''}:\n{shown}\n\nTool calls used: {len(calls)} of {MAX_TOOL_CALLS}."})
        over = [why for why, hit in (("tool_calls", len(calls) >= MAX_TOOL_CALLS), ("wall_time", clock() - t0 >= MAX_WALL_S)) if hit]
        if over:
            closing, status, reason = True, "budget", over[0]
            messages.append({"role": "user", "content": OVER})
    measured = {"status": status or "budget", "reason": reason, "tool_calls": len(calls), "tool_errors": sum(c["err"] for c in calls),
                "requests": len(turns), "wall_s": round(clock() - t0, 1), "dropped_pairs": dropped, "loose_grammar": loose_used,
                "ttft_ms": [round(t["ttft_ms"]) if t["ttft_ms"] is not None else None for t in turns],
                "decode_tps": [round(t["decode_tps"], 1) if t["decode_tps"] else None for t in turns],
                "input_tokens": sum(t["prompt_tokens"] or 0 for t in turns), "output_tokens": sum(t["completion_tokens"] or 0 for t in turns)}
    return measured, final, last_list, {"calls": calls, "turns": turns, "messages": messages}


def answer_text(obj):
    """An answer object as the text the grader reads (eval/grade.py takes the last JSON object with pwsids)."""
    return "```json\n" + json.dumps(obj) + "\n```" if obj is not None else None


def score(arm, event, final, last_list, grade, raleigh):
    """The two grades: the model's words, and (graph arm) the list composed from its own call's rows."""
    out = {"words": grade(answer_text(final), event["id"]), "rows_grade": None, "right_call": None}
    if arm == "graph":
        if last_list:
            ids = last_list["pwsids"]
            out["rows_grade"] = grade(answer_text({"pwsids": ids, "raleigh_reached": raleigh in ids, "first_system": ids[0] if ids else None}), event["id"])
            a = last_list["args"]
            out["right_call"] = a.get("from") == "outfall" and a.get("start_id") == event["outfall"] and not a.get("include_emergency")
        else:
            out["right_call"] = False
    return out


def plan(cfg, runs=RUNS):
    """(run, event, arm) in pre-registered order: run 1 of every event and arm, then run 2, then run 3."""
    return [(n, e, a) for n in range(1, runs + 1) for e in cfg["events"] for a in ARMS]


def make_row(event, arm, n, mode, stub, measured, sc, meta, started, transcript):
    """One row, in the shape of eval/harness.py's rows plus the open runner's own fields."""
    return {"event": event["id"], "outfall": event["outfall"], "arm": arm, "run": n, "mode": mode, "stub": stub,
            "model": MODEL, "effort": None, "status": measured["status"], "reason": measured["reason"],
            "tool_calls": measured["tool_calls"], "requests": measured["requests"], "input_tokens": measured["input_tokens"],
            "uncached_input_tokens": measured["input_tokens"], "cache_write_tokens": 0, "cache_read_tokens": 0,
            "output_tokens": measured["output_tokens"], "usd": 0.0, "wall_s": measured["wall_s"], "models_served": [MODEL],
            "fallback": False, **sc["words"], "rows_grade": sc["rows_grade"], "right_call": sc["right_call"],
            "tool_errors": measured["tool_errors"], "dropped_pairs": measured["dropped_pairs"], "loose_grammar": measured["loose_grammar"],
            "ttft_ms": measured["ttft_ms"], "decode_tps": measured["decode_tps"], "seed": n, "temperature": TEMPERATURE, "top_p": TOP_P,
            "context_tokens": CTX, "started_at": started, "transcript": f"transcripts/{transcript}", **meta}


def line(r):
    rg = r.get("rows_grade")
    rows = f" rows {rg['hit']}/{rg['truth']}" if rg else ""
    call = "" if r.get("right_call") is None else f" right_call {r['right_call']}"
    return (f"{r['event']:9} {r['arm']:5} run {r['run']}  {r['status']:11} words {r['hit']}/{r['truth']} "
            f"(extra {r['extra']}){rows}{call}  calls {r['tool_calls']}  {r['wall_s']} s")


def medians(rows):
    """{(event, arm): median words recall, median missed, median tool calls, median rows recall} over kept rows."""
    out = {}
    for key in sorted({(r["event"], r["arm"]) for r in rows}):
        rs = [r for r in rows if (r["event"], r["arm"]) == key]
        rg = [r["rows_grade"]["recall"] for r in rs if r.get("rows_grade")]
        out[key] = {"recall": statistics.median(r["recall"] for r in rs), "missed": statistics.median(r["missed"] for r in rs),
                    "tool_calls": statistics.median(r["tool_calls"] for r in rs), "rows_recall": statistics.median(rg) if rg else None, "n": len(rs)}
    return out


def pass_line(rows, events=("asheboro", "chemours", "osborne")):
    """The pre-registered pass line, on the model's words. Returns (passed, part1, part2)."""
    m = medians(rows)
    p1 = all(m.get((e, "graph"), {}).get("recall", 0) >= 0.95 for e in events)
    f, g = m.get(("asheboro", "flat")), m.get(("asheboro", "graph"))
    p2 = bool(f and g) and (f["missed"] >= 15 or f["tool_calls"] >= 3 * g["tool_calls"])
    return p1 and p2, p1, p2


# --- The stub model (dry run and tests) ---------------------------------------------------------


def stub_gen(messages, opts):
    """A scripted stand-in for the model. Graph arm: call the call list, then copy its rows.
    Flat arm: list the files, look up the outfall, hand in an empty list. Makes no model call."""
    outfall = re.search(r"NPDES outfall (\w+)", messages[1]["content"]).group(1)
    turn = sum(1 for m in messages if m["role"] == "assistant")
    graph = "downstream_call_list" in messages[0]["content"]
    if graph and turn == 0:
        reply = {"tool": CALL_LIST, "arguments": {"from": "outfall", "start_id": outfall}}
    elif graph:
        body = messages[-1]["content"].split("\n", 1)[1].rsplit("\n\nTool calls used", 1)[0]
        try:
            ids = [r["pwsid"] for r in json.loads(body)["rows"]]
        except (ValueError, KeyError):
            ids = []
        reply = {"final": {"pwsids": ids, "raleigh_reached": "NC0392010" in ids, "first_system": ids[0] if ids else ""}}
    elif turn == 0:
        reply = {"tool": "list_files", "arguments": {}}
    elif turn == 1:
        reply = {"tool": "csv_rows", "arguments": {"file": "nldi_npdes_UT_8832748.geojson", "column": "identifier", "equals": outfall, "limit": 5}}
    else:
        reply = {"final": {"pwsids": [], "raleigh_reached": False, "first_system": ""}}
    text = json.dumps(reply)
    return {"text": text, "ttft_ms": 0, "total_ms": 0, "usage": {"prompt_tokens": int(est_tokens(messages)), "completion_tokens": len(text) // 4}}


# --- The bridge to the eval's flat tools and grader (runs under the repo's .venv) -----------------


def bridge():
    sys.path.insert(0, str(ROOT))
    from eval import arms, grade, truth

    arm, cfg, committed = arms.FlatArm(), truth.config(), truth.committed()
    print(json.dumps({"system": arm.system, "tools": arm.tools, "cfg": cfg}), flush=True)
    for raw in sys.stdin:
        req = json.loads(raw)
        if req["op"] == "tool":
            text, err = arm.call(req["name"], req.get("args") or {})
            print(json.dumps({"text": text, "err": err}), flush=True)
        else:
            print(json.dumps(grade.grade(req["text"], committed[req["event"]])), flush=True)


class Bridge:
    def __init__(self):
        self.p = subprocess.Popen([str(VENV), "-B", str(Path(__file__).resolve()), "--bridge"], cwd=ROOT,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.boot = json.loads(self.p.stdout.readline())

    def rpc(self, req):
        self.p.stdin.write(json.dumps(req) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def grade(self, text, event_id):
        return self.rpc({"op": "grade", "event": event_id, "text": text})

    def flat_tool(self, name, args):
        r = self.rpc({"op": "tool", "name": name, "args": args})
        text = r["text"]
        if len(text) > FLAT_CAP:
            text = text[:FLAT_CAP] + f"\n[cut: {len(r['text']):,} characters in all; narrow the call]"
        return text, r["err"], None

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)


# --- Serving and the gate -----------------------------------------------------------------------


def webllm_dir():
    d = CACHE / "webllm"
    lib = d / "node_modules" / "@mlc-ai" / "web-llm"
    if not (lib / "lib" / "index.js").exists():
        subprocess.run(["npm", "install", "--prefix", str(d), "--no-audit", "--no-fund", f"@mlc-ai/web-llm@{WEBLLM}"], check=True)
    got = json.loads((lib / "package.json").read_text())["version"]
    if got != WEBLLM:
        raise SystemExit(f"WebLLM {got} in {d}; the pre-registration fixes {WEBLLM}. Delete that folder and rerun.")
    return lib / "lib"


def serve(port, webllm=None):
    """web/ at /, eval/open/ at /open/, the WebLLM bundle at /webllm/ (live runs only). 127.0.0.1 only."""
    mounts = [("/open/", OPEN)] + ([("/webllm/", webllm)] if webllm else [])

    class H(SimpleHTTPRequestHandler):
        def translate_path(self, path):
            p = path.split("?", 1)[0].split("#", 1)[0]
            for pre, d in mounts:
                if p.startswith(pre):
                    return str(d / p[len(pre):])
            return str(ROOT / "web" / p.lstrip("/"))

        def log_message(self, *a):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def miss_option(text):
    lines = re.findall(r"^MISS-OPTION:[ \t]*(.*?)[ \t]*$", text, re.M)
    return lines[0] if len(lines) == 1 and lines[0] in ("a", "b") else None


def fingerprint():
    h = hashlib.sha256()
    for rel in BOUND:
        h.update(rel.encode() + b"\0" + (ROOT / rel).read_bytes() + b"\0")
    return h.hexdigest()


def load_rows(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def check_prereg():
    """Gate for a live run. Returns the row metadata or exits with the reason."""
    if subprocess.run(["git", "ls-files", "--error-unmatch", PREREG], cwd=ROOT, capture_output=True).returncode:
        raise SystemExit(f"Refused: {PREREG} is not committed.")
    dirty = _git("status", "--porcelain", "--", PREREG, *BOUND)
    if dirty:
        raise SystemExit("Refused: these files have uncommitted changes; a live run needs them committed:\n" + dirty)
    if miss_option((ROOT / PREREG).read_text()) is None:
        raise SystemExit(f"Refused: {PREREG} must name 'MISS-OPTION: a' or 'MISS-OPTION: b'.")
    meta = {"prereg_commit": _git("log", "-1", "--format=%H", "--", PREREG), "code_commit": _git("rev-parse", "HEAD"), "fingerprint": fingerprint()}
    for old in load_rows(RESULTS / "rows.jsonl"):
        if old.get("prereg_commit") == meta["prereg_commit"] and old.get("fingerprint") != meta["fingerprint"]:
            raise SystemExit("Refused: the bound files changed after a live row was recorded. Note the change in the pre-registration and commit it.")
    return meta


# --- Command line -------------------------------------------------------------------------------


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="stub model, 0 model calls, rows in a temp folder")
    mode.add_argument("--full", action="store_true", help="live: every event, both arms, three runs")
    mode.add_argument("--bridge", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--resume", action="store_true", help="run only what is missing or errored; rows are never replaced")
    p.add_argument("--port", type=int, default=8927)
    p.add_argument("--profile", default=str(CACHE / "chrome-profile"), help="Chrome profile that caches the weights (live runs)")
    a = p.parse_args(argv)
    if a.bridge:
        return bridge()

    from playwright.sync_api import sync_playwright

    live = a.full
    meta = check_prereg() if live else {}
    out = RESULTS if live else Path(tempfile.mkdtemp(prefix="first-call-open-dry-"))
    rows_path = out / "rows.jsonl"
    old = load_rows(rows_path)
    if old and not a.resume:
        raise SystemExit(f"Refused: {rows_path} already holds {len(old)} rows. Use --resume; rows are never replaced.")
    tries = {}
    for r in old:
        tries[(r["event"], r["arm"], r["run"])] = tries.get((r["event"], r["arm"], r["run"]), 0) + 1
    done = {(r["event"], r["arm"], r["run"]) for r in old if r["status"] != "error"}
    (out / "transcripts").mkdir(parents=True, exist_ok=True)

    br = Bridge()
    cfg = br.boot["cfg"]
    srv = serve(a.port, webllm_dir() if live else None)
    gen_calls = [0]
    rows = []
    try:
        with sync_playwright() as pw:
            if live:
                ctx = pw.chromium.launch_persistent_context(a.profile, channel="chrome", headless=True, args=["--enable-unsafe-webgpu"])
            else:
                ctx = pw.chromium.launch(channel="chrome", headless=True).new_context()
            page = ctx.new_page()
            page.set_default_timeout(1_800_000)
            page.goto(f"http://127.0.0.1:{a.port}/open/tab.html")
            page.wait_for_function("window.api && window.api.ready")
            browser_version = page.evaluate("navigator.userAgentData.getHighEntropyValues(['fullVersionList'])"
                                            ".then(v => (v.fullVersionList.find(b => /Chrome/.test(b.brand)) || {}).version || null)")
            graph_tools = page.evaluate("api.openGraph()")["tools"]
            load = {"stub": True}
            if live:
                gpu = page.evaluate("api.gpu()")
                before = page.evaluate("api.cacheBytes()")["total"]
                ms = page.evaluate("([m, c]) => api.loadModel(m, c)", [MODEL, CTX])["ms"]
                sizes = page.evaluate("api.cacheBytes()")
                load = {"gpu": gpu, "load_s": round(ms / 1000, 1), "downloaded_bytes": sizes["total"] - before, "cache": sizes["per"]}
            (out / "load.jsonl").open("a").write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **load}) + "\n")

            def gen(messages, o):
                gen_calls[0] += 1
                return page.evaluate("([m, o]) => api.gen(m, o)", [messages, o])

            def graph_tool(name, args):
                r = page.evaluate("([n, a]) => api.tool(n, a)", [name, args])
                if "error" in r:
                    return r["error"], True, None
                ids = [x["pwsid"] for x in r["out"]["rows"]] if name == CALL_LIST and "rows" in r["out"] else None
                return compact(name, r["out"]), False, ids

            meta.update({"runner": "webllm", "webllm": WEBLLM, "chrome": browser_version})
            for n, event, arm in plan(cfg):
                key = (event["id"], arm, n)
                if key in done or tries.get(key, 0) >= 2:
                    continue
                system, tools = (GRAPH_SYSTEM, graph_tools) if arm == "graph" else (br.boot["system"], br.boot["tools"])
                started = datetime.now(timezone.utc).isoformat(timespec="seconds")
                q = question_for(cfg, event)
                try:
                    measured, final, last_list, tr = run_one(stub_gen if not live else gen, graph_tool if arm == "graph" else br.flat_tool,
                                                             system, tools, q, {"temperature": TEMPERATURE, "top_p": TOP_P, "seed": n})
                except Exception as e:  # a closed browser or a dead bridge: keep the row as an error, rerun with --resume
                    measured = {"status": "error", "reason": f"driver: {type(e).__name__}: {e}"[:300], "tool_calls": 0, "tool_errors": 0,
                                "requests": 0, "wall_s": 0.0, "dropped_pairs": 0, "loose_grammar": False, "ttft_ms": [], "decode_tps": [],
                                "input_tokens": 0, "output_tokens": 0}
                    final, last_list, tr = None, None, {"calls": [], "turns": [], "messages": []}
                sc = score(arm, event, final, last_list, br.grade, cfg["raleigh_pwsid"])
                attempt = tries.get(key, 0) + 1
                name = f"{event['id']}-{arm}-{n}" + (f"-try{attempt}" if attempt > 1 else "") + ".json"
                row = make_row(event, arm, n, "full" if live else "dry-run", not live, measured, sc, meta, started, name)
                (out / "transcripts" / name).write_text(json.dumps({**row, "question": q, "system": system,
                                                                     "system_sha256": hashlib.sha256(system.encode()).hexdigest(), **tr}, indent=1))
                with rows_path.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                rows.append(row)
                print(line(row), flush=True)
            ctx.close()
    finally:
        br.close()
        srv.shutdown()
    all_rows = [r for r in load_rows(rows_path) if r["status"] != "error"]
    ok, p1, p2 = pass_line(all_rows)
    if live:
        print(f"{len(rows)} runs, {gen_calls[0]} model requests in the tab. Pass line: {'PASS' if ok else 'MISS'} (part 1 {p1}, part 2 {p2}).")
    else:
        print(f"DRY RUN. Stub model. These rows test the recorder and measure nothing. {len(rows)} runs, {gen_calls[0]} model calls. Rows: {out}")
    return 1 if any(r["status"] == "error" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
