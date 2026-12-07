"""Two-agent board (eval/web/KEY.md): the graph agent's one Cypher tool, and the scorer.

    .venv/bin/python -m eval.board [DIR]    score DIR/runs/<agent>/*.json (DIR defaults to eval/web) against
                                            eval/web/key.json, lenient and strict; write DIR/SCORES.md

read_cypher refuses a variable-length path with no upper bound (an unbounded FLOWS_TO walk killed Relate's MCP
server in the Nov 28 eval, upstream issue 09) and runs every statement in its own read-only relate CLI process,
killed after 10 s, so a runaway query costs one tool call, never the run's server.

A run file is {"agent": "graph" | "web", "run": 1, "answers": {"1": [...], "2": true, ...}, "error": "..."?}.
An answer that is missing or of the wrong shape is a miss; a run that crashed or timed out keeps only the answers
it gave, so every question it never answered is a miss. Every run and every miss is published.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "eval" / "web"
STORE = ROOT / "store" / "first-call.rl"
TIMEOUT_S = 10

_LITERALS = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|//[^\n]*")
_UNBOUNDED = [
    (re.compile(r"\*\s*\]"), "[*]"),                                  # [:R*]
    (re.compile(r"\*\s*\d*\s*\.\.\s*\]"), "[*n..]"),                  # [:R*0..], [:R*..]
    (re.compile(r"\{\s*\d*\s*,\s*\}"), "{n,}"),                       # ->{1,}
    (re.compile(r"[->]\s*[+*]\s*\("), "->+ or ->*"),                  # -[:R]->+(b)
    # ((a)-[:R]->(b))+ ; arithmetic like count(a) + count(b) does not match
    (re.compile(r"\)\s*[+*]\s*(?=\(|-|<|,|$|(?:MATCH|WHERE|RETURN|WITH)\b)", re.I | re.M), "(...)+ or (...)*"),
]


def unbounded(statement: str) -> str | None:
    """The first unbounded variable-length form in the statement, or None. String literals and comments are ignored."""
    text = _LITERALS.sub("''", statement)
    return next((name for rx, name in _UNBOUNDED if rx.search(text)), None)


def read_cypher(statement: str, parameters: dict | None = None, timeout: float = TIMEOUT_S, store: Path = STORE) -> dict:
    """{"rows": [...]} or {"error": "..."}; never raises for a bad, slow or crashing statement."""
    if form := unbounded(statement):
        return {"error": f"refused: this statement has a variable-length path with no upper bound ({form}), which can "
                         "exhaust memory on this graph. Give every variable-length path an upper bound and run it again: "
                         "write -[:FLOWS_TO]->{0,200} or -[:FLOWS_TO*0..200]-> for a river walk (200 segments covers every "
                         "outfall-to-intake path here), -[:BUYS_FROM]->{1,3} for sales, and put ANY SHORTEST before a river "
                         "walk when you only need to know that one path exists: MATCH ANY SHORTEST (a)-[:FLOWS_TO]->{0,200}(b)."}
    exe = shutil.which("relate") or str(Path.home() / ".local/bin/relate")
    with tempfile.TemporaryDirectory() as tmp:
        args = []
        for k, v in (parameters or {}).items():
            if isinstance(v, (list, dict)):  # --param takes JSON scalars only
                f = Path(tmp) / f"{k}.json"
                f.write_text(json.dumps(v))
                args += ["--fetch-params", f"{k}={f}"]
            else:
                args += ["--param", f"{k}={json.dumps(v)}"]
        try:
            p = subprocess.run([exe, "-d", str(store), "--read-only", "--format", "json", *args, "-c", statement],
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            # Generic on purpose: it names no query, label or answer. Disclosed in KEY.md (added after the 11-30 slice).
            return {"error": f"Query timed out after {timeout:g} s. To check reachability, use ANY SHORTEST with an upper bound."}
    if p.returncode != 0:
        return {"error": (p.stderr.strip() or f"relate exited with {p.returncode}")[:2000]}
    return {"rows": json.loads(p.stdout)["data"]}


# ---------------------------------------------------------------- scoring

def _norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower().replace("&", " and "))
    return re.sub(r"^the ", "", " ".join(s.split()))


def name_index(utilities: list[dict]) -> dict:
    """Normalized PWSID or SDWIS name -> PWSID, from rows {pwsid, name}. 'SANFORD, CITY OF' also answers to
    'City of Sanford'. Nothing else is credited: not 'Sanford', not 'Harnett County' (the shared prompt says so)."""
    idx = {}
    for u in utilities:
        p, n = u["pwsid"], (u["name"] or "").strip()
        m = re.fullmatch(r"(.*),\s*(CITY|TOWN|VILLAGE) OF", n, re.I)
        for k in {_norm(p), _norm(n), *([_norm(f"{m[2]} of {m[1]}")] if m else [])} - {""}:
            if idx.setdefault(k, p) != p:
                raise ValueError(f"{k!r} names both {idx[k]} and {p}")
    return idx


def store_index(store: Path = STORE) -> dict:
    import relate
    return name_index(relate.connect(str(store), read_only=True).execute(
        "MATCH (u:Utility) RETURN u.pwsid AS pwsid, u.name AS name", {}).fetchall())


def _bool(a):
    if isinstance(a, bool):
        return a
    return {"yes": True, "no": False, "true": True, "false": False}.get(str(a).strip().lower())


def _int(a):
    if isinstance(a, bool):
        return None
    if isinstance(a, (int, float)) and a == int(a):
        return int(a)
    m = re.fullmatch(r"\s*(-?[\d,]+)\s*", str(a))
    return int(m[1].replace(",", "")) if m else None


UNKNOWN = "unknown"


def alias_index(aliases: dict) -> dict:
    """Normalized common name -> the SDWIS systems it fits, from eval/web/aliases.json (lenient scoring only)."""
    idx = {}
    for name, systems in aliases["aliases"].items():
        if idx.setdefault(_norm(name), systems) != systems:
            raise ValueError(f"alias {name!r} is listed twice with different systems")
    return idx


def _list_score(names: list[str], want: list, idx: dict, alias: dict | None) -> dict:
    """Strict when alias is None: a PWSID or SDWIS name only. Lenient: also a common name from the alias table; a
    name that fits several systems is credited as one of them on the answer list, else it counts as one wrong
    system. A name that fits nothing counts as a wrong system either way."""
    w, found, unmatched = set(want), set(), []
    for x in names:
        k = _norm(x)
        if k in idx:
            found.add(idx[k])
            continue
        systems = (alias or {}).get(k)
        if not systems:
            unmatched.append(x)
            continue
        on = [p for p in systems if p in w]
        found.add(next((p for p in on if p not in found), on[0] if on else systems[0]))
    tp, guessed = len(found & w), len(found) + len(unmatched)
    return {"ok": found == w and not unmatched, "unmatched": unmatched,
            "precision": tp / guessed if guessed else float(not w), "recall": tp / len(w) if w else 1.0}


def score_one(q: dict, want, got, idx: dict, alias: dict | None = None) -> dict:
    """Top-level fields are the lenient score (the headline); "strict" holds the strict one. They differ only on
    list questions. "unknown" (the prompt's answer for "can't determine it") scores as a miss."""
    row = {"n": q["n"], "type": q["type"], "answered": got is not None,
           "unknown": isinstance(got, str) and got.strip().lower() == UNKNOWN}
    if q["type"] == "list":
        if not isinstance(got, list):
            zero = {"ok": False, "precision": 0.0, "recall": 0.0, "unmatched": []}
            return {**row, **zero, "strict": zero}
        names = [str(x) for x in got]
        return {**row, **_list_score(names, want, idx, alias), "strict": _list_score(names, want, idx, None)}
    if q["type"] == "count":
        g = _int(got) if got is not None else None
        r = {"ok": g == want, "got": g, "abs_error": None if g is None else abs(g - want)}
    else:
        g = _bool(got) if got is not None else None
        r = {"ok": g is want, "got": g}
    return {**row, **r, "strict": {"ok": r["ok"]}}


def score_run(run: dict, spec: dict, key: dict, idx: dict, alias: dict | None = None) -> list[dict]:
    answers = run.get("answers") or {}
    return [score_one(q, key["answers"][str(q["n"])], answers.get(str(q["n"])), idx, alias) for q in spec["questions"]]


def _miss(r: dict, want) -> str:
    if not r["answered"]:
        return "not answered"
    if r["unknown"]:
        return "answered unknown"
    if r["type"] != "list":
        return f"got {r.get('got')}, want {want}" + (f", off by {r['abs_error']:,}" if r.get("abs_error") is not None else "")
    s = r["strict"]
    return (f"lenient precision {r['precision']:.2f}, recall {r['recall']:.2f}; strict precision {s['precision']:.2f}, "
            f"recall {s['recall']:.2f}" + (f"; not credited even leniently: {r['unmatched']}" if r["unmatched"] else ""))


# Wording rule (page copy): never imply a town's water is unsafe. Flag only: answers are never edited.
FLAG_WORDS = ("affected", "at risk", "contaminated", "unsafe", "exposed", "exposure", "danger", "failed to notify")
_FLAG = re.compile(r"\b(" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in FLAG_WORDS) + r")\b", re.I)


