"""The eval harness, driven by a scripted stub client with sockets blocked (tests/eval/conftest.py)."""
import csv
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from eval import arms, grade, harness, report, truth

ROOT = Path(__file__).resolve().parent.parent.parent
CFG = truth.config()
FAKE_KEY = "sk-ant-test-FAKEKEY-0123456789abcdef"


# --- Truth ------------------------------------------------------------------------------------

def test_truth_matches_the_pinned_counts():
    t = truth.all_truth()
    assert len(t["asheboro"]["pwsids"]) == 77
    assert len(t["chemours"]["pwsids"]) == 14
    for e in t.values():
        assert len(set(e["pwsids"])) == len(e["pwsids"])
        assert e["first_system"] == e["pwsids"][0]
        assert e["raleigh_reached"] == (CFG["raleigh_pwsid"] in e["pwsids"])
    assert truth.truth("NC0026123001") == t["asheboro"]


# --- Grader -----------------------------------------------------------------------------------

TRUTH = {"pwsids": [f"NC{n:07d}" for n in range(77)], "raleigh_reached": False, "first_system": "NC0000000"}


def answer(pwsids, raleigh=False, first="NC0000000"):
    return "Here is the list.\n\n```json\n" + json.dumps({"pwsids": pwsids, "raleigh_reached": raleigh, "first_system": first}) + "\n```"


def test_grader_perfect_answer():
    s = grade.grade(answer([" nc0000000 ", *TRUTH["pwsids"]]), TRUTH)  # trimmed, upper-cased, de-duplicated
    assert (s["recall"], s["precision"], s["missed"], s["extra"], s["answered"]) == (1.0, 1.0, 0, 0, 77)
    assert s["parsed"] and s["raleigh_ok"] and s["first_ok"]


def test_grader_fifteen_missing():
    s = grade.grade(answer(TRUTH["pwsids"][:62]), TRUTH)
    assert (s["missed"], s["hit"], s["extra"], s["precision"]) == (15, 62, 0, 1.0)
    assert s["recall"] == pytest.approx(62 / 77)


def test_grader_extra_systems_and_wrong_facts():
    s = grade.grade(answer(TRUTH["pwsids"] + ["NC9999991", "NC9999992"], raleigh=True, first="NC0000005"), TRUTH)
    assert (s["recall"], s["missed"], s["extra"]) == (1.0, 0, 2)
    assert s["precision"] == pytest.approx(77 / 79)
    assert not s["raleigh_ok"] and not s["first_ok"]


@pytest.mark.parametrize("text", [None, "", "I could not finish.", '```json\n{"pwsids": ["NC0000000", \n```', '{"systems": ["NC0000000"]}'])
def test_grader_malformed_or_missing_json_scores_zero(text):
    s = grade.grade(text, TRUTH)
    assert not s["parsed"]
    assert (s["recall"], s["precision"], s["missed"], s["raleigh_ok"], s["first_ok"]) == (0.0, None, 77, False, False)


def test_grader_takes_the_last_answer_block_and_tolerates_wrong_types():
    text = answer(["NC0000001"]) + "\nCorrection:\n" + answer(TRUTH["pwsids"][:3])
    assert grade.grade(text, TRUTH)["hit"] == 3
    s = grade.grade('{"pwsids": "NC0000000", "raleigh_reached": "false", "first_system": 7}', TRUTH)
    assert s["parsed"] and s["answered"] == 0 and not s["raleigh_ok"] and not s["first_ok"]


# --- The loop: request shape and budgets ------------------------------------------------------

class FakeArm:
    name = "fake"
    system = "You are a test."
    tools = [{"name": "look", "description": "Look.", "input_schema": {"type": "object", "properties": {}}}]

    def __init__(self, result="rows"):
        self.result, self.calls = result, 0

    def call(self, name, args):
        self.calls += 1
        return self.result, False

    def close(self):
        pass


def always_tool(kwargs, n):
    return harness.stub_reply([{"type": "tool_use", "id": f"t{n}", "name": "look", "input": {}}], "tool_use")


