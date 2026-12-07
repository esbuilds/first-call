"""Run the two-agent board (eval/web/KEY.md): the same 25 questions to a graph agent and a web agent.

    .venv/bin/python -m eval.board_run --cap 20 --go             live: 3 runs x 25 questions x 2 agents
    .venv/bin/python -m eval.board_run --cap 2 --go --runs 1 --questions 1,3,19 --out eval/web/slice-<date>      a slice

Nothing runs without both --cap (US dollars, no default) and --go. Both agents get the same model, effort,
max_tokens, turn limit, shared prompt (eval/web/prompt.md, with the rules from questions.json) and answer format.
The graph agent's only tool is read_cypher (eval/board.py) plus the schema in eval/web/schema.md; the web agent's
only tools are web search and web fetch. Temperature can't be set on current models (the API rejects it), so both
run at the API default. No server-side fallback: a refusal stays a refusal from the one model, scored as a miss.

Questions run interleaved (run 1: Q1 graph, Q1 web, Q2 graph, ...), so a stop at the cap leaves both agents at the
same point. Every question writes its full transcript to eval/web/transcripts/<agent>/run<k>/q<nn>.json and its
answer to eval/web/runs/<agent>/run<k>.json as soon as it ends; a rerun skips questions already in the run file.
eval/web/logs/pages.jsonl gets one line per cut graph result (rows and characters dropped) and per web
search, fetch and code-filter result (characters, and tokens from the free count_tokens endpoint). Spend counts tokens at the model's list price plus $10 per 1,000 web searches, and stops before a request once
spend is within reserve(cap) of the cap.
Transcripts keep each fetched document's URL, length and SHA-256, never its text (strip_documents). The API key is read by the SDK from the environment and never written.
"""
import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

from eval.board import DIR, read_cypher
from eval.harness import FATAL, Session, _plain, scrub, usage_tokens

