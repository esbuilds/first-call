"""The eval numbers in the README, docs/agent.md and the main page's eval line equal eval/results/REPORT.md.

Every number below is read from the report's own tables, so editing a recorded result without
updating the words fails here.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ("asheboro", "chemours", "osborne")
TRUTH = {"asheboro": 77, "chemours": 14, "osborne": 78}  # systems on each call list, as REPORT.md's medians imply


def _table(section: str) -> list[list[str]]:
    rows = []
    for line in section.splitlines():
        if line.startswith("|") and not line.startswith("|---"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    return rows


def report():
    text = (ROOT / "eval" / "results" / "REPORT.md").read_text()
    medians_rows = _table(text.split("## Medians", 1)[1].split("## Every run", 1)[0])[1:]
    runs_rows = _table(text.split("## Every run", 1)[1])[1:]
    medians = {(r[0], r[1]): {"runs": int(r[2]), "recall": float(r[3]), "missed": int(r[4]), "tools": int(r[5])}
               for r in medians_rows}
    runs = [{"event": r[0], "arm": r[1], "run": int(r[2]), "recall": float(r[4]), "missed": int(r[6]),
             "extra": int(r[7]), "tools": int(r[11])} for r in runs_rows if r[0] in EVENTS]
    return text, medians, runs


def test_the_pass_line_is_met_in_the_report():
    text, _, _ = report()
    assert "Pass line: met." in text


def test_pill_counts_are_the_runs_that_named_every_system():
    _, _, runs = report()
    for arm in ("relate", "flat"):
        mine = [r for r in runs if r["arm"] == arm]
        assert len(mine) == 9
    graph = sum(1 for r in runs if r["arm"] == "relate" and r["missed"] == 0)
    flat = sum(1 for r in runs if r["arm"] == "flat" and r["missed"] == 0)
    page = (ROOT / "web" / "index.html").read_text()
    assert f'<a href="eval.html#spill">The eval: the same spill question with and without the graph, {graph} of 9 runs complete with it, {flat} of 9 with flat files</a>' in page


def test_page_board_line_matches_the_scores():
    """The board strip above the cards (wave 9 A1) is the list and count questions each agent got right, over three runs."""
    import json, re
    kinds = {q["n"]: q["type"] for q in json.loads((ROOT / "eval/web/questions.json").read_text())["questions"]}
    scores = (ROOT / "eval/web/SCORES.md").read_text()
    exact = {(a, int(r)): int(n) for a, r, n in re.findall(r"^\| (graph|web) \| (\d) \| (\d+) of 25 \|", scores, re.M)}
    misses = re.findall(r"^- (graph|web) run (\d), question (\d+):", scores, re.M)
    for (agent, run), n in exact.items():  # the miss list is complete: every run's misses add up to 25 minus its exact count
        assert 25 - n == sum(1 for a, r, _ in misses if (a, int(r)) == (agent, run)), (agent, run)
    lists = [n for n, t in kinds.items() if t in ("list", "count")]
    total = 3 * len(lists)
    right = {a: total - sum(1 for m, _, q in misses if m == a and int(q) in lists) for a in ("graph", "web")}
    page = (ROOT / "web" / "index.html").read_text()
    assert right["graph"] == total
    assert (f'<span class="n">{right["graph"]} <small>of {total}</small></span><span class="o">list and count answers right when Claude asked the graph. '
            f'<b>With web search, {right["web"]} of {total}.</b> Both ran Sonnet 5.5 on 25 questions, three times. '
            'The key comes from the same store; Source check ties the store to EPA and USGS.</span>') in page


def test_readme_eval_lines_match_the_report():
    _, medians, runs = report()
    readme = (ROOT / "README.md").read_text()
    assert all(r["missed"] == 0 for r in runs if r["arm"] == "relate")
    osb = medians[("osborne", "flat")]
    assert (f"with the graph, every run named every system; with raw files, Osborne's median run named "
            f"{TRUTH['osborne'] - osb['missed']} of 78.") in readme
    flat = [r["tools"] for r in runs if r["arm"] == "flat"]
    graph = sorted({r["tools"] for r in runs if r["arm"] == "relate"})
    assert graph == [2, 3]
    assert f"the eval's model needed {min(flat)} to {max(flat)} tool calls, not 2 or 3." in readme


def test_agent_doc_states_the_medians_and_the_run_counts():
    _, medians, runs = report()
    doc = (ROOT / "docs" / "agent.md").read_text()
    for stale in ("not yet run", "HELD", "PLACEHOLDER", "no recordings committed yet", "does not exist yet"):
        assert stale not in doc
    assert "The pass line is met" in doc
    rec = {e: medians[(e, "relate")] for e in EVENTS}
    assert all(rec[e]["recall"] == 1.0 and rec[e]["tools"] == 3 for e in EVENTS)
    assert "median recall is 1.00 on Asheboro, Chemours and Osborne" in doc
    ash = medians[("asheboro", "flat")]
    assert f"names {TRUTH['asheboro'] - ash['missed']} of 77 (recall {ash['recall']:.2f}, {ash['missed']} absent), makes {ash['tools']} tool calls" in doc
    extras = {r["extra"] for r in runs if r["event"] == "asheboro" and r["arm"] == "flat"}
    assert extras == {30} and "30 systems that are not on the list in every run" in doc
    che = medians[("chemours", "flat")]
    assert che["missed"] == 0 and f"names all {TRUTH['chemours']} (recall {che['recall']:.2f})" in doc
    osb = medians[("osborne", "flat")]
    assert f"names {TRUTH['osborne'] - osb['missed']} of 78 (recall {osb['recall']:.2f})" in doc
    absent = [r["missed"] for r in runs if r["event"] == "osborne" and r["arm"] == "flat"]
    assert f"leave {absent[0]}, {absent[1]} and {absent[2]} absent" in doc


def test_read_date_matches_the_source_note():
    sources = (ROOT / "docs" / "sources.md").read_text()
    assert "All raw data was fetched on 2026-11-13" in sources
    assert "SDWIS and NPDES data fetched November 13, 2026." in (ROOT / "web" / "index.html").read_text()