def test_request_shape_same_settings_in_every_arm():
    client = harness.ScriptedClient(lambda k, n: harness.stub_reply([{"type": "text", "text": answer([])}], "end_turn"))
    measured, transcript = harness.run_one(client, FakeArm(), "q", CFG, harness.Session())
    (req,) = client.requests
    assert req["model"] == "claude-sonnet-5-5" and req["output_config"] == {"effort": "medium"}
    assert req["cache_control"] == {"type": "ephemeral"}
    assert req["fallbacks"] == "default" and req["betas"] == ["server-side-fallback-2026-07-01"]
    assert "thinking" not in req and "tool_choice" not in req
    assert req["max_tokens"] == 16000 and req["system"] == FakeArm.system
    assert measured["status"] == "ok" and measured["tool_calls"] == 0 and transcript["messages"][0]["content"] == "q"


def test_tool_call_cap_stops_the_run_and_marks_it_budget():
    arm, client = FakeArm(), harness.ScriptedClient(always_tool)
    measured, transcript = harness.run_one(client, arm, "q", CFG, harness.Session())
    assert measured["status"] == "budget" and measured["reason"] == "tool_calls"
    assert measured["tool_calls"] == arm.calls == harness.MAX_TOOL_CALLS == 40
    assert client.calls == 41  # forty turns with a tool call, then the one closing request
    last = transcript["messages"][-2]["content"]
    assert harness.OVER in last[-1]["text"] and "40 of 40 tool calls used" in last[-1]["text"]


def test_a_closing_answer_after_the_cap_is_graded_and_extra_calls_are_refused():
    def script(kwargs, n):
        if n <= 20:  # two tool calls per turn: the cap lands mid-batch on none, exactly at 40
            return harness.stub_reply([{"type": "tool_use", "id": f"a{n}", "name": "look", "input": {}},
                                       {"type": "tool_use", "id": f"b{n}", "name": "look", "input": {}}], "tool_use")
        return harness.stub_reply([{"type": "text", "text": answer(TRUTH["pwsids"][:10])}], "end_turn")
    arm, client = FakeArm(), harness.ScriptedClient(script)
    measured, _ = harness.run_one(client, arm, "q", CFG, harness.Session())
    assert measured["status"] == "budget" and arm.calls == 40 and client.calls == 21
    assert grade.grade(measured["final_text"], TRUTH)["hit"] == 10


def test_input_token_cap_stops_the_run():
    client = harness.ScriptedClient(lambda k, n: harness.stub_reply(
        [{"type": "tool_use", "id": f"t{n}", "name": "look", "input": {}}], "tool_use", input_tokens=150_000))
    arm = FakeArm()
    measured, _ = harness.run_one(client, arm, "q", CFG, harness.Session())
    assert measured["status"] == "budget" and measured["reason"] == "input_tokens"
    assert arm.calls == 2 and client.calls == 4  # 450k after the third reply: its call is refused, one closing request follows
    assert measured["input_tokens"] == 600_000


def test_wall_time_cap_stops_the_run():
    ticks = iter(range(0, 10_000, 250))
    measured, _ = harness.run_one(harness.ScriptedClient(always_tool), FakeArm(), "q", CFG, harness.Session(), clock=lambda: next(ticks))
    assert measured["status"] == "budget" and measured["reason"] == "wall_time"


def test_dollar_cap_stops_the_run_and_the_session(tmp_path):
    session = harness.Session(cap=0.10, reserve=0.02)
    client = harness.ScriptedClient(lambda k, n: harness.stub_reply(
        [{"type": "tool_use", "id": f"t{n}", "name": "look", "input": {}}], "tool_use", input_tokens=10_000, output_tokens=1_000))  # $0.03 a request
    logged = []
    rows = harness.run_session(client, "full", tmp_path, stub=True, session=session, arm_factory=lambda name: FakeArm(),
                               truths={e["id"]: TRUTH for e in CFG["events"]}, log=logged.append)
    assert [r["status"] for r in rows] == ["budget"] and rows[0]["reason"] == "session_usd"
    assert client.calls == 3 and session.usd == pytest.approx(0.09) and session.usd < session.cap
    assert session.stopped and any(line.startswith("Stopped before") for line in logged)
    assert harness.cost({"uncached_input_tokens": 1_000_000, "cache_write_tokens": 1_000_000, "cache_read_tokens": 1_000_000,
                         "output_tokens": 1_000_000}) == pytest.approx(2 + 2.5 + 0.1 + 10)