CONFIG = {"model": "claude-sonnet-5-5", "effort": "medium", "max_tokens": 16000, "max_turns": 15, "runs": 3}
# US dollars per million tokens: input, output, cache write, cache read.
PRICES = {"claude-opus-5-5": (4.00, 20.00, 5.00, 0.20), "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10)}
WEB_SEARCH_USD = 0.01
# Stop before a request once spend is within the reserve of the cap: 10% of the cap, never under $0.40 (the
# largest single request seen, a web request whose server-side loop ran 47 tool uses, cost $0.315).
reserve = lambda cap: max(0.40, 0.10 * cap)
# Every page an agent reads is cut at 8,000 characters: a read_cypher result exactly; a fetched web page through
# web_fetch's max_content_tokens, which counts tokens, so 2,000 tokens (about 8,000 characters of page text).
PAGE_CHARS = 8_000
FETCH_TOKENS = 2_000
REQUEST_TIMEOUT_S = 600
AGENTS = ("graph", "web")
SHAPE = {"list": "a list of systems", "count": "an integer", "yesno": "true or false"}

READ_CYPHER = {
    "name": "read_cypher",
    "description": "Run one read-only Cypher statement on the Cape Fear graph and return its rows as JSON, or an error.",
    "input_schema": {"type": "object", "required": ["statement"], "properties": {
        "statement": {"type": "string", "description": "One Cypher statement."},
        "parameters": {"type": "object", "description": "Values for the statement's $names."}}},
}
WEB_TOOLS = [{"type": "web_search_20260209", "name": "web_search"},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_content_tokens": FETCH_TOKENS}]


def system_text(agent: str, spec: dict) -> str:
    tools = (DIR / "schema.md").read_text() if agent == "graph" else "You have two tools, web search and web fetch, and no other. A page you fetch directly is cut at about 8,000 characters."
    return ((DIR / "prompt.md").read_text().replace("{rules}", "\n".join(f"- {r}" for r in spec["rules"]))
            .replace("{max_turns}", str(CONFIG["max_turns"])).replace("{tools}", tools))


def user_message(q: dict) -> str:
    return f"Question {q['n']} (answer with {SHAPE[q['type']]}): {q['question']}"


def cost(t: dict, searches: int, model: str) -> float:
    i, o, w, r = PRICES[model]
    return (t["uncached_input_tokens"] * i + t["output_tokens"] * o + t["cache_write_tokens"] * w
            + t["cache_read_tokens"] * r) / 1e6 + searches * WEB_SEARCH_USD


def answer_of(text: str):
    """The "answer" in the last fenced json block, or None."""
    blocks = re.findall(r"```json\s*(.*?)```", text, re.S)
    try:
        return json.loads(blocks[-1])["answer"] if blocks else None
    except (ValueError, KeyError, TypeError):
        return None


def strip_documents(x):
    """A copy of x in which every fetched web document keeps only its URL (on the result), media type, length and
    SHA-256: the page text, title and citations are dropped. The live conversation is untouched; this is for the
    saved transcript, so the repo never holds copies of other people's pages."""
    if isinstance(x, list):
        return [strip_documents(v) for v in x]
    if not isinstance(x, dict):
        return x
    c = x.get("content")
    if x.get("type") == "web_fetch_tool_result" and isinstance(c, dict) and isinstance(c.get("content"), dict):
        src = c["content"].get("source") or {}
        data = src.get("data")
        if isinstance(data, str):
            doc = {"type": "document", "source": {"type": src.get("type"), "media_type": src.get("media_type"),
                   "stripped": True, "chars": len(data), "sha256": hashlib.sha256(data.encode()).hexdigest()}}
            return {**x, "content": {k: v for k, v in c.items() if k != "content"} | {"content": doc}}
    return {k: strip_documents(v) for k, v in x.items()}


TRIM_CHARS = 300


def trim_code_output(x, code: bool = False):
    """A copy of x in which every code-execution output (stdout, stderr) longer than TRIM_CHARS keeps its first
    TRIM_CHARS characters plus its length and SHA-256. Only the web agent's code runs, and it only reads fetched
    search and page content, so its output is treated as quoting third-party text. Graph query results (tool_result
    blocks) are never touched."""
    if isinstance(x, list):
        return [trim_code_output(v, code) for v in x]
    if not isinstance(x, dict):
        return x
    code = code or str(x.get("type", "")).endswith("code_execution_tool_result")
    out = {}
    for k, v in x.items():
        if code and k in ("stdout", "stderr") and isinstance(v, str) and len(v) > TRIM_CHARS:
            out[k] = v[:TRIM_CHARS]
            out[f"{k}_trimmed"] = {"chars": len(v), "sha256": hashlib.sha256(v.encode()).hexdigest()}
        else:
            out[k] = trim_code_output(v, code)
    return out


def publish(transcript: dict) -> dict:
    """The transcript as committed: fetched documents stripped, code output trimmed."""
    return trim_code_output(strip_documents(transcript))


def save_transcript(out: Path, rel: str, raw: dict) -> None:
    """Writes raw (credentials already scrubbed) to out/untrimmed/<rel> (gitignored, zipped to iCloud with each
    bundle), the published form to out/<rel>, and the untrimmed file's SHA-256 to out/untrimmed-manifest.json."""
    body = json.dumps(raw, indent=1, default=str)
    for path, text in ((out / "untrimmed" / rel, body), (out / rel, json.dumps(publish(raw), indent=1, default=str))):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    man = out / "untrimmed-manifest.json"
    files = json.loads(man.read_text())["files"] if man.exists() else {}
    files[rel] = hashlib.sha256(body.encode()).hexdigest()
    man.write_text(json.dumps({"about": "SHA-256 of each untrimmed transcript in untrimmed/ (not in git; zipped to the "
                               "owner's backup with each bundle). The committed transcript next to it is the same file "
                               "with fetched documents stripped and web code output trimmed.",
                               "files": dict(sorted(files.items()))}, indent=1) + "\n")


def cut_result(out: dict) -> tuple[str, dict | None]:
    """A read_cypher result as the agent sees it, at most PAGE_CHARS characters. A long result keeps whole rows and
    says how many rows and characters were dropped; returns (body, log entry or None)."""
    body = json.dumps(out, default=str)
    if len(body) <= PAGE_CHARS:
        return body, None
    rows, k, size = out.get("rows"), 0, len('{"rows": []}')
    if isinstance(rows, list):
        for r in rows:
            step = len(json.dumps(r, default=str)) + (2 if k else 0)
            if size + step > PAGE_CHARS:
                break
            size, k = size + step, k + 1
    if k:
        shown = json.dumps({"rows": rows[:k]}, default=str)
        note = (f"[result cut to fit {PAGE_CHARS:,} characters: {k} of {len(rows)} rows shown, {len(rows) - k} rows "
                f"({len(body) - len(shown):,} characters) dropped; ask for fewer rows or columns]")
        entry = {"rows_total": len(rows), "rows_shown": k}
    else:
        shown = body[:PAGE_CHARS]
        note = (f"[result cut at {PAGE_CHARS:,} of {len(body):,} characters: {len(body) - PAGE_CHARS:,} characters "
                "dropped; ask for fewer rows or columns]")
        entry = {}
    return shown + "\n" + note, {"kind": "graph_result", "cut": True, "chars_total": len(body), "chars_shown": len(shown),
                                  "chars_dropped": len(body) - len(shown), **entry}


def _count(client, messages, tools=None) -> int:
    kw = {"model": CONFIG["model"], "messages": messages, **({"tools": tools} if tools else {})}
    return client.messages.count_tokens(**kw).input_tokens


def web_pages(client, content: list[dict]) -> list[dict]:
    """One log entry per web search, fetch and code-filter result in one response, measured with the free
    count_tokens endpoint. A fetch result has no truncation flag, so a page whose text is within 5% of
    FETCH_TOKENS is marked cut_likely. A search or fetch run from inside code (dynamic filtering) is read by the
    model only through that code's output, which gets its own entry."""
    calls = {b.get("id"): b for b in content if b.get("type") == "server_tool_use"}
    out = []
    for b in content:
        t = b.get("type", "")
        if not t.endswith("_tool_result") or t == "tool_result":
            continue
        call = calls.get(b.get("tool_use_id"), {})
        direct = (call.get("caller") or {}).get("type", "direct") == "direct"
        e = {"kind": t.replace("_tool_result", ""), "direct": direct, "input": call.get("input")}
        try:
            c = b.get("content") or {}
            if t == "web_fetch_tool_result":
                text = ((c.get("content") or {}).get("source") or {}).get("data") if isinstance(c, dict) else None
                if isinstance(text, str):
                    e["chars"] = len(text)
                    e["sha256"] = hashlib.sha256(text.encode()).hexdigest()
                    e["tokens"] = _count(client, [{"role": "user", "content": text + "\n."}]) - _count(client, [{"role": "user", "content": "."}])
                    e["cut_likely"] = e["tokens"] >= 0.95 * FETCH_TOKENS
                else:
                    e["error"] = (c.get("error_code") if isinstance(c, dict) else None) or "no text"
            elif direct and call:
                pair = [{"role": "user", "content": "."}, {"role": "assistant", "content": [call, b]}, {"role": "user", "content": "."}]
                base = [{"role": "user", "content": "."}, {"role": "assistant", "content": "."}, {"role": "user", "content": "."}]
                e["tokens"] = _count(client, pair, WEB_TOOLS) - _count(client, base, WEB_TOOLS)  # includes the call itself
        except Exception as x:  # a count that fails is logged as missing, never fatal
            e["count_error"] = f"{type(x).__name__}: {x}"[:200]
        out.append(e)
    return out


def ask(client, agent: str, q: dict, spec: dict, session: Session, cypher=read_cypher) -> tuple[dict, dict]:
    """One question to one agent, a manual tool loop. Returns (row, transcript)."""
    # Caching: an explicit breakpoint at the end of the system prompt caches tools + system once per agent and
    # every later question reads it; the top-level cache_control caches the growing conversation each turn.
    system = [{"type": "text", "text": system_text(agent, spec), "cache_control": {"type": "ephemeral"}}]
    tools = [READ_CYPHER] if agent == "graph" else WEB_TOOLS
    messages = [{"role": "user", "content": user_message(q)}]
    turns, pages, status, reason, text = [], [], None, None, ""
    usd = searches = tool_calls = 0
    t0 = time.monotonic()
    while True:
        if len(turns) >= CONFIG["max_turns"]:
            status, reason = "miss", "turn limit"
            break
        if not session.can_spend():
            status, reason = "stopped", f"spend cap: ${session.usd:.2f} of ${session.cap:.2f} spent"
            session.stopped = reason
            break
        try:
            resp = client.beta.messages.create(
                model=CONFIG["model"], max_tokens=CONFIG["max_tokens"], system=system, tools=tools, messages=messages,
                output_config={"effort": CONFIG["effort"]}, cache_control={"type": "ephemeral"}, timeout=REQUEST_TIMEOUT_S)
        except Exception as e:  # any failed request ends this question as a miss; some end the whole session
            status, reason = "error", scrub(f"{type(e).__name__}: {e}")[:500]
            if type(e).__name__ in FATAL:
                session.stopped = reason
            break
        t = usage_tokens(resp.usage)
        s = int(getattr(getattr(resp.usage, "server_tool_use", None) or {}, "web_search_requests", 0) or 0)
        c = cost(t, s, CONFIG["model"])
        usd, searches, session.usd, session.requests = usd + c, searches + s, session.usd + c, session.requests + 1
        used = [b for b in resp.content if b.type in ("tool_use", "server_tool_use")]
        tool_calls += len(used)
        turns.append({"stop_reason": resp.stop_reason, "model": resp.model, "web_searches": s, "tools": [b.name for b in used], **t})
        messages.append({"role": "assistant", "content": resp.content})
        if agent == "web":
            pages += web_pages(client, _plain(resp.content))
        text = "".join(b.text for b in resp.content if b.type == "text")
        if resp.stop_reason == "pause_turn":  # the server's search loop paused; resend as is and it resumes
            continue
        if resp.stop_reason != "tool_use":
            status, reason = ("ok", None) if resp.stop_reason == "end_turn" else ("miss", resp.stop_reason)
            break
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            if b.name == "read_cypher" and isinstance(b.input.get("statement"), str):
                out = cypher(b.input["statement"], b.input.get("parameters") or {})
            else:
                out = {"error": f"no such tool or bad input: {b.name}"}
            body, cut = cut_result(out)
            if cut:
                pages.append(cut)
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": body, "is_error": "error" in out})
        messages.append({"role": "user", "content": results})
    answer = answer_of(text) if status == "ok" else None
    row = {"status": status, "reason": reason, "answer": answer, "turns": len(turns), "tool_calls": tool_calls,
           "web_searches": searches, "usd": round(usd, 4), "wall_s": round(time.monotonic() - t0, 1),
           "models_served": sorted({x["model"] for x in turns}), "pages": pages}
    return row, {"agent": agent, "question": q, "system": system, "tools": tools, "turns": turns, "messages": _plain(messages)}


def run(client, cap: float, runs: int, only: set | None, out: Path = DIR, log=print) -> Session:
    spec = json.loads((DIR / "questions.json").read_text())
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
                stem = f"q{q['n']:02d}" + ("-stopped" if row["status"] == "stopped" else "")
                save_transcript(out, f"transcripts/{agent}/run{k}/{stem}.json", json.loads(
                    scrub(json.dumps({**row, **transcript}, default=str))))
                (out / "logs").mkdir(parents=True, exist_ok=True)
                with (out / "logs" / "pages.jsonl").open("a") as f:
                    for e in row["pages"]:
                        f.write(scrub(json.dumps({"agent": agent, "run": k, "q": q["n"], **e}, default=str)) + "\n")
                if row["status"] == "stopped":
                    return session  # cut off by the cap: transcript kept, no answer recorded, a rerun asks it again
                rec["measured"][str(q["n"])] = row
                if row["answer"] is not None:
                    rec["answers"][str(q["n"])] = row["answer"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(scrub(json.dumps(rec, indent=1)) + "\n")
                log(f"run {k} Q{q['n']:>2} {agent:5} {row['status']:7} ${row['usd']:.3f} (session ${session.usd:.2f} of ${cap:.2f})")
    return session


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cap", type=float, required=True, help="spend cap in US dollars for this invocation")
    p.add_argument("--go", action="store_true", help="required: makes live API calls")
    p.add_argument("--runs", type=int, default=CONFIG["runs"])
    p.add_argument("--questions", help="comma-separated question numbers (default: all 25)")
    p.add_argument("--out", type=Path, default=DIR, help="folder for runs/, transcripts/, logs/ (default eval/web; use another for a slice)")
    a = p.parse_args(argv)
    if not a.go:
        print("Not started: add --go to make live API calls (they spend real money).")
        return 2
    if a.cap <= reserve(a.cap):
        print(f"Not started: --cap must be above the ${reserve(a.cap):.2f} reserve.")
        return 2
    import anthropic
    s = run(anthropic.Anthropic(), a.cap, a.runs, {int(x) for x in a.questions.split(",")} if a.questions else None, out=a.out)
    print(f"Spent ${s.usd:.2f} in {s.requests} requests." + (f" Stopped: {s.stopped}" if s.stopped else ""))
    return 1 if s.stopped else 0


if __name__ == "__main__":
    sys.exit(main())
