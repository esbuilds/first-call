"""Two-agent board: the graph agent's Cypher guard and timeout, SDWIS-name scoring, and the runner on a stub client."""
import json
import shutil
from pathlib import Path

import pytest

from eval import board, board_run
from eval.board import DIR, read_cypher, report, score_run, store_index, unbounded
from eval.harness import Obj, ScriptedClient, stub_reply

SPEC = json.loads((DIR / "questions.json").read_text())
KEY = json.loads((DIR / "key.json").read_text())
IDX = store_index()
HAS_CLI = shutil.which("relate") or (Path.home() / ".local/bin/relate").exists()


@pytest.mark.parametrize("q", [
    "MATCH (a)-[:FLOWS_TO*]->(b) RETURN b",
    "MATCH (a)-[:FLOWS_TO*0..]->(b) RETURN b",
    "MATCH (a)-[*..]->(b) RETURN b",
    "MATCH (a)-[:FLOWS_TO]->{1,}(b) RETURN b",
    "MATCH (a)-[:FLOWS_TO]->+(b) RETURN b",
    "MATCH (a)-[:FLOWS_TO]->*(b) RETURN b",
    "MATCH ((a)-[:FLOWS_TO]->(b))+ RETURN b",
])
def test_unbounded_paths_are_refused(q):
    assert unbounded(q)
    assert read_cypher(q)["error"].startswith("refused")


@pytest.mark.parametrize("q", [
    "MATCH ANY SHORTEST (a)-[:FLOWS_TO]->{0,200}(b) RETURN b",
    "MATCH (a)-[:BUYS_FROM*1..3]->(b) RETURN count(*)",
    "MATCH (a)-[:R*..5]->(b) RETURN (count(a) + count(b)) * 2",
    "MATCH (u:Utility) WHERE u.name = 'A [*0..] B' RETURN u",
])
def test_bounded_statements_pass_the_guard(q):
    assert unbounded(q) is None


def test_every_key_question_passes_the_guard():
    assert [q["n"] for q in SPEC["questions"] if unbounded(q["cypher"])] == []


@pytest.mark.skipif(not HAS_CLI, reason="relate CLI not installed")
def test_read_cypher_answers_and_times_out():
    q1 = SPEC["questions"][0]
    assert [r["pwsid"] for r in read_cypher(q1["cypher"], SPEC["ids"])["rows"]] == KEY["answers"]["1"]
    assert read_cypher("MATCH (u:Utility) WHERE u.pwsid IN $p RETURN count(u) AS n", {"p": ["NC0353010"]})["rows"] == [{"n": 1}]
    assert read_cypher(q1["cypher"], SPEC["ids"], timeout=0.001)["error"] == "Query timed out after 0.001 s. To check reachability, use ANY SHORTEST with an upper bound."
    assert "error" in read_cypher("MATCH (u:Utility RETURN u")


def test_sdwis_names_are_the_only_names_credited():
    idx = IDX  # store_index raises if two systems share a name
    listed = {p for q in SPEC["questions"] if q["type"] == "list" for p in KEY["answers"][str(q["n"])]}
    assert listed <= set(idx.values())
    assert idx["sanford city of"] == idx["city of sanford"] == idx["nc0353010"] == "NC0353010"
    assert "sanford" not in idx and "harnett county" not in idx and "fayetteville" not in idx


