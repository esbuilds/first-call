"""Every ```sh block in README.md runs here, and where the README shows its output (the ```text block
right after it) the output must match line for line. A block this test can't run is listed in NOT_RUN
with the reason. A new block is run unless it's listed, so a README command can't go stale unnoticed:
wave 3 B's $max_sales broke the headline call-list command and nothing failed.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# The block's first command line starts with this -> why it isn't run here.
NOT_RUN = {
    "git clone": "clones from GitHub; make layout and make tour check the page make demo serves",
    "relate serve --database store/first-call.rl --read-only --bolt 7687 --bolt-identity": "the Bolt example needs the neo4j driver, which isn't in requirements.txt",
    "STORE=": "fetches the store from GitHub; tools/check_neo4j_tools.py runs this section against a local copy",
    "relate serve --database :memory: --load": "tools/check_neo4j_tools.py runs it with Neo4j Browser",
    "make agent": "needs an API key or a Claude client",
    "python3.12 -m venv": "the setup steps this test runs inside",
    "npm test": "the test suites themselves",
}


def blocks():
    text = (ROOT / "README.md").read_text()
    out = []
    for m in re.finditer(r"```sh\n(.*?)```", text, re.S):
        shown = re.match(r"\s*```text\n(.*?)```", text[m.end():], re.S)
        first = next(l for l in m.group(1).splitlines() if l.strip() and not l.startswith("#"))
        out.append((text[:m.start()].count("\n") + 1, first, m.group(1), shown.group(1) if shown else None))
    return out


def lines(s):
    return [l.strip() for l in s.strip().splitlines()]


@pytest.mark.parametrize("line, first, cmd, shown", [pytest.param(*b, id=f"README:{b[0]}") for b in blocks()])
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
        assert lines(run.stdout) == lines(shown), f"README line {line}: output differs\nstderr: {run.stderr[-1000:]}"


def test_not_run_entries_still_match_a_block():
    firsts = [b[1] for b in blocks()]
    for key in NOT_RUN:
        assert any(f.startswith(key) for f in firsts), f"NOT_RUN entry {key!r} matches no README block; remove it"
