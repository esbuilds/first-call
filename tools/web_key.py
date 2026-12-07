"""Answer key for the "two agents, same question" board: 25 questions in eval/web/questions.json, each answered
from the store by its own Cypher, never typed by hand.

    .venv/bin/python -m tools.web_key          write eval/web/key.json and eval/web/KEY.md from store/first-call.rl
    .venv/bin/python -m tools.web_key --cli    rerun every question in the relate CLI and compare to key.json

tests/web/web_key.test.mjs reruns every question in relate-wasm from web/data/graph.json and compares too.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import relate

from eval import board_run as run

from pipeline.build_store import STORE, WEB_DATA

DIR = Path(__file__).resolve().parent.parent / "eval" / "web"
SPEC = json.loads((DIR / "questions.json").read_text())


def answer(q, rows):
    if q["type"] == "list":
        return [r["pwsid"] for r in rows]
    return rows[0]["answer"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write():
    con = relate.connect(str(STORE), read_only=True)
    answers = {str(q["n"]): answer(q, con.execute(q["cypher"], SPEC["ids"]).fetchall()) for q in SPEC["questions"]}
    key = {"store_sha256": sha(STORE), "graph_sha256": sha(WEB_DATA / "graph.json"), "answers": answers}
    (DIR / "key.json").write_text(json.dumps(key, indent=1) + "\n")
    listed = sorted({p for q in SPEC["questions"] if q["type"] == "list" for p in answers[str(q["n"])]})
    names = {r["pwsid"]: r["name"] for r in con.execute(
        "MATCH (u:Utility) WHERE u.pwsid IN $p RETURN u.pwsid AS pwsid, u.name AS name", {"p": listed}).fetchall()}
    (DIR / "KEY.md").write_text(markdown(key, names))


def show(q, a, names):
    if q["type"] == "list":
        return f"{len(a)} systems: " + ", ".join(f"{p} {names[p]}" for p in a) if a else "none"
    if q["type"] == "yesno":
        return "yes" if a else "no"
    return f"{a:,}"


def markdown(key, names):
    out = ["# Answer key: two agents, same question", "",
           "Written by `.venv/bin/python -m tools.web_key` from `store/first-call.rl`; do not edit by hand. "
           "Each answer is its Cypher's result on that store. `tests/web/web_key.test.mjs` reruns all 25 in "
           "relate-wasm 1.1.0 and `--cli` reruns them in the relate CLI; both must match.", "",
           f"Store SHA-256 `{key['store_sha256']}`. Page graph SHA-256 `{key['graph_sha256']}`.", "",
           "## Rules given to both agents", ""] + [f"- {r}" for r in SPEC["rules"]] + [
           "", "## Run settings, the same for both agents", "",
           f"- Model `{run.CONFIG['model']}`, effort `{run.CONFIG['effort']}`, max_tokens {run.CONFIG['max_tokens']:,}, "
           f"at most {run.CONFIG['max_turns']} turns per question, {run.CONFIG['runs']} runs, temperature at the API default "
           "(current models reject a set value), no server-side fallback.",
           f"- Page cap: a read_cypher result is cut at {run.PAGE_CHARS:,} characters, keeping whole rows and saying how "
           f"many rows and characters were dropped. A web page the web agent fetches directly is cut by web_fetch's "
           f"max_content_tokens of {run.FETCH_TOKENS:,} (about {run.PAGE_CHARS:,} characters of page text). A page it "
           "fetches from its own code is not cut: the code can read the whole document and the model reads only what the "
           "code prints (the 11-30 v5 slice fetched a 1.6 million and a 12.8 million character PDF this way). Both agents "
           "are told about their cap.",
           "- Prompt caching on for both: tools and system prompt behind one breakpoint, the conversation behind the "
           "top-level automatic breakpoint.",
           "- Graph agent: read_cypher (no unbounded paths, 10 s per statement) and eval/web/schema.md. Web agent: web "
           "search and web fetch. Shared prompt: eval/web/prompt.md.",
           "- Code: the web agent's search and fetch tools (web_search_20260209, web_fetch_20260209) can run code that "
           "filters results, and reads whole documents, before the model sees them (the API's dynamic filtering, on by "
           "default and kept on). The graph agent has no code tool.",
           "- Timeout hint: when a read_cypher statement runs past 10 s, the graph agent gets \"Query timed out after 10 "
           "s. To check reachability, use ANY SHORTEST with an upper bound.\" It names no query or answer. It was added "
           "after the 11-30 v5 slice, where the graph agent's Q3 river walks without ANY SHORTEST timed out twice and "
           "its fallback 40-segment walk found 3 of the 10 river systems (recall 0.62). Before, the error said only "
           "that the query timed out.",
           "- Published transcripts keep each fetched web document's URL, length and SHA-256, not its text, and cut "
           f"each web code output (stdout, stderr) longer than {run.TRIM_CHARS} characters to its first "
           f"{run.TRIM_CHARS} plus its length and SHA-256: that code reads only fetched third-party pages and search "
           "results. Graph query results are never cut in transcripts. The untrimmed transcripts are kept out of git "
           "and zipped to the owner's backup; untrimmed-manifest.json in each run folder holds their SHA-256s. Untrimmed "
           "transcripts are available on request and can be verified against those manifests.",
           "", "## Scoring", "",
           "- List: a set of systems, scored for precision and recall per run, two ways, both published, lenient first.",
           "  - Lenient: a PWSID, an SDWIS name, or a common name from eval/web/aliases.json (frozen before the full "
           "run). A name that fits several SDWIS systems is credited as one of them if any is on the answer list, else "
           "it counts as one wrong system. A name that fits no SDWIS system is not credited. The 28 ambiguous aliases were "
           "drafted by the build agent and not hand-reviewed before stamping.",
           "  - Strict: a PWSID or an SDWIS name only, the rule both agents are given.",
           "- Count: exact match or not, with the absolute error published.",
           "- Yes/no: exact match.",
           "- \"unknown\" (the prompt's answer when the tools don't settle it) and no answer both score as a miss.", "",
           "The two 2026-11-30 slices (questions 1, 3 and 19; eval/web/slice-2026-11-30/ before v5 and "
           "eval/web/slice-2026-11-30b/ on v5) were pipeline tests run before these files were stamped. They are not on "
           "the board.", "",
           "Tiers: E, web search should tie; M, web search has to piece it together; H, web search should struggle. "
           "The result is agreement with these committed answers. It measures how reliable each agent is against "
           "the store, not whether the store matches the world.", "",
           "Starting points: " + ", ".join(f"`${k}` = {v}" for k, v in SPEC["ids"].items()) + ".", ""]
    for q in SPEC["questions"]:
        out += [f"## {q['n']}. ({q['tier']}, {q['type']}) {q['question']}", "",
                f"**Answer:** {show(q, key['answers'][str(q['n'])], names)}", "",
                "```cypher", q["cypher"].rstrip(), "```", ""]
    return "\n".join(out)


def cli():
    exe = shutil.which("relate") or str(Path.home() / ".local/bin/relate")
    print(subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.splitlines()[0])
    want = json.loads((DIR / "key.json").read_text())["answers"]
    params = [a for k, v in SPEC["ids"].items() for a in ("--param", f"{k}={v}")]
    bad = 0
    for q in SPEC["questions"]:
        p = subprocess.run([exe, "-d", str(STORE), "--read-only", "--format", "json", *params, "-c", q["cypher"]],
                           capture_output=True, text=True, timeout=300)
        got = answer(q, json.loads(p.stdout)["data"]) if p.returncode == 0 else p.stderr.strip()[:200]
        ok = got == want[str(q["n"])]
        bad += not ok
        print(f"{q['n']:>2} {'ok' if ok else 'DIFFERS'}" + ("" if ok else f": got {got}"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    cli() if "--cli" in sys.argv else write()