def test_an_api_error_marks_the_row_error_and_resume_reruns_it_once(tmp_path):
    def boom(kwargs, n):
        raise RuntimeError("connection reset")
    truths = {e["id"]: TRUTH for e in CFG["events"]}
    rows = harness.run_session(harness.ScriptedClient(boom), "pilot", tmp_path, stub=True, arm_factory=lambda name: FakeArm(), truths=truths, log=lambda s: None)
    assert [(r["status"], r["recall"]) for r in rows] == [("error", 0.0)] * 2 and "connection reset" in rows[0]["reason"]
    with pytest.raises(harness.Refused, match="--resume"):
        harness.run_session(harness.ScriptedClient(boom), "pilot", tmp_path, stub=True, arm_factory=lambda name: FakeArm(), truths=truths)
    ok = harness.ScriptedClient(lambda k, n: harness.stub_reply([{"type": "text", "text": answer(TRUTH["pwsids"])}], "end_turn"))
    again = harness.run_session(ok, "pilot", tmp_path, stub=True, resume=True, arm_factory=lambda name: FakeArm(), truths=truths, log=lambda s: None)
    assert [r["status"] for r in again] == ["ok", "ok"] and again[0]["transcript"].endswith("-try2.json")
    assert harness.run_session(ok, "pilot", tmp_path, stub=True, resume=True, arm_factory=lambda name: FakeArm(), truths=truths) == []
    kept, errored = report.latest(harness.load_rows(tmp_path / "rows.jsonl"))
    assert len(kept) == 2 and all(r["status"] == "ok" for r in kept) and len(errored) == 2


# --- Flat tools: confinement and behaviour ----------------------------------------------------