def final_text(transcript: dict) -> str:
    """The agent's last reply: the text blocks of the last assistant message."""
    last = next((m for m in reversed(transcript.get("messages") or []) if m.get("role") == "assistant"), {})
    content = last.get("content")
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def flag_wording(text: str) -> list[dict]:
    """Every listed word or phrase in text (whole words, any case), with 60 characters of context each side."""
    return [{"word": " ".join(m[1].lower().split()), "context": " ".join(text[max(0, m.start() - 60):m.end() + 60].split())}
            for m in _FLAG.finditer(text)]


def wording_flags(src: Path) -> list[str]:
    """One line per flagged word in the final reply of every published transcript under src/transcripts."""
    lines = []
    for f in sorted(src.glob("transcripts/*/run*/*.json")):
        agent, run, q = f.parts[-3], f.parts[-2], f.stem
        for hit in flag_wording(final_text(json.loads(f.read_text()))):
            lines.append(f"- {agent} {run} {q}: \"{hit['word']}\" in \"...{hit['context']}...\"")
    return lines


def report(runs: list[dict], spec: dict, key: dict, idx: dict, alias: dict | None = None) -> str:
    out = ["# Two-agent board: scores", "",
           "Agreement with the committed answers in eval/web/KEY.md. It measures each agent against the store, not the "
           "store against the world. Lenient first: a list answer may name systems by the common names in "
           "eval/web/aliases.json; strict credits only a PWSID or SDWIS name. Written by `.venv/bin/python -m eval.board`.", "",
           "| Agent | Run | Exact, lenient | Exact, strict | Lists: precision, recall (lenient) | "
           "Lists: precision, recall (strict) | Error |", "|---|---|---|---|---|---|---|"]
    detail = []
    # Questions asked in any run (a slice asks a few; a full run asks all 25). A question one run asked and another
    # never reached counts as a miss for the other.
    asked = {n for r in runs for n in (r.get("measured") or r.get("answers") or {})}
    spec = {**spec, "questions": [q for q in spec["questions"] if str(q["n"]) in asked]}
    for run in sorted(runs, key=lambda r: (r["agent"], r["run"])):
        rows = score_run(run, spec, key, idx, alias)
        lists = [r for r in rows if r["type"] == "list"] or [{"precision": 0, "recall": 0, "strict": {"precision": 0, "recall": 0}}]
        mean = lambda f: sum(f(r) for r in lists) / len(lists)
        n = len(rows)
        out.append(f"| {run['agent']} | {run['run']} | {sum(r['ok'] for r in rows)} of {n} | {sum(r['strict']['ok'] for r in rows)} of {n} | "
                   f"{mean(lambda r: r['precision']):.2f}, {mean(lambda r: r['recall']):.2f} | "
                   f"{mean(lambda r: r['strict']['precision']):.2f}, {mean(lambda r: r['strict']['recall']):.2f} | "
                   f"{run.get('error') or ''} |")
        for r in rows:
            if not (r["ok"] and r["strict"]["ok"]):
                tag = "" if not r["ok"] else " (strict only)"
                detail.append(f"- {run['agent']} run {run['run']}, question {r['n']}{tag}: {_miss(r, key['answers'][str(r['n'])])}")
    return "\n".join(out + ["", "## Every miss", ""] + (detail or ["None."])) + "\n"


def main() -> int:
    spec = json.loads((DIR / "questions.json").read_text())
    key = json.loads((DIR / "key.json").read_text())
    idx, alias = store_index(), alias_index(json.loads((DIR / "aliases.json").read_text()))
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else DIR
    runs = [json.loads(p.read_text()) for p in sorted((src / "runs").glob("*/*.json"))]
    if not runs:
        print(f"No runs in {src}/runs/ yet.")
        return 1
    flags = wording_flags(src)
    (src / "SCORES.md").write_text(report(runs, spec, key, idx, alias) + "\n## Flagged wording in final replies\n\n"
                                   "Flag only; no answer is edited. Words: " + ", ".join(FLAG_WORDS) + ".\n\n"
                                   + "\n".join(flags or ["None."]) + "\n")
    print(f"Wrote {src}/SCORES.md from {len(runs)} runs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