def test_scoring():
    idx = IDX
    perfect = {"agent": "graph", "run": 1, "answers": KEY["answers"]}
    assert all(r["ok"] for r in score_run(perfect, SPEC, KEY, idx))
    # SDWIS names in any case, yes/no words and counts with commas score like the raw values.
    named = {**KEY["answers"], "1": ["City of Sanford", "cfpua-wilmington", "FAYETTEVILLE PUBLIC WORKS COMM", "DUNN, CITY OF",
                                     "Harnett Regional Water", "Pilgrim's Pride Water System", "BRUNSWICK COUNTY WATER SYSTEM",
                                     "GLOBAL CELLULOSE FIBER-RIEGELWOOD", "NC5009012", "Pender County Utilities"],
             "2": "yes", "4": "1,322,885"}
    assert all(r["ok"] for r in score_run({"agent": "web", "run": 1, "answers": named}, SPEC, KEY, idx))
    # A generic town name is not credited: a miss on that system and a wrong name.
    generic = {r["n"]: r for r in score_run({"answers": {"1": [*KEY["answers"]["1"][:3], "Sanford", *KEY["answers"]["1"][4:]]}}, SPEC, KEY, idx)}
    assert generic[1]["recall"] == 0.9 and generic[1]["unmatched"] == ["Sanford"]
    # A wrong extra, a crash that left questions unanswered, and a wrong count.
    bad = {"agent": "web", "run": 2, "error": "timeout", "answers": {"1": KEY["answers"]["1"] + ["Raleigh"], "4": 1322000}}
    rows = {r["n"]: r for r in score_run(bad, SPEC, KEY, idx)}
    assert rows[1]["recall"] == 1.0 and rows[1]["precision"] == 10 / 11 and rows[1]["unmatched"] == ["Raleigh"]
    assert rows[4]["abs_error"] == 885 and not rows[4]["ok"]
    assert sum(r["ok"] for r in rows.values()) == 0 and not rows[2]["answered"]
    text = report([perfect, bad], SPEC, KEY, idx)
    assert "| graph | 1 | 25 of 25 | 25 of 25 |" in text and "web run 2, question 2: not answered" in text


def _script(kwargs, n):
    """Graph: one read_cypher with the key's own Cypher, then the rows as the answer. Web: one search that pauses,
    then 'no' answer. Neither agent's request may differ in anything but system, tools and messages."""
    msgs, model = kwargs["messages"], board_run.CONFIG["model"]
    q = next(x for x in SPEC["questions"] if kwargs["messages"][0]["content"].startswith(f"Question {x['n']} "))
    turn = sum(1 for m in msgs if m["role"] == "assistant")
    if any(t.get("name") == "read_cypher" for t in kwargs["tools"]):
        if turn == 0:
            return stub_reply([{"type": "tool_use", "id": f"t{n}", "name": "read_cypher",
                                "input": {"statement": q["cypher"], "parameters": SPEC["ids"]}}], "tool_use", model=model)
        rows = json.loads(msgs[-1]["content"][0]["content"])["rows"]
        a = [r["pwsid"] for r in rows] if q["type"] == "list" else rows[0]["answer"]
        return stub_reply([{"type": "text", "text": "Done.\n```json\n" + json.dumps({"answer": a}) + "\n```"}], "end_turn", model=model)
    if turn == 0:
        r = stub_reply([{"type": "server_tool_use", "id": f"s{n}", "name": "web_search", "input": {"query": "x"}}], "pause_turn", model=model)
        r.usage["server_tool_use"] = Obj(web_search_requests=1)
        return r
    return stub_reply([{"type": "text", "text": '```json\n{"answer": false}\n```'}], "end_turn", model=model)


@pytest.mark.skipif(not HAS_CLI, reason="relate CLI not installed")
def test_runner_on_a_stub(tmp_path):
    client = ScriptedClient(_script)
    s = board_run.run(client, cap=10, runs=1, only={1, 2}, out=tmp_path, log=lambda *_: None)
    assert s.stopped is None and s.requests == 8
    graph = json.loads((tmp_path / "runs/graph/run1.json").read_text())
    web = json.loads((tmp_path / "runs/web/run1.json").read_text())
    assert graph["answers"] == {"1": KEY["answers"]["1"], "2": True} and web["answers"] == {"1": False, "2": False}
    assert web["measured"]["1"]["web_searches"] == 1 and web["measured"]["1"]["turns"] == 2
    assert sorted(p.name for p in (tmp_path / "transcripts/web/run1").iterdir()) == ["q01.json", "q02.json"]
    assert (tmp_path / "untrimmed/transcripts/web/run1/q01.json").exists()
    assert len(json.loads((tmp_path / "untrimmed-manifest.json").read_text())["files"]) == 4
    # Same model, effort, max_tokens for both; tools and schema differ as designed; no saved query reaches the graph agent.
    reqs = client.requests
    assert {(r["model"], r["max_tokens"], json.dumps(r["output_config"])) for r in reqs} == {
        (board_run.CONFIG["model"], board_run.CONFIG["max_tokens"], json.dumps({"effort": board_run.CONFIG["effort"]}))}
    assert all("temperature" not in r and "fallbacks" not in r for r in reqs)
    # Caching: tools + system behind an explicit breakpoint, the conversation behind the top-level one, for both.
    assert all(r["cache_control"] == {"type": "ephemeral"} and len(r["system"]) == 1
               and r["system"][0]["cache_control"] == {"type": "ephemeral"} for r in reqs)
    # Page cap: 8,000 characters for both (web_fetch counts tokens), and both are told.
    fetch = next(t for r in reqs for t in r["tools"] if t.get("name") == "web_fetch")
    assert fetch["max_content_tokens"] == board_run.FETCH_TOKENS and board_run.PAGE_CHARS == 8000
    g, w = (next(r["system"][0]["text"] for r in reqs if (r["tools"][0]["name"] == "read_cypher") == x) for x in (True, False))
    assert all("8,000 characters" in x for x in (g, w))
    assert f"Model `{board_run.CONFIG['model']}`" in (DIR / "KEY.md").read_text()  # KEY.md written from this config
    assert "Graph schema" in g and "Graph schema" not in w and "web search and web fetch" in w
    assert all("generic county or town name" in x and "{" not in x.split("```")[0] for x in (g, w))
    assert "call_list_one" not in g and "MATCH ANY SHORTEST (s0)" not in g
    # A rerun skips what is done.
    assert board_run.run(client, cap=10, runs=1, only={1, 2}, out=tmp_path, log=lambda *_: None).requests == 0


