"""`relate serve --read-only`, the route the README's Neo4j Browser and Claude Desktop lines use.

test_mcp.py serves a writable work copy and expects write_cypher. This serves the committed store
itself with --read-only: no write_cypher tool, a CREATE through read_cypher is refused, nothing is
written, and the store's bytes don't change.
"""
from __future__ import annotations
import queue
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mcp import ASHEBORO, Mcp, sha  # noqa: E402

from pipeline.build_store import RELATE_CLI, STORE  # noqa: E402
from pipeline.queries import QUERIES  # noqa: E402


class ReadOnlyMcp(Mcp):
    def __init__(self, db: Path):  # Mcp.__init__ with --read-only; never opens the store writable
        self.proc = subprocess.Popen([RELATE_CLI, "serve", "-d", str(db), "--read-only", "--mcp", "stdio"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, bufsize=1)
        self.lines = queue.Queue()
        threading.Thread(target=lambda: [self.lines.put(x) for x in self.proc.stdout], daemon=True).start()
        self.n = 0
        self.transcript = []


def rows(result):
    return result["rows"] if isinstance(result, dict) else result


def test_read_only_serve_refuses_writes():
    before = sha(STORE)
    mcp = ReadOnlyMcp(STORE)
    try:
        mcp.call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                "clientInfo": {"name": "test", "version": "0"}})
        mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools = {t["name"] for t in mcp.call("tools/list")["result"]["tools"]}
        assert "write_cypher" not in tools
        assert {"read_cypher", "get_schema"} <= tools

        reply = mcp.call("tools/call", {"name": "read_cypher", "arguments": {"statement": "CREATE (:Probe {x: 1})"}})
        assert "error" in reply or reply["result"].get("isError"), reply
        assert rows(mcp.tool("read_cypher", statement="MATCH (p:Probe) RETURN count(p) AS n"))[0]["n"] == 0

        # Reads still work: the whole Asheboro call list.
        assert len(rows(mcp.tool("read_cypher", statement=QUERIES["call_list_one"],
                                 parameters={"start_id": ASHEBORO, "include_emergency": False, "max_sales": 3}))) == 77
    finally:
        mcp.close()
    assert sha(STORE) == before, "a read-only serve must not change the committed store"


def test_docs_mcp_call_gives_the_row_shown():
    """docs/relate.md "Ask it from Claude": its read_cypher statement, sent as written, gives the reply shown."""
    import json
    import re
    docs = (Path(__file__).resolve().parents[2] / "docs/relate.md").read_text()
    section = docs[docs.index("## Ask it from Claude, over MCP"):docs.index("## Explore the store with Relate")]
    statement = re.search(r"```cypher\n(.*?)```", section, re.S).group(1)
    shown = json.loads(re.search(r'"rows":(\[\{.*?\}\])', section).group(1))
    mcp = ReadOnlyMcp(STORE)
    try:
        mcp.call("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                "clientInfo": {"name": "test", "version": "0"}})
        mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        assert rows(mcp.tool("read_cypher", statement=statement)) == shown
        assert "Only MATCH queries are allowed for read-query" in section
        reply = mcp.call("tools/call", {"name": "read_cypher", "arguments": {"statement": "CREATE (:Probe)"}})
        assert reply["result"]["isError"] and "Only MATCH queries are allowed" in reply["result"]["content"][0]["text"]
    finally:
        mcp.close()
