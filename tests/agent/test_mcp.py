"""Relate's MCP stdio server on a work copy of the shipped store (Task 9).

Drives `relate serve --mcp stdio` with newline-delimited JSON-RPC over subprocess pipes.
"""
import hashlib
import json
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from test_intakes import NOTICE  # noqa: E402

from pipeline.build_store import RELATE_CLI, STORE  # noqa: E402
from pipeline.queries import QUERIES  # noqa: E402

NOTICE_PWSIDS = {i.split("-")[0] for i in NOTICE.values()}

ASHEBORO = "NC0026123001"
TIMEOUT = 30


class Mcp:
    def __init__(self, db: Path):
        self.proc = subprocess.Popen([RELATE_CLI, "serve", "-d", str(db), "--mcp", "stdio"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.lines: queue.Queue = queue.Queue()
        threading.Thread(target=lambda: [self.lines.put(x) for x in self.proc.stdout], daemon=True).start()
        self.n = 0
        self.transcript: list[tuple[str, dict]] = []

    def send(self, obj: dict) -> None:
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def call(self, method: str, params: dict | None = None) -> dict:
        self.n += 1
        req = {"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}
        self.send(req)
        while True:
            reply = json.loads(self.lines.get(timeout=TIMEOUT))
            if reply.get("id") == self.n:
                self.transcript += [("->", req), ("<-", reply)]
                return reply

    def tool(self, name: str, **args) -> list[dict] | dict:
        reply = self.call("tools/call", {"name": name, "arguments": args})
        assert "error" not in reply, reply
        res = reply["result"]
        assert not res.get("isError"), res
        return json.loads(res["content"][0]["text"])

    def close(self) -> None:
        self.proc.kill()
        self.proc.wait(timeout=TIMEOUT)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_mcp_tools_and_hero(tmp_path):
    work = tmp_path / "work.rl"
    shutil.copy(STORE, work)
    before = sha(STORE)
    mcp = Mcp(work)
    try:
        init = mcp.call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                       "clientInfo": {"name": "test", "version": "0"}})
        assert init["result"]["serverInfo"]["name"] == "relate-mcp"
        mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools = {t["name"] for t in mcp.call("tools/list")["result"]["tools"]}
        assert {"read_cypher", "write_cypher", "get_schema"} <= tools

        rows = mcp.tool("read_cypher", statement=QUERIES["call_list_river"], parameters={"start_id": ASHEBORO})
        rows = rows["rows"] if isinstance(rows, dict) else rows
        assert {r["pwsid"] for r in rows} == NOTICE_PWSIDS

        run = ("CREATE (:Run {id: $id, started_at: $at, source: 'test', query: 'call_list_river', "
               "result_summary: 'ten river systems'})")
        mcp.tool("write_cypher", statement=run, parameters={"id": "run-test-1", "at": "2026-11-13T00:00:00Z"})
        n = mcp.tool("read_cypher", statement="MATCH (r:Run) RETURN count(r) AS n")
        n = n["rows"] if isinstance(n, dict) else n
        assert n[0]["n"] == 1
    finally:
        mcp.close()
    assert sha(STORE) == before, "the shipped store must not change"


def test_prompt_embeds_the_templates_verbatim():
    prompt = (Path(__file__).resolve().parent.parent.parent / "agent" / "prompt.md").read_text()
    for name in ("find_start", "call_list_river", "call_list_buyers", "reach_check", "utility_by_pwsid", "seg_names"):
        assert QUERIES[name] in prompt, f"agent/prompt.md has drifted from the {name} template"
    assert "—" not in prompt


def test_configs_run_relate_on_the_work_copy():
    root = Path(__file__).resolve().parent.parent.parent
    desktop = json.loads((root / "agent" / "claude_desktop_config.json").read_text())["mcpServers"]["first-call"]
    code = json.loads((root / ".mcp.json").read_text())["mcpServers"]["first-call"]
    # Claude Desktop starts a second server for Cowork and Code sessions; only read-only opens share the file.
    assert desktop["args"][-5:] == ["-d", "/ABSOLUTE/PATH/TO/first-call/store/first-call.work.rl", "--read-only", "--mcp", "stdio"]
    assert code["command"] == "relate" and code["args"] == ["serve", "-d", "store/first-call.work.rl", "--mcp", "stdio"]
