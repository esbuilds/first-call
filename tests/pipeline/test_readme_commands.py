"""Every ```sh block in README.md and the docs moved out of it runs here, and where the README shows its output (the ```text block
right after it) the output must match line for line. A block this test can't run is listed in NOT_RUN
with the reason. A new block is run unless it's listed, so a README command can't go stale unnoticed:
wave 3 B's $max_sales broke the headline call-list command and nothing failed.
"""
from __future__ import annotations
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# README.md and the files its sections moved to on 2026-11-28.
FILES = ["README.md", "docs/relate.md", "docs/agent.md", "docs/numbers.md", "docs/page.md", "docs/sources.md"]

# The block's first command line starts with this -> why it isn't run here.
NOT_RUN = {
    "git clone": "clones from GitHub; make layout and make tour check the page make demo serves",
    "relate serve --database store/first-call.rl --read-only --bolt 7687 --bolt-identity": "the Bolt example needs the neo4j driver, which isn't in requirements.txt",
    "STORE=": "fetches the store from GitHub; tools/check_neo4j_tools.py runs this section against a local copy",
    "relate serve --database :memory: --load": "tools/check_neo4j_tools.py runs it with Neo4j Browser",
    "make agent": "needs an API key or a Claude client",
    "python3 -m venv": "the setup steps this test runs inside a venv already",
    "npm test": "the test suites themselves",
    "relate --load https://": "fetches the store from GitHub; test_no_clone_blocks runs it on the committed store",
    "claude mcp add": "changes the reader's Claude Code config; tests/agent/test_serve_readonly.py runs the server it adds",
}


def blocks():
    out = []
    for name in FILES:
        text = (ROOT / name).read_text()
        for m in re.finditer(r"```sh\n(.*?)```", text, re.S):
            shown = re.match(r"\s*```text\n(.*?)```", text[m.end():], re.S)
            first = next(l for l in m.group(1).splitlines() if l.strip() and not l.startswith("#"))
            out.append((f"{name}:{text[:m.start()].count(chr(10)) + 1}", first, m.group(1), shown.group(1) if shown else None))
    return out


def lines(s):
    return [l.strip() for l in s.strip().splitlines()]


@pytest.mark.parametrize("line, first, cmd, shown", [pytest.param(*b, id=b[0]) for b in blocks()])
def test_readme_block(line, first, cmd, shown):
    reason = next((why for key, why in NOT_RUN.items() if first.startswith(key)), None)
    if reason:
        pytest.skip(reason)
    if "relate " in cmd and not shutil.which("relate"):
        pytest.skip("the relate CLI isn't on PATH")
    run = subprocess.run(["bash", "-c", cmd], cwd=ROOT, capture_output=True, text=True, timeout=120)
    if shown is None:
        assert run.returncode == 0, run.stderr[-2000:]
    else:
        assert lines(run.stdout) == lines(shown), f"{line}: output differs\nstderr: {run.stderr[-1000:]}"


def test_not_run_entries_still_match_a_block():
    firsts = [b[1] for b in blocks()]
    for key in NOT_RUN:
        assert any(f.startswith(key) for f in firsts), f"NOT_RUN entry {key!r} matches no block; remove it"


def test_readme_is_short_and_holds_no_held_markers():
    text = (ROOT / "README.md").read_text()
    assert len(text.split()) < 2000, f"README.md is {len(text.split())} words; move a section to docs/"
    for marker in ("HELD", "LANE-B", "PLACEHOLDER"):
        assert marker not in text, marker


LOAD = "relate --load https://raw.githubusercontent.com/esbuilds/first-call/main/store/first-call.rl"


@pytest.mark.parametrize("line, first, cmd, shown", [pytest.param(*b, id=b[0]) for b in blocks() if b[1].startswith(LOAD)])
def test_no_clone_blocks(line, first, cmd, shown):
    """The no-clone `relate --load <raw GitHub URL>` blocks, run on the committed store (the same bytes as
    GitHub's main): the output shown must match line for line."""
    if not shutil.which("relate"):
        pytest.skip("the relate CLI isn't on PATH")
    assert shown is not None, f"{line}: no output shown"
    run = subprocess.run(["bash", "-c", cmd.replace(LOAD, "relate -d store/first-call.rl --read-only")],
                         cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert lines(run.stdout) == lines(shown), f"{line}: output differs\nstderr: {run.stderr[-1000:]}"