@pytest.fixture
def raw(tmp_path):
    root = tmp_path / "data" / "raw"
    root.mkdir(parents=True)
    with (root / "NC_SDWA_FACILITIES.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerows([["PWSID", "FACILITY_TYPE_CODE", "SELLER_PWSID"], ["NC0000001", "CC", "NC0000002"], ["NC0000003", "WL", ""], ["NC0000004 ", "CC", "NC0000002"]])
    (root / "nc_surface_intakes.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-79.5, 35.5]}, "properties": {"PWS_ID": "NC0000002   ", "Source_Name": "DEEP RIVER"}}]}))
    (root / "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-79.1234567, 35.1], [-79.2, 35.2], [-79.3, 35.3000004]]},
         "properties": {"COMID": 11, "GNIS_NAME": "Deep River", "LENGTHKM": 1.5}},
        {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-79.3, 35.3], [-79.4, 35.4]] * 400},
         "properties": {"COMID": 12, "GNIS_NAME": None, "LENGTHKM": 2.0}}]}))
    (root / "ky_surface_intakes.geojson").write_text("{}")  # in the folder, not on the list
    (tmp_path / ".env").write_text(f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
    (root / ".env").write_text(f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
    (tmp_path / "store").mkdir()
    (tmp_path / "store" / "first-call.rl").write_text("store bytes")
    return root


@pytest.mark.parametrize("file", [
    "../.env", ".env", "../../.env", "../store/first-call.rl", "/etc/passwd", "ky_surface_intakes.geojson",
    "./NC_SDWA_FACILITIES.csv", "sub/../NC_SDWA_FACILITIES.csv", "NC_SDWA_FACILITIES.csv/../.env", "", "NC_SDWA_FACILITIES.csv\x00.env",
    "../../web/data/graph.json", "../../agent/prompt.md"])
def test_path_traversal_is_refused_by_every_tool(raw, file):
    arm = arms.FlatArm(raw)
    for name, args in (("grep", {"file": file, "pattern": "."}), ("read_lines", {"file": file, "start": 1}),
                       ("csv_rows", {"file": file, "column": "PWSID", "equals": "x"})):
        text, is_error = arm.call(name, args)
        assert is_error and ("refused" in text or "must be one of" in text), (name, text)
        assert FAKE_KEY not in text and "store bytes" not in text


def test_a_symlink_on_the_list_that_points_outside_is_refused(raw, tmp_path):
    (raw / "NC_ICIS_PERMITS.csv").symlink_to(tmp_path / ".env")
    text, is_error = arms.FlatArm(raw).call("read_lines", {"file": "NC_ICIS_PERMITS.csv", "start": 1})
    assert is_error and "refused" in text and FAKE_KEY not in text
    assert FAKE_KEY not in arms.FlatArm(raw).call("list_files", {})[0]


def test_flat_tools_read_csv_and_present_geojson_one_feature_per_line(raw):
    arm = arms.FlatArm(raw)
    listing, err = arm.call("list_files", {})
    assert not err and "NC_SDWA_FACILITIES.csv" in listing and "4 lines" in listing and "ky_surface" not in listing and ".env" not in listing
    assert "not present" in listing  # the allowed files this fixture leaves out
    text, err = arm.call("csv_rows", {"file": "NC_SDWA_FACILITIES.csv", "column": "SELLER_PWSID", "equals": " NC0000002", "columns": ["PWSID"]})
    assert not err and text.splitlines() == ["2 rows in NC_SDWA_FACILITIES.csv where SELLER_PWSID equals 'NC0000002'; showing 2",
                                             '{"PWSID":"NC0000001"}', '{"PWSID":"NC0000004 "}']
    text, _ = arm.call("csv_rows", {"file": "nc_surface_intakes.geojson", "column": "PWS_ID", "equals": "NC0000002"})
    assert json.loads(text.splitlines()[1]) == {"PWS_ID": "NC0000002   ", "Source_Name": "DEEP RIVER", "lon": -79.5, "lat": 35.5}
    flow = "nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson"
    text, _ = arm.call("csv_rows", {"file": flow, "column": "COMID", "equals": 11})  # a number matches a number
    row = json.loads(text.splitlines()[1])
    assert (row["from_lon"], row["to_lat"]) == (-79.123457, 35.3) and "coords" not in row  # six decimals, as pipeline.nhd rounds
    text, _ = arm.call("csv_rows", {"file": flow, "column": "from_lat", "equals": "35.3", "columns": ["COMID", "coords"]})
    assert json.loads(text.splitlines()[1])["COMID"] == 12 and len(json.loads(text.splitlines()[1])["coords"]) == 800
    text, _ = arm.call("grep", {"file": flow, "pattern": '"COMID":12', "max_lines": 5})
    assert text.startswith("1 matching lines") and "line cut at 2000" in text and len(text) < 2200
    text, _ = arm.call("read_lines", {"file": "NC_SDWA_FACILITIES.csv", "start": 2, "count": 1})
    assert text.splitlines() == ["NC_SDWA_FACILITIES.csv: lines 2 to 2 of 4", "2: NC0000001,CC,NC0000002"]
    for name, args, want in (("csv_rows", {"file": flow, "column": "nope", "equals": "1"}, "no column"),
                             ("grep", {"file": flow, "pattern": "("}, "bad regular expression"),
                             ("grep", {"file": flow}, "bad arguments"), ("read_lines", {"file": flow, "start": 0}, "whole number"),
                             ("delete_file", {"file": flow}, "unknown tool")):
        text, err = arm.call(name, args)
        assert err and want in text


def test_flat_prompt_documents_every_file_and_column():
    system = arms.flat_system()
    assert "{" not in system and "—" not in system and "—" not in arms.SCHEMA_ONLY_SYSTEM
    for name in arms.FLAT_FILES:
        assert name in system
    assert {t["name"] for t in arms.FLAT_TOOL_DEFS} == {"list_files", "grep", "read_lines", "csv_rows"}
    if not all((arms.RAW / f).is_file() for f in arms.FLAT_FILES):
        pytest.skip("data/raw is not on this machine; the column lists were checked where it is")
    tools = arms.FlatTools()
    for name in arms.FLAT_FILES:
        assert list(tools._table(name)[0]) == arms.FLAT_COLUMNS[name].split(","), name


# --- Transcripts and the key -----------------------------------------------------------------

def test_transcripts_and_rows_never_contain_the_key(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)

    def leaky(kwargs, n):  # a model that echoes the key in its text and in a tool argument
        if not any(m["role"] == "assistant" for m in kwargs["messages"]):
            return harness.stub_reply([{"type": "text", "text": f"key {FAKE_KEY}"},
                                       {"type": "tool_use", "id": f"t{n}", "name": "look", "input": {"q": FAKE_KEY}}], "tool_use")
        return harness.stub_reply([{"type": "text", "text": f"{FAKE_KEY}\n" + answer(TRUTH["pwsids"])}], "end_turn")
    rows = harness.run_session(harness.ScriptedClient(leaky), "pilot", tmp_path, stub=True, arm_factory=lambda name: FakeArm(result=f"tool saw {FAKE_KEY}"),
                               truths={e["id"]: TRUTH for e in CFG["events"]}, log=lambda s: None)
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert len(files) == 2 + 1 + 2 and len(rows) == 2  # two transcripts, rows.jsonl, two prompts
    for p in files:
        assert FAKE_KEY not in p.read_text(), p
    assert "[REDACTED]" in (tmp_path / rows[0]["transcript"]).read_text()
    assert not any(k.upper().startswith("ANTHROPIC") for k in arms._child_env())


# --- Report -----------------------------------------------------------------------------------

def fixture_rows(flat_missed=20, flat_tools=12, relate_recall=1.0):
    rows = []
    for n in (1, 2, 3):
        for e in ("asheboro", "chemours", "osborne"):
            for arm in ("flat", "relate"):
                flat = arm == "flat"
                rows.append({"event": e, "arm": arm, "run": n, "status": "ok", "stub": False, "model": "claude-sonnet-5-5", "effort": "medium",
                             "recall": 0.74 if flat else relate_recall, "precision": 0.9 if flat else 1.0, "missed": flat_missed if flat else 0,
                             "extra": 2 if flat else 0, "raleigh_ok": True, "first_ok": not flat, "tool_calls": flat_tools if flat else 4,
                             "input_tokens": 300_000 if flat else 60_000, "output_tokens": 5_000, "usd": 0.4 if flat else 0.1, "fallback": False,
                             "prereg_commit": "abc123def4567890", "reason": None})
    return rows


EVENTS = [e["id"] for e in CFG["events"]]


def test_report_renders_from_fixture_rows():
    rows = fixture_rows()
    text = report.render(rows, EVENTS, "b")
    assert "Pass line: met." in text and "Pre-registration commit: abc123def456" in text
    assert "| asheboro | flat | 3 | 0.74 | 20 | 12 |" in text and text.count("| ok |") == 18
    assert "—" not in text and "stub" not in text
    assert len(report.table(rows).splitlines()) == 19
    assert report.verdict(fixture_rows(flat_missed=14, flat_tools=12), EVENTS)["passed"] is True   # three times the tool calls
    assert report.verdict(fixture_rows(flat_missed=15, flat_tools=4), EVENTS)["passed"] is True    # fifteen missed
    assert report.verdict(fixture_rows(flat_missed=14, flat_tools=11), EVENTS)["passed"] is False  # neither
    assert report.verdict(fixture_rows(relate_recall=0.94), EVENTS)["passed"] is False


def test_report_states_a_miss_with_the_owners_option_and_an_incomplete_set():
    miss = fixture_rows(flat_missed=3, flat_tools=5)
    assert "Pass line: missed." in report.render(miss, EVENTS, "a") and "publish nothing" in report.render(miss, EVENTS, "a")
    assert "one sentence under Limits" in report.render(miss, EVENTS, "b")
    part = [r for r in fixture_rows() if r["run"] == 1]
    assert "Pass line: not decided." in report.render(part, EVENTS, "b") and report.verdict(part, EVENTS)["passed"] is None
    stub = [{**r, "stub": True} for r in fixture_rows()]
    assert "measure nothing" in report.render(stub, EVENTS)
    mixed = fixture_rows()
    mixed[0]["prereg_commit"] = "ffff000011112222"
    assert "more than one pre-registration" in report.render(mixed, EVENTS)


# --- The pre-registration gate ---------------------------------------------------------------

def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                   cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    for rel in (harness.PREREG, *harness.CLEAN):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    git(tmp_path, "init", "-q")
    return tmp_path


def set_option(repo, value):
    p = repo / harness.PREREG
    lines = [f"MISS-OPTION: {value}" if line.startswith("MISS-OPTION:") else line for line in p.read_text().splitlines()]
    p.write_text("\n".join(lines) + "\n")


def test_live_run_is_refused_until_the_preregistration_is_committed_clean_and_decided(repo):
    with pytest.raises(harness.Refused, match="not committed"):
        harness.check_prereg(repo)
    set_option(repo, "UNDECIDED")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "prereg")
    with pytest.raises(harness.Refused, match="MISS-OPTION"):
        harness.check_prereg(repo)

    set_option(repo, "b")
    with pytest.raises(harness.Refused, match="uncommitted changes"):  # decided, but dirty
        harness.check_prereg(repo)
    git(repo, "commit", "-q", "-am", "owner picks b")
    info = harness.check_prereg(repo)
    assert info["miss_option"] == "b" and len(info["prereg_commit"]) == 40 and info["fingerprint"] == harness.fingerprint(repo)

    with (repo / harness.PREREG).open("a") as f:
        f.write("\nA quiet edit after the fact.\n")
    with pytest.raises(harness.Refused, match="uncommitted changes"):
        harness.check_prereg(repo)
    git(repo, "checkout", "--", harness.PREREG)

    with (repo / "eval" / "questions.json").open("a") as f:
        f.write("\n")
    with pytest.raises(harness.Refused, match="eval/questions.json"):
        harness.check_prereg(repo)


def test_a_change_after_a_live_row_needs_a_new_preregistration_commit(repo):
    set_option(repo, "a")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "prereg")
    info = harness.check_prereg(repo)
    live = repo / "eval" / "results" / "pilot"
    live.mkdir(parents=True)
    (live / "rows.jsonl").write_text(json.dumps({"stub": False, "fingerprint": info["fingerprint"], "prereg_commit": info["prereg_commit"]}) + "\n")
    assert harness.check_prereg(repo)["prereg_commit"] == info["prereg_commit"]

    with (repo / "eval" / "arms.py").open("a") as f:
        f.write("# a prompt tweak after the pilot\n")
    git(repo, "commit", "-q", "-am", "tune")
    with pytest.raises(harness.Refused, match="changed after a live run"):
        harness.check_prereg(repo)
    with (repo / harness.PREREG).open("a") as f:
        f.write("\nNote: the flat prompt changed after the pilot, because of X.\n")
    git(repo, "commit", "-q", "-am", "note the change")
    assert harness.check_prereg(repo)["prereg_commit"] != info["prereg_commit"]


