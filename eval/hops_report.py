"""Hop Decay results, as eval/hops/REPORTING.md fixed them before the run: chain hops and controls apart, decay by hop
position with the control rate beside it, every-hop-right by chain length beside the 2026-11-30 board's chain
accuracy, and the hedged counts. No model calls.

    .venv/bin/python -m eval.hops_report eval/hops/run-2026-12-02      write eval/hops/RESULTS.md and web/data/hops.json
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from eval.board import DIR as BOARD, _norm, alias_index, final_text, score_one, store_index
from eval.hops_run import HOPS, hedged

# The block the five proofs anchor in, from mempool.space /api/block-height/978494 and /api/block/<hash> on
# 2026-12-02; every proof's last digest is this merkle root (byte-reversed, as ots stores it).
BLOCK = {"height": 978494, "hash": "000000000000000000016d61b97d62c9acaa2f717fd7b536232919c2ad37ea1c",
         "time": "2026-12-02 16:46:13 UTC, 08:46:13 PT",
         "merkle_root": "e103d228bc0c7289d3c11a54240a85467b02a892cbbd87d03ed749eb681df891"}
CLASSES = ("right", "wrong", "unknown", "no answer")


def found_set(names, want, idx, alias):
    """The systems board._list_score credits from names: the same rule, returning the set it counts (the scorer
    returns only precision and recall). tests/eval/test_hop_set.py checks it against the scorer on every board run."""
    w, found = set(want), set()
    for x in names:
        k = _norm(str(x))
        if k in idx:
            found.add(idx[k])
            continue
        systems = (alias or {}).get(k)
        if systems:
            on = [p for p in systems if p in w]
            found.add(next((p for p in on if p not in found), on[0] if on else systems[0]))
    return found


def classify(q, want, got):
    s = score_one(q, want, got, {})
    return "right" if s["ok"] else "unknown" if s["unknown"] else "no answer" if not s["answered"] else "wrong"


def pct(a, b):
    return f"{a} of {b} ({100 * a / b:.0f}%)" if b else "none"


def load(out: Path):
    spec = json.loads((HOPS / "questions.json").read_text())
    key = json.loads((HOPS / "key.json").read_text())
    qs = {q["n"]: q for q in spec["questions"]}
    runs = defaultdict(dict)  # agent -> run -> {hop n: (class, hedged, answered true/false, made no tool call)}
    usd, fetch_errors = defaultdict(float), defaultdict(lambda: defaultdict(int))
    for f in sorted((out / "runs").glob("*/run*.json")):
        rec = json.loads(f.read_text())
        for n, m in rec["measured"].items():
            q = qs[int(n)]
            got = rec["answers"].get(n)
            t = out / "transcripts" / rec["agent"] / f"run{rec['run']}" / f"q{int(n):03d}.json"
            transcript = json.loads(t.read_text())
            h = hedged(final_text(transcript))
            runs[rec["agent"]].setdefault(rec["run"], {})[int(n)] = (classify(q, key["answers"][n], got), h,
                                                                     isinstance(got, bool), m["tool_calls"] == 0)
            usd[(rec["agent"], rec["run"])] += m["usd"]
            for msg in transcript["messages"]:
                for b in msg["content"] if isinstance(msg["content"], list) else []:
                    c = b.get("content")
                    if b.get("type") == "web_fetch_tool_result" and isinstance(c, dict) and c.get("error_code"):
                        fetch_errors[rec["agent"]][c["error_code"]] += 1
    return qs, key, runs, usd, fetch_errors


def board_found(chains):
    """(agent, chain index) -> list over the board's runs of (lenient, strict) found."""
    spec = json.loads((BOARD / "questions.json").read_text())
    want = json.loads((BOARD / "key.json").read_text())["answers"]
    idx, alias = store_index(), alias_index(json.loads((BOARD / "aliases.json").read_text()))
    out = defaultdict(list)
    for f in sorted((BOARD / "runs").glob("*/run*.json")):
        rec = json.loads(f.read_text())
        for i, c in enumerate(chains):
            got = rec["answers"].get(str(c["q"]))
            names = got if isinstance(got, list) else []
            out[(rec["agent"], i)].append(tuple(c["pwsid"] in found_set(names, want[str(c["q"])], idx, a)
                                                for a in (alias, None)))
    assert {q["n"] for q in spec["questions"]} >= {c["q"] for c in chains}
    return out


