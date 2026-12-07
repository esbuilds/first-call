"""Kill test for the Neo4j npm example: walks web/data/examples/neo4j-npm/ as the profile says, no network.

Built by tools/examples/software/build_neo4j_npm.py. A Neo4j package is reached when a range on its path admitted
one of the 18 bad releases.
"""
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_software_relate import count, rows_of

ROOT = Path(__file__).resolve().parents[2]
B = ROOT / "web/data/examples/neo4j-npm"
load = lambda n: json.loads((B / f"{n}.json").read_text())
graph, profile, about, recorded = (load(n) for n in ("graph", "profile", "about", "recorded"))
spec = importlib.util.spec_from_file_location("build_neo4j_npm", ROOT / "tools/examples/software/build_neo4j_npm.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
satisfies = build.satisfies

NODES = {n["id"]: n for l in ("Package", "Release") for n in graph["nodes"][l]}
DIRECT = ["@neo4j/graphql-plugin-auth@2.2.0", "@neo4j/graphql@7.2.11", "@neo4j/introspector@5.0.0", "neo4j-keygen@1.1.5"]


def edges(c):
    for g, (f, t) in graph["schema"]["rels"].items():
        if g.split(":")[0] == c["type"] and (f, t) == (c["from"], c["to"]):
            yield from graph["rels"][g]


def walk():
    """parent of each node reached from the start along the profile's carries (shallowest first)."""
    step = {}
    for c in profile["carries"]:
        for r in edges(c):
            src, dst = (r["a"], r["b"]) if c["along"] == "out" else (r["b"], r["a"])
            step.setdefault(src, []).append(dst)
    start = profile["start"]["default"]
    parent, front = {start: None}, [start]
    while front:
        nxt = []
        for x in front:
            for y in sorted(step.get(x, [])):
                if y not in parent:
                    parent[y] = x
                    nxt.append(y)
        front = nxt
    return parent


PARENT = walk()
PACKAGES = {n["id"]: n for n in graph["nodes"]["Package"]}
ROWS = rows_of(PARENT, PACKAGES)


# Range edge cases the answer relies on: caret on 0.x, tilde, x-ranges, hyphens, unions, pre-releases, exact pins.
CASES = [
    ("4.4.2", "^4.3.4", True), ("4.4.2", "~4.3.1", False), ("4.4.2", "4", True), ("4.4.2", "4.x", True),
    ("4.4.2", "*", True), ("4.4.2", "", True), ("4.4.2", "4.4.1", False), ("4.4.2", ">=4 <5", True),
    ("4.4.2", ">= 4.1.0 < 4.4.2", False), ("4.4.2", "^3.1.0 || ^4.1.1", True), ("4.4.2", "4.2.0 - 4.4", True),
    ("4.4.2", "4.2.0 - 4.4.1", False), ("4.4.2", "~4.4", True), ("4.4.2", "=4.4.2", True), ("4.4.2", "<=4.4", True),
    ("0.2.3", "^0.2.0", True), ("0.2.3", "^0.1.4", False), ("0.3.3", "^0.3.1", True), ("0.3.3", "~0.3", True),
    ("0.0.2", "^0.0.1", False), ("0.0.2", "^0.0", True), ("0.0.2", "^0.x", True), ("1.3.3", "^1.3.1", True),
    ("1.3.3", "1.3.x", True), ("2.1.1", "^2.0.0", True), ("2.1.1", "^1.9.0", False), ("5.6.1", "^5.0.0", True),
    ("5.6.1", "<5", False), ("5.6.1", ">5.6", False), ("5.6.1", ">5.5", True), ("9.0.1", "^9.0.0", True),
    ("4.5.0-rc.1", "^4.3.4", False), ("4.5.0-rc.1", "^4.5.0-beta", True), ("4.4.2-0", "<4.4.2", False),
    ("7.1.1", "7.1.1 - 7.1.1", True), ("10.2.1", "^10.0.0 || ^9", True), ("6.2.1", "^6.0.1", True),
]


def test_range_edge_cases():
    for v, r, want in CASES:
        assert satisfies(v, r) is want, (v, r)
    with pytest.raises(ValueError):
        satisfies("4.4.2", "latest")


NPM_SEMVER = Path(subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip() or "/x") / "npm/node_modules/semver" \
    if shutil.which("npm") else None


@pytest.mark.skipif(not (NPM_SEMVER and NPM_SEMVER.exists()), reason="npm's bundled semver is not installed here")
def test_ranges_agree_with_npm_semver():
    """Every edge case and every (range, bad release) pair in the graph reads the same in npm's own semver."""
    bad = [n["version"] for n in graph["nodes"]["Release"] if n.get("named")]
    pairs = [(v, r) for v, r, _ in CASES] + [(v, e["p"]["range"]) for g in graph["rels"] if g != "NAMED"
                                             for e in graph["rels"][g] for v in bad + [NODES[e["b"]]["version"]]]
    js = f"const s=require({json.dumps(str(NPM_SEMVER))});console.log(JSON.stringify({json.dumps(pairs)}.map(([v,r])=>s.satisfies(v,r))))"
    theirs = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    mine = [satisfies(v, r) for v, r in pairs]
    assert [p for p, a, b in zip(pairs, mine, theirs) if a != b] == []
    assert len(pairs) > 1000


def test_kill_numbers():
    named = graph["rels"]["NAMED"]
    assert len(named) == 18 == len({NODES[r["b"]]["pkg"] for r in named})
    assert about["notice"]["named"] == 18 and about["frozen"] == "2025-09-08"
    reached = sorted(r["key"] for r in ROWS)
    assert len(PACKAGES) == 40 and len(reached) == 16
    assert sorted(r["key"] for r in ROWS if r["hops"] == 2) == DIRECT
    assert sorted(r["hops"] for r in ROWS) == [2] * 4 + [3] * 2 + [4] * 10
    assert "neo4j-browser@5.26.2" in reached and "neo4j-driver@5.28.1" not in reached


def test_named_releases_match_osv():
    for r in graph["rels"]["NAMED"]:
        n = NODES[r["b"]]
        (aff,) = recorded["responses"][f"https://api.osv.dev/v1/vulns/{n['osv']}"]["affected"]
        assert (aff["package"]["name"], aff["versions"]) == (n["pkg"], [n["version"]])


def test_every_range_on_a_reached_path_holds_in_the_registry():
    """Each edge between reached nodes: the range is the manifest's, and it admits the release it points to."""
    bad = {n["id"] for n in graph["nodes"]["Release"] if n.get("named")}
    n = 0
    for g, rows in graph["rels"].items():
        for e in rows if g != "NAMED" else []:
            if e["a"] not in PARENT or e["b"] not in PARENT:
                continue
            a, b = NODES[e["a"]], NODES[e["b"]]
            m = recorded["responses"][f"https://registry.npmjs.org/{a['pkg']}/{a['version']}"]
            spec = {**m.get("optionalDependencies", {}), **m.get("dependencies", {})}
            assert spec[b["pkg"]] == e["p"]["range"], e
            assert satisfies(b["version"], e["p"]["range"]), e
            if e["b"] not in bad:
                assert b["published"] <= about["asOf"][:10], e
            n += 1
    assert n == 90


def test_roots_follow_the_stated_rule():
    orgs = {n for u, d in recorded["responses"].items() if "/-/org/" in u for n in d}
    names = {n["pkg"] for n in PACKAGES.values()}
    assert names | set(about["notCounted"]["publishedLater"]) == orgs | set(build.DRIVERS)
    assert about["rule"] == build.ROOTS_RULE and len(orgs) == 57


def test_headline_counts():
    got = {k: count(s, ROWS, graph) for k, s in about["counts"].items()}
    assert got == {"named": 18, "packages": 40, "reached": 16, "direct": 4}
    assert all("{" + f["v"] + "}" in about["headline"] for f in about["figures"])


def test_bundle_shape_and_words():
    assert sum(f.stat().st_size for f in B.iterdir()) < 1_000_000
    assert about["caveat"] == "A version range that admitted a compromised release, not a finding that a bad version was installed."
    assert profile["start"]["default"] in {n["id"] for n in graph["nodes"][profile["start"]["label"]]}
    text = json.dumps(recorded)
    assert not re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.sub(r"\b[\w./@-]+@\d[\w.-]*", "", text))  # no email address
    for key in ('"maintainers"', '"_npmUser"', '"author"', '"contributors"', '"credits"'):
        assert key not in text, key
    shown = json.dumps([profile, {k: v for k, v in about.items() if k != "caveat"}, graph["nodes"]]).lower()
    for word in ("infected", "compromised", "vulnerab", "exposed", "affected"):
        assert word not in shown, word