@pytest.mark.parametrize("text,want", [("MISS-OPTION: a\n", "a"), ("x\nMISS-OPTION: b  \ny\n", "b"), ("MISS-OPTION: UNDECIDED\n", None),
                                       ("MISS-OPTION: a\nMISS-OPTION: b\n", None), ("MISS-OPTION: a or b\n", None), ("", None),
                                       ("  MISS-OPTION: a\n", None), ("MISS-OPTION:\n", None)])
def test_miss_option_needs_exactly_one_line_naming_a_or_b(text, want):
    assert harness.miss_option(text) == want


def test_the_preregistration_holds_the_question_the_harness_asks_and_both_miss_options():
    text = (ROOT / harness.PREREG).read_text()
    assert CFG["question"] in text and CFG["answer_format"] in text
    assert "OWNER DECIDES BEFORE THE LIVE RUN" in text and "Option a: publish nothing" in text and "Option b: keep" in text
    assert len([line for line in text.splitlines() if line.startswith("MISS-OPTION:")]) == 1
    assert "—" not in text
    for e in CFG["events"]:
        assert e["outfall"] in text
    assert harness.question_for(CFG, CFG["events"][0]).startswith("A spill is reported at Asheboro WWTP, NPDES outfall NC0026123001,")
    assert (harness.MAX_TOOL_CALLS, harness.MAX_INPUT_TOKENS, harness.MAX_WALL_S, harness.SESSION_CAP_USD) == (40, 400_000, 600, 25.0)
    assert [(n, e["id"], a) for n, e, a in harness.plan(CFG, "pilot", False)] == [(1, "asheboro", "flat"), (1, "asheboro", "relate")]
    assert len(harness.plan(CFG, "full", False)) == 18 and len(harness.plan(CFG, "full", True)) == 27


# --- The dry run, end to end -----------------------------------------------------------------

def test_dry_run_completes_18_runs_with_zero_network_calls(capsys, no_sockets):
    assert harness.main(["--dry-run"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("DRY RUN.") and out[1].split()[:4] == ["event", "arm", "run", "status"]
    body = [line.split() for line in out[2:20]]
    assert len(body) == 18 and {(r[0], r[1], r[2]) for r in body} == {(e, a, str(n)) for e in EVENTS for a in ("flat", "relate") for n in (1, 2, 3)}
    assert all(r[3] == "ok" for r in body)
    assert all(r[4] == "1.00" and r[5] == "1.00" for r in body if r[1] == "relate")  # the real server answered the stub's one statement
    assert out[20].startswith("18 runs, ") and ", 0 API calls." in out[20]
    assert no_sockets == []
    results = Path(out[20].rsplit(": ", 1)[1])
    rows = harness.load_rows(results / "rows.jsonl")
    assert len(rows) == 18 and all(r["stub"] and r["mode"] == "dry-run" for r in rows)
    assert len(list((results / "transcripts").glob("*.json"))) == 18 and ROOT not in results.parents  # never into eval/results
    shutil.rmtree(results)