# Read in the transcripts after the run; the wording follows the wave 7 rule ("the graph says Y; the reply says X").
NOTES = [
    "Replies the web agent wrote from memory carried facts that differ from the permits. In run 1, hop 46's reply "
    "places T.Z. Osborne WWTP in Durham; the permit (NC0047384) is Greensboro's plant. In run 1, hop 2's reply places "
    "the Alpek Polyester outfall near Leland; the permit's outfall 001 (NC0003719) is near Fayetteville, inside question "
    "21's box. The web agent's \"no\" on Alpek to Brunswick County, Riegelwood, Bladen Bluffs and Pender County (hops "
    "2, 3 and 5 in run 1; 2 and 6 in run 2) each rest on placing the plant near Leland or Wilmington.",
    "Hop 46 (a control) turns on how the store places one intake. The store snaps Cary's Jordan Lake intake "
    "(NC0392020-S01) to the New Hope River reach (eval/web/RECHECK-2026-12-01.md, record 1). The graph says there is "
    "no path from Osborne's reach to Cary's reach (as of store a2735e1b); the web agent's replies say yes in both runs, "
    "on the reasoning that Jordan Lake lies downstream.",
]


def report(out: Path) -> str:
    qs, key, runs, usd, fetch_errors = load(out)
    chains, board = key["chains"], board_found(key["chains"])
    lines = ["# Hop Decay: results", "",
             f"Written by `.venv/bin/python -m eval.hops_report {out.relative_to(HOPS.parent.parent)}` from the run "
             "files; nothing here is typed by hand. The rules for every table are in `REPORTING.md`, fixed before "
             "the run.", "",
             "## Proofs", "",
             f"`questions.json`, `key.json`, `README.md`, `REPORTING.md` and `tools/hop_set.py` are anchored in Bitcoin "
             f"block {BLOCK['height']}, hash `{BLOCK['hash']}`, time {BLOCK['time']}, from mempool.space. Each proof's "
             f"last digest is that block's merkle root, `{BLOCK['merkle_root']}`. No local Bitcoin node checked it.", "",
             "## Runs and spend", "", "| Agent | Run | Hops asked | Spend |", "|---|---|---|---|"]
    for a in sorted(runs):
        for r in sorted(runs[a]):
            lines.append(f"| {a} | {r} | {len(runs[a][r])} of {len(qs)} | ${usd[(a, r)]:.2f} |")
    lines.append(f"| all | | | ${sum(usd.values()):.2f} |")

    lines += ["", "## Chain hops and controls, never pooled", "",
              "| Agent | Set | " + " | ".join(CLASSES) + " |", "|---|---|" + "---|" * len(CLASSES)]
    for a in sorted(runs):
        for name, ctl in (("chain hops", False), ("controls", True)):
            cells = [(n, r) for r in runs[a] for n in runs[a][r] if qs[n]["control"] is ctl]
            count = {c: sum(runs[a][r][n][0] == c for n, r in cells) for c in CLASSES}
            lines.append(f"| {a} | {name} | " + " | ".join(pct(count[c], len(cells)) for c in CLASSES) + " |")

    lines += ["", "## Decay by hop position", "",
              "Share of (chain, run) pairs whose k-th hop was answered right; a hop on several chains counts once per "
              "chain. Controls beside it.", "",
              "| Agent | Hop 1 | Hop 2 | Hop 3 | Hop 4 | Controls right |", "|---|---|---|---|---|---|"]
    for a in sorted(runs):
        cells = []
        for k in range(1, 5):
            pairs = [(c["hops"][k - 1], r) for c in chains if len(c["hops"]) >= k for r in runs[a]
                     if c["hops"][k - 1] in runs[a][r]]
            cells.append(pct(sum(runs[a][r][n][0] == "right" for n, r in pairs), len(pairs)))
        ctl = [(n, r) for r in runs[a] for n in runs[a][r] if qs[n]["control"]]
        lines.append(f"| {a} | " + " | ".join(cells) + f" | {pct(sum(runs[a][r][n][0] == 'right' for n, r in ctl), len(ctl))} |")

    lines += ["", "## By chain length: every hop right, and the board's chain accuracy", "",
              "Every hop right: share of (chain, run) pairs in this run whose hops were all answered right. Board: "
              "share of (chain, board run) pairs in the 2026-11-30 runs (3 runs) whose answer credited the chain's "
              "system, lenient then strict as in `eval/web/SCORES.md`. The board was not rerun.", "",
              "| Agent | Length | Chains | Every hop right | Board, lenient | Board, strict |", "|---|---|---|---|---|---|"]
    for a in sorted(runs):
        for L in sorted({c["length"] for c in chains}):
            idx = [i for i, c in enumerate(chains) if c["length"] == L]
            hop = [all(runs[a][r].get(h, ("",))[0] == "right" for h in chains[i]["hops"]) for i in idx for r in runs[a]
                   if all(h in runs[a][r] for h in chains[i]["hops"])]
            b = [x for i in idx for x in board[(a, i)]]
            lines.append(f"| {a} | {L} | {len(idx)} | {pct(sum(hop), len(hop))} | {pct(sum(x[0] for x in b), len(b))} "
                         f"| {pct(sum(x[1] for x in b), len(b))} |")

    lines += ["", "## Hedged replies", "",
              "A reply is hedged if its final text holds one of the words fixed in `REPORTING.md`. Published beside "
              "accuracy, never folded into it. \"Still answered\" is a hedged reply that gave true or false, the "
              "nearest mechanical count to answering when the prompt said unknown.", "",
              "| Agent | Run | Set | Hedged | Hedged, still answered | Hedged, unknown or none |", "|---|---|---|---|---|---|"]
    for a in sorted(runs):
        for r in sorted(runs[a]):
            for name, ctl in (("chain hops", False), ("controls", True)):
                cells = [v for n, v in runs[a][r].items() if qs[n]["control"] is ctl]
                h = [v for v in cells if v[1]]
                lines.append(f"| {a} | {r} | {name} | {pct(len(h), len(cells))} | {sum(v[2] for v in h)} "
                             f"| {sum(not v[2] for v in h)} |")

    lines += ["", "## Not pre-registered: replies with no tool call", "",
              "Found after the run, reading transcripts; not in `REPORTING.md`. A reply with no tool call (the run "
              "file's `tool_calls` is 0) answered without searching, fetching or querying. Counted mechanically, split "
              "by right and wrong.", "",
              "| Agent | Run | Set | No tool call | of which right | of which not right |", "|---|---|---|---|---|---|"]
    for a in sorted(runs):
        for r in sorted(runs[a]):
            for name, ctl in (("chain hops", False), ("controls", True)):
                cells = [v for n, v in runs[a][r].items() if qs[n]["control"] is ctl]
                z = [v for v in cells if v[3]]
                lines.append(f"| {a} | {r} | {name} | {pct(len(z), len(cells))} | {sum(v[0] == 'right' for v in z)} "
                             f"| {sum(v[0] != 'right' for v in z)} |")

    lines += ["", "## Fetch errors", "",
              "web_fetch results that came back as an error, by error code, both runs together. "
              "`url_not_in_prior_context` is the tool refusing a URL that has not appeared earlier in the conversation, "
              "the same rule as on the board.", "", "| Agent | Error | Count |", "|---|---|---|"]
    for a in sorted(fetch_errors):
        for e, k in sorted(fetch_errors[a].items(), key=lambda x: (-x[1], x[0])):
            lines.append(f"| {a} | `{e}` | {k} |")

    lines += ["", "## Notes from the transcripts", ""] + [f"- {x}" for x in NOTES]
    return "\n".join(lines) + "\n"


