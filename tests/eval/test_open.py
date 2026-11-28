"""The open-weights recorder (tools/record_open.py) without a browser: the stub model, fake tools,
the real grader and truth. The browser path is checked by `make eval-open-dry`."""
import importlib.util
import json
from pathlib import Path

from eval import grade, truth

ROOT = Path(__file__).resolve().parent.parent.parent
spec = importlib.util.spec_from_file_location("record_open", ROOT / "tools" / "record_open.py")
ro = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ro)
CFG = truth.config()
TRUTH = truth.committed()
EVENTS = {e["id"]: e for e in CFG["events"]}


def _grade(text, event_id):
    return grade.grade(text, TRUTH[event_id])


def _graph_tool(ids, args_seen):
    def call(name, args):
        args_seen.append((name, args))
        out = {"systems": len(ids), "rows": [{"pwsid": p, "name": p, "kind": "intake", "river_km": 1.0, "breadcrumb": "x"} for p in ids]}
        return ro.compact(name, out), False, ids
    return call


def _run(arm, event_id, gen=ro.stub_gen, tool=None):
    ev = EVENTS[event_id]
    seen = []
    tool = tool or (_graph_tool(TRUTH[event_id]["pwsids"], seen) if arm == "graph" else (lambda n, a: (seen.append((n, a)) or "[]", False, None)))
    system = ro.GRAPH_SYSTEM if arm == "graph" else "flat system"
    tools = [{"name": ro.CALL_LIST, "description": "d", "input_schema": {"type": "object"}}] if arm == "graph" else \
        [{"name": n, "description": "d", "input_schema": {"type": "object"}} for n in ("list_files", "csv_rows")]
    measured, final, last, tr = ro.run_one(gen, tool, system, tools, ro.question_for(CFG, ev), {"seed": 1})
    sc = ro.score(arm, ev, final, last, _grade, CFG["raleigh_pwsid"])
    return ro.make_row(ev, arm, 1, "test", True, measured, sc, {}, "t", "x.json"), seen, tr


def test_graph_arm_grades_words_and_rows_separately():
    row, seen, _ = _run("graph", "chemours")
    assert seen == [(ro.CALL_LIST, {"from": "outfall", "start_id": "NC0003573002"})]
    assert row["status"] == "ok" and row["right_call"] is True
    assert (row["hit"], row["truth"], row["recall"]) == (14, 14, 1.0)
    assert row["rows_grade"]["recall"] == 1.0 and row["rows_grade"]["raleigh_ok"] and row["rows_grade"]["first_ok"]


def test_words_short_of_the_rows_are_graded_on_the_words():
    def drops_one(messages, opts):
        g = ro.stub_gen(messages, opts)
        obj = json.loads(g["text"])
        if "final" in obj:
            obj["final"]["pwsids"] = obj["final"]["pwsids"][:-1]
        return dict(g, text=json.dumps(obj))
    row, _, _ = _run("graph", "chemours", gen=drops_one)
    assert (row["hit"], row["missed"]) == (13, 1)
    assert row["rows_grade"]["hit"] == 14


def test_flat_arm_has_no_rows_grade_and_scores_an_empty_list():
    row, seen, _ = _run("flat", "asheboro")
    assert [n for n, _ in seen] == ["list_files", "csv_rows"]
    assert row["rows_grade"] is None and row["right_call"] is None
    assert (row["hit"], row["missed"], row["truth"]) == (0, 77, 77)


def test_first_reply_must_be_a_tool_call():
    seen = []

    def gen(messages, opts):
        seen.append(opts["schema"])
        return ro.stub_gen(messages, opts)
    _run("graph", "asheboro", gen=gen)
    assert ro.FINAL not in seen[0]["anyOf"] and ro.FINAL in seen[1]["anyOf"]


def test_budget_sends_one_closing_request():
    def loops(messages, opts):
        if messages[-1]["content"] == ro.OVER:
            return {"text": json.dumps({"final": {"pwsids": [], "raleigh_reached": False, "first_system": ""}}), "usage": {}}
        return {"text": json.dumps({"tool": "list_files", "arguments": {}}), "usage": {}}
    row, seen, _ = _run("flat", "osborne", gen=loops)
    assert row["status"] == "budget" and row["reason"] == "tool_calls" and row["parsed"]
    assert len(seen) == ro.MAX_TOOL_CALLS == 40


def test_unparseable_reply_is_kept_and_misses_everything():
    row, _, _ = _run("graph", "asheboro", gen=lambda m, o: {"text": "not json", "usage": {}})
    assert row["status"] == "unparseable" and not row["parsed"] and row["missed"] == 77 and row["right_call"] is False


def test_row_has_every_harness_row_key():
    row, _, _ = _run("graph", "osborne")
    harness_keys = {"event", "outfall", "arm", "run", "mode", "stub", "model", "effort", "status", "reason", "tool_calls", "requests",
                    "input_tokens", "uncached_input_tokens", "cache_write_tokens", "cache_read_tokens", "output_tokens", "usd", "wall_s",
                    "models_served", "fallback", "started_at", "transcript", *grade.Score.__annotations__}
    assert harness_keys <= set(row)
    assert row["usd"] == 0.0 and row["model"] == "Qwen3.5-4B-q4f16_1-MLC"


def test_trim_drops_oldest_exchange_pairs():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}] + \
        [{"role": r, "content": "x" * 4000} for _ in range(10) for r in ("assistant", "user")]
    dropped = ro.trim(msgs)
    assert dropped > 0 and msgs[0]["content"] == "s" and msgs[1]["content"] == "q"
    assert ro.est_tokens(msgs) <= ro.CTX - ro.MAX_TOKENS - 300


def test_plan_order_and_pass_line():
    p = ro.plan(CFG)
    assert len(p) == 18 and [x[0] for x in p[:6]] == [1] * 6 and p[0][2] == "flat"
    rows = [{"event": e, "arm": a, "recall": r, "missed": m, "tool_calls": c, "rows_grade": None}
            for e in ("asheboro", "chemours", "osborne") for a, r, m, c in (("graph", 1.0, 0, 1), ("flat", 0.0, 77, 8)) for _ in range(3)]
    assert ro.pass_line(rows) == (True, True, True)
    for r, x in zip([r for r in rows if (r["event"], r["arm"]) == ("chemours", "graph")], (13 / 14, 13 / 14, 1.0)):
        r["recall"] = x  # the pilot's 13 of 14 in the median run
    assert ro.pass_line(rows) == (False, False, True)


def test_miss_option_and_no_credential_names():
    assert ro.miss_option("x\nMISS-OPTION: b\n") == "b"
    assert ro.miss_option("MISS-OPTION: OWNER\n") is None
    assert ro.miss_option((ROOT / ro.PREREG).read_text()) == "b"
    assert "ANTHROPIC" not in (ROOT / "tools" / "record_open.py").read_text()
    assert "ANTHROPIC" not in (ROOT / "eval" / "open" / "tab.js").read_text()


def test_prereg_states_the_recorder_constants():
    text = (ROOT / ro.PREREG).read_text()
    for s in (ro.MODEL, ro.WEBLLM, "16,384", "1,100", "40 tool calls", "300 s", "6,000", "0.7", "0.8", ro.GRAPH_SYSTEM, ro.ANSWER):
        assert s in text, s