def test_runner_stops_at_the_cap_and_at_the_turn_limit(tmp_path):
    always = lambda kw, n: stub_reply([{"type": "tool_use", "id": f"t{n}", "name": "read_cypher",
                                        "input": {"statement": "RETURN 1 AS x"}}], "tool_use", input_tokens=200_000)
    s = board_run.run(ScriptedClient(always), cap=1.40, runs=1, only={1}, out=tmp_path,
                      log=lambda *_: None)
    assert s.stopped.startswith("spend cap") and not (tmp_path / "runs").exists()
    assert (tmp_path / "transcripts/graph/run1/q01-stopped.json").exists()
    row, _ = board_run.ask(ScriptedClient(always), "graph", SPEC["questions"][0], SPEC,
                           board_run.Session(cap=1000, reserve=1), cypher=lambda *a: {"rows": [{"x": 1}]})
    assert (row["status"], row["reason"], row["turns"], row["answer"]) == ("miss", "turn limit", board_run.CONFIG["max_turns"], None)
    assert board_run.main(["--cap", "5"]) == 2


def test_a_long_result_is_cut_at_8000_characters():
    big = lambda *a: {"rows": [{"x": "y" * 100}] * 200}
    script = lambda kw, n: (stub_reply([{"type": "tool_use", "id": "t", "name": "read_cypher", "input": {"statement": "RETURN 1"}}], "tool_use")
                            if n == 1 else stub_reply([{"type": "text", "text": '```json\n{"answer": 1}\n```'}], "end_turn"))
    row, tr = board_run.ask(ScriptedClient(script), "graph", SPEC["questions"][0], SPEC, board_run.Session(cap=100, reserve=1), cypher=big)
    body = tr["messages"][2]["content"][0]["content"]
    shown, note = body.split("\n[result cut")
    rows = json.loads(shown)["rows"]  # whole rows, still valid JSON
    full = len(json.dumps(big()))
    assert len(shown) <= 8000 and len(rows) == 71  # 71 rows of 112 characters fit in 8,000
    assert f"71 of 200 rows shown, 129 rows ({full - len(shown):,} characters) dropped" in note
    assert row["pages"] == [{"kind": "graph_result", "cut": True, "chars_total": full, "chars_shown": len(shown),
                             "chars_dropped": full - len(shown), "rows_total": 200, "rows_shown": 71}]
    # A result with no rows (a long error) is cut on characters and says how many were dropped.
    body, entry = board_run.cut_result({"error": "e" * 9000})
    assert len(body.split("\n[")[0]) == 8000 and "1,013 characters dropped" in body and entry["chars_dropped"] == 1013