CAPTION = ("Handed one named link at a time, the web agent confirms most of them; asked for the list, it rarely finds "
           "and joins them. One chain per system, the shortest of several.")


def chart(out: Path) -> dict:
    """web/data/hops.json: the numbers the chart on eval.html draws, each also a cell of RESULTS.md."""
    qs, key, runs, _, _ = load(out)
    chains, board = key["chains"], board_found(key["chains"])
    frac = lambda xs: [sum(xs), len(xs)]
    d = {"about": "Written by eval/hops_report.py with eval/hops/RESULTS.md; tools/check_hops.py checks the page "
                  "against RESULTS.md.", "caption": CAPTION, "runs": len(runs["web"]), "board_runs": 3, "lengths": []}
    for L in sorted({c["length"] for c in chains}):
        idx = [i for i, c in enumerate(chains) if c["length"] == L]
        row = {"length": L, "chains": len(idx)}
        for a in sorted(runs):
            row[f"{a}_hops"] = frac([all(runs[a][r][h][0] == "right" for h in chains[i]["hops"])
                                     for i in idx for r in runs[a]])
            row[f"{a}_board"] = frac([x[0] for i in idx for x in board[(a, i)]])
            row[f"{a}_board_strict"] = frac([x[1] for i in idx for x in board[(a, i)]])
        d["lengths"].append(row)
    for a in sorted(runs):
        d[f"{a}_controls"] = frac([v[0] == "right" for r in runs[a] for n, v in runs[a][r].items() if qs[n]["control"]])
        d[f"{a}_chain_hops"] = frac([v[0] == "right" for r in runs[a] for n, v in runs[a][r].items()
                                     if not qs[n]["control"]])
        d[f"{a}_positions"] = [frac([runs[a][r][c["hops"][k]][0] == "right" for c in chains if len(c["hops"]) > k
                                     for r in runs[a]]) for k in range(4)]
    return d


def main(argv=None) -> int:
    out = Path((argv or sys.argv[1:])[0]).resolve()
    (HOPS / "RESULTS.md").write_text(report(out))
    web = HOPS.parent.parent / "web" / "data" / "hops.json"
    web.write_text(json.dumps(chart(out), indent=1) + "\n")
    print((HOPS / "RESULTS.md").read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
