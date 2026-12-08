"""The committed hop set is what tools.hop_set builds from the store, and the README's counts are its counts."""
import collections
import json
from pathlib import Path

from tools import hop_set

HOPS = Path(__file__).resolve().parents[2] / "eval" / "hops"


def as_stamped(x):
    """x (a fresh build) under the committed store sha256, when eval/hops/RECHECK-*.md shows the rebuild changed no hop.

    questions.json, key.json and tools/hop_set.py are stamped and never rewritten, and a fresh build carries the
    current store's sha256. After a store rebuild a record names the stamped store, the rebuilt one and every hop
    unchanged; every other byte of the build must still match the committed files.
    """
    stamped = json.loads((HOPS / "key.json").read_text())["store_sha256"]
    n = len(json.loads((HOPS / "questions.json").read_text())["questions"])
    rec = f"- Key store sha256: `{stamped}`\n- Rechecked store sha256: `{x['store_sha256']}`\n- Hops unchanged: {n} of {n}\n"
    return {**x, "store_sha256": stamped} if any(rec in f.read_text() for f in HOPS.glob("RECHECK-*.md")) else x


def test_hop_set_rebuilds_and_readme_counts_match():
    spec, key = hop_set.build()  # build() itself asserts the chains rebuild all nine stamped list answers
    assert (HOPS / "questions.json").read_text() == hop_set.dump(as_stamped(spec))
    assert (HOPS / "key.json").read_text() == hop_set.dump(as_stamped(key))
    qs, ans = spec["questions"], key["answers"]
    on = [x for x in qs if not x["control"]]
    lengths = collections.Counter(c["length"] for c in key["chains"])
    line = (f"{len(qs)} hops: {len(on)} on chains ({sum(ans[str(x['n'])] for x in on)} \"yes\", "
            f"{sum(not ans[str(x['n'])] for x in on)} \"no\") and {len(qs) - len(on)} controls (\"no\"). "
            f"{len(key['chains'])} chains: " + ", ".join(f"{lengths[n]} of length {n}" for n in sorted(lengths)) + ".")
    assert line in (HOPS / "README.md").read_text(), line
    assert not any(ans[str(x["n"])] for x in qs if x["control"])
    assert json.loads((HOPS / "questions.json").read_text())["rules"] == json.loads(
        (HOPS.parent / "web" / "questions.json").read_text())["rules"]


def test_hops_runner_on_a_stub(tmp_path):
    from eval import hops_run
    from eval.harness import ScriptedClient, stub_reply
    yes = lambda kw, n: stub_reply([{"type": "text", "text": '```json\n{"answer": true}\n```'}], "end_turn")
    client = ScriptedClient(yes)
    s = hops_run.run(client, cap=10, runs=1, only={19, 71}, out=tmp_path, log=lambda *_: None)
    assert s.stopped is None and s.requests == 4
    assert all("Question 19 (answer with true or false): Does SANFORD" in json.dumps(r["messages"])
               or "Question 71 " in json.dumps(r["messages"]) for r in client.requests)
    assert all("MATCH" not in json.dumps(r["messages"]) for r in client.requests)  # the hop's Cypher never reaches a model
    t = hops_run.table(tmp_path)
    assert t.count("hop  19") == 2 and t.count("hop  71") == 2 and t.count("ok  ") == 2 and t.count("MISS") == 2
    assert hops_run.run(client, cap=10, runs=1, only={19, 71}, out=tmp_path, log=lambda *_: None).requests == 0
    assert hops_run.main(["--cap", "2", "--go"]) == 2  # no --out, no run


def test_hedge_list_is_the_stamped_one():
    from eval.hops_run import HEDGES, hedged
    text = (HOPS / "REPORTING.md").read_text()
    assert ", ".join(f'"{h}"' for h in HEDGES) in text
    assert hedged("I identified it from General Knowledge.") and not hedged("The graph has a BUYS_FROM link.")


def test_found_set_is_the_board_scorers_rule():
    from eval import board
    from eval.hops_report import found_set
    spec = json.loads((board.DIR / "questions.json").read_text())
    want = json.loads((board.DIR / "key.json").read_text())["answers"]
    idx, alias = board.store_index(), board.alias_index(json.loads((board.DIR / "aliases.json").read_text()))
    checked = 0
    for f in sorted((board.DIR / "runs").glob("*/run*.json")):
        answers = json.loads(f.read_text())["answers"]
        for q in spec["questions"]:
            got = answers.get(str(q["n"]))
            if q["type"] != "list" or not isinstance(got, list):
                continue
            w = want[str(q["n"])]
            for a in (alias, None):
                assert len(found_set(got, w, idx, a) & set(w)) / len(w) == board._list_score(got, w, idx, a)["recall"]
                checked += 1
    assert checked > 30


def test_report_on_the_slice():
    from eval.hops_report import report
    text = report(HOPS / "slice-2026-12-02")
    assert "| graph | chain hops | 4 of 4 (100%) |" in text and "| web | controls | 1 of 1 (100%) |" in text
    assert "| web | 1 | chain hops | 4 of 4 (100%) | 4 | 0 |" in text and "| graph | 1 | chain hops | 0 of 4 (0%) |" in text


def test_results_and_page_data_are_built_from_the_committed_run():
    from eval.hops_report import chart, report
    run = HOPS / "run-2026-12-02"
    assert (HOPS / "RESULTS.md").read_text() == report(run)
    assert json.loads((HOPS.parent.parent / "web" / "data" / "hops.json").read_text()) == chart(run)