def test_web_pages_are_measured_for_the_log():
    counter = Obj(count_tokens=lambda **kw: Obj(input_tokens=len(json.dumps(kw["messages"])) // 4))
    client = Obj(messages=counter)
    page = "word " * 1700  # 8,500 characters, about 2,100 counted tokens: at the cap
    content = [
        {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "Asheboro WWTP"}},
        {"type": "web_search_tool_result", "tool_use_id": "s1", "content": [{"type": "web_search_result", "encrypted_content": "x" * 4000}]},
        {"type": "server_tool_use", "id": "f1", "name": "web_fetch", "input": {"url": "https://example.org/a"}},
        {"type": "web_fetch_tool_result", "tool_use_id": "f1", "content": {"type": "web_fetch_result", "url": "https://example.org/a",
         "content": {"type": "document", "source": {"type": "text", "media_type": "text/plain", "data": page}}}},
        {"type": "server_tool_use", "id": "f2", "name": "web_fetch", "input": {"url": "https://example.org/b"}},
        {"type": "web_fetch_tool_result", "tool_use_id": "f2", "content": {"type": "web_fetch_result",
         "content": {"type": "document", "source": {"type": "text", "data": "short page"}}}},
    ]
    search, fetch, small = board_run.web_pages(client, content)
    assert search["kind"] == "web_search" and search["direct"] and search["tokens"] > 1000 and search["input"]["query"] == "Asheboro WWTP"
    assert fetch["chars"] == 8500 and fetch["cut_likely"] and not small["cut_likely"] and small["chars"] == 10
    # A count that fails is logged as missing, never fatal.
    broken = Obj(messages=Obj(count_tokens=lambda **kw: (_ for _ in ()).throw(RuntimeError("rate limited"))))
    assert "count_error" in board_run.web_pages(broken, content)[1]


ALIAS = board.alias_index(json.loads((DIR / "aliases.json").read_text()))


def test_alias_table_is_lenient_only_and_never_shadows_an_sdwis_name():
    assert not set(ALIAS) & set(IDX)  # an SDWIS name or PWSID is credited strictly; no alias overrides it
    assert all(set(v) <= set(IDX.values()) for v in ALIAS.values())  # every alias points at real SDWIS systems
    review = json.loads((DIR / "aliases.json").read_text())["review"]
    assert {r["name"] for r in review} == {n for n, v in json.loads((DIR / "aliases.json").read_text())["aliases"].items() if len(v) > 1}


def test_lenient_and_strict_on_the_slice_names():
    q1 = ["SANFORD, CITY OF", "HARNETT COUNTY", "FAYETTEVILLE PWC", "BLADEN COUNTY", "CAPE FEAR PUBLIC UTILITY AUTHORITY",
          "BRUNSWICK COUNTY", "PENDER COUNTY"]
    q3 = ["SANFORD, CITY OF", "HARNETT COUNTY REGIONAL WATER", "PWC - FAYETTEVILLE", "LOWER CAPE FEAR WATER & SEWER AUTHORITY",
          "BLADEN COUNTY WATER"]
    rows = {r["n"]: r for r in score_run({"answers": {"1": q1, "3": q3, "19": "unknown", "2": "Unknown"}}, SPEC, KEY, IDX, ALIAS)}
    assert (rows[1]["precision"], rows[1]["recall"]) == (1.0, 0.7)
    assert (round(rows[1]["strict"]["precision"], 2), rows[1]["strict"]["recall"]) == (0.14, 0.1)
    assert rows[3]["unmatched"] == ["LOWER CAPE FEAR WATER & SEWER AUTHORITY"] and rows[3]["recall"] == 4 / 77
    assert rows[19]["unknown"] and not rows[19]["ok"] and rows[2]["unknown"] and not rows[2]["ok"]
    # An ambiguous name whose systems are all off the list counts as one wrong system.
    r = score_run({"answers": {"1": KEY["answers"]["1"] + ["Moore County"]}}, SPEC, KEY, IDX, ALIAS)[0]
    assert r["recall"] == 1.0 and r["precision"] == 10 / 11 and not r["ok"]
    text = board.report([{"agent": "web", "run": 1, "answers": {"1": q1, "3": q3, "19": 600}, "measured": {"1": {}, "3": {}, "19": {}}}],
                        SPEC, KEY, IDX, ALIAS)
    assert "| web | 1 | 0 of 3 | 0 of 3 | 0.90, 0.38 | 0.17, 0.06 |" in text and "question 2" not in text


def test_prompt_asks_for_tool_based_answers_or_unknown():
    for agent in board_run.AGENTS:
        t = board_run.system_text(agent, SPEC)
        assert "Base every answer on what your tools return in this session, not memory. If you can't determine it, answer unknown." in t
        assert "best answer anyway" not in t and "scored as wrong" not in t and '"unknown"' in t


def test_reserve_is_sized_to_the_cap():
    assert board_run.reserve(2) == 0.40 and board_run.reserve(25) == 2.50
    assert board_run.main(["--cap", "0.40", "--go"]) == 2  # a cap at or under its reserve never starts


def test_transcripts_keep_only_url_length_and_hash_of_fetched_documents():
    import hashlib
    page = "full text of somebody else's page " * 1000
    msg = {"role": "assistant", "content": [
        {"type": "server_tool_use", "id": "f1", "name": "web_fetch", "input": {"url": "https://example.org/a"}},
        {"type": "web_fetch_tool_result", "tool_use_id": "f1", "content": {"type": "web_fetch_result", "url": "https://example.org/a",
         "retrieved_at": "2026-11-30T00:00:00Z", "content": {"type": "document", "title": "A title",
         "source": {"type": "text", "media_type": "text/plain", "data": page}, "citations": {"enabled": True}}}},
        {"type": "text", "text": "kept"}]}
    out = board_run.strip_documents({"messages": [msg]})
    res = out["messages"][0]["content"][1]["content"]
    assert res["url"] == "https://example.org/a" and res["content"] == {"type": "document", "source": {
        "type": "text", "media_type": "text/plain", "stripped": True, "chars": len(page), "sha256": hashlib.sha256(page.encode()).hexdigest()}}
    assert "somebody else" not in json.dumps(out) and out["messages"][0]["content"][2]["text"] == "kept"
    assert msg["content"][1]["content"]["content"]["source"]["data"] == page  # the live conversation is untouched


def test_code_output_is_trimmed_and_graph_results_are_not():
    import hashlib
    long = "quoted page text " * 100
    t = {"messages": [
        {"role": "assistant", "content": [{"type": "code_execution_tool_result", "tool_use_id": "c1",
                                           "content": {"type": "code_execution_result", "stdout": long, "stderr": "", "return_code": 0}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": long}]}]}
    out = board_run.publish(t)
    res = out["messages"][0]["content"][0]["content"]
    assert res["stdout"] == long[:300] and res["stdout_trimmed"] == {"chars": len(long), "sha256": hashlib.sha256(long.encode()).hexdigest()}
    assert out["messages"][1]["content"][0]["content"] == long  # a graph query result is never cut
    assert board_run.publish(out) == out


def test_published_slices_match_their_untrimmed_manifest():
    import hashlib
    folders = sorted(DIR.glob("slice-*")) + ([DIR] if (DIR / "untrimmed-manifest.json").exists() else [])  # + the full run
    assert len(folders) >= 2
    for d in folders:
        man = json.loads((d / "untrimmed-manifest.json").read_text())["files"]
        published = {str(f.relative_to(d)) for f in d.glob("transcripts/*/run*/*.json")}
        assert set(man) == published, d.name
        for rel in published:
            pub = json.loads((d / rel).read_text())
            assert board_run.publish(pub) == pub, rel  # no fetched document text, no long web code output
            raw = d / "untrimmed" / rel
            if raw.exists():  # only on the owner's machine: untrimmed/ is not in git
                assert hashlib.sha256(raw.read_bytes()).hexdigest() == man[rel], rel
                assert board_run.publish(json.loads(raw.read_text())) == pub, rel


def test_wording_flags_report_but_never_edit():
    text = "Ten systems are Affected and at  risk; one is unaffected; nothing dangerous; the plant failed to notify."
    hits = board.flag_wording(text)
    assert [h["word"] for h in hits] == ["affected", "at risk", "failed to notify"]
    t = {"messages": [{"role": "user", "content": "q"}, {"role": "assistant", "content": [{"type": "text", "text": text}]}]}
    before = json.dumps(t)
    assert board.final_text(t) == text and json.dumps(t) == before  # flagging reads, never writes
    for d in sorted(DIR.glob("slice-*")):  # every published slice is scanned; flags are listed in SCORES.md
        assert isinstance(board.wording_flags(d), list)
