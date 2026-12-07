"""Kill test for the Relate Cargo example: walks web/data/examples/relate-cargo/ as the profile says, no network.

Built by tools/examples/software/build_relate_cargo.py. Cargo builds a crate's dev-dependencies only for that
crate's own tests, so they hang off a "<crate> tests" node nothing points to, and the walk stops there.
"""
import json
import tomllib
from pathlib import Path

B = Path(__file__).resolve().parents[2] / "web/data/examples/relate-cargo"
load = lambda n: json.loads((B / f"{n}.json").read_text())
graph, profile, about, snaps, recorded = (load(n) for n in ("graph", "profile", "about", "snapshots", "recorded"))
START = profile["start"]["default"]

TESTS_ONLY = ["relate", "relate-executor", "relate-ffi", "relate-formatter", "relate-front", "relate-fs-to-graph",
              "relate-git-to-graph", "relate-http", "relate-mcp", "relate-parser", "relate-serve", "relate-storage"]
# Reached only by walking through another crate's dev-dependencies, which Cargo never builds for them.
NOT_REACHED = ["relate-auth", "relate-eggs", "relate-engine-api", "relate-error", "relate-ir", "relate-ontology",
               "relate-planner", "relate-python", "relate-wasm", "relate-write-local"]


def edges(carry):
    """(a, b) rows of a carry, in graph direction, from the rel group whose type and labels match."""
    for g, (f, t) in graph["schema"]["rels"].items():
        if g.split(">")[0] == carry["type"] and (f, t) == (carry["from"], carry["to"]):
            yield from ((r["a"], r["b"]) for r in graph["rels"][g])


def walk():
    """Each node reached from the start along the profile's carries, with the hop that reached it (shallowest first)."""
    into = {}
    for c in profile["carries"]:
        assert c["along"] == "in"
        for a, b in edges(c):
            into.setdefault(b, []).append((c["type"], a, b))
    via, front = {START: None}, [START]
    while front:
        nxt = []
        for x in front:
            for hop in sorted(into.get(x, [])):
                if hop[1] not in via:
                    via[hop[1]] = hop
                    nxt.append(hop[1])
        front = nxt
    return via


VIA = walk()
CRATES = {n["id"]: n for n in graph["nodes"]["Crate"]}
ROWS = [k for k in VIA if k in CRATES]
BUILT = sorted(k for k in ROWS if not CRATES[k]["tests"])
TESTS = sorted(CRATES[k]["crate"] for k in ROWS if CRATES[k]["tests"] and CRATES[k]["crate"] not in BUILT)


def test_kill_numbers_at_cfb62150():
    assert about["graph"]["commit"].startswith("cfb62150")
    assert sum(not n["tests"] for n in CRATES.values()) == 43
    declares = sorted(k for k in BUILT if VIA[k][2] == START)
    assert declares == ["relate-bolt"]
    assert len(BUILT) - 1 == 9
    assert TESTS == TESTS_ONLY
    assert len(set(BUILT) | set(TESTS)) == 22


def same(props, want):
    """where/only as the page reads them: equal value and equal JSON type (true is not 1)."""
    return all(k in props and props[k] == v and type(props[k]) is type(v) for k, v in want.items())


def count(spec, rows, graph):
    """One about.json "counts" entry. rows: [{key, node, hops}], hops = length of the path from the start (via.length)."""
    if "count" in spec:
        return sum(same(n, spec.get("where", {})) for n in graph["nodes"][spec["count"]])
    pick = [r for r in rows if same(r["node"], spec.get("where", {}))
            and r["hops"] == spec.get("hops", r["hops"]) and r["hops"] >= spec.get("minHops", 0)]
    if "distinct" not in spec:
        return len(pick)
    groups = {}
    for r in pick:
        groups.setdefault(r["node"].get(spec["distinct"], r["key"]), []).append(r)
    if "only" in spec:
        return sum(all(same(r["node"], spec["only"]) for r in g) for g in groups.values())
    return len(groups)


def rows_of(parent, nodes):
    """Rows of a walk: parent maps each reached node to the node it was reached from (the start to None)."""
    hops = lambda k: 0 if parent[k] is None else 1 + hops(parent[k])
    return [{"key": k, "node": nodes[k], "hops": hops(k)} for k in parent if k in nodes]


def test_headline_counts():
    rows = rows_of({k: h and h[2] for k, h in VIA.items()}, CRATES)
    got = {name: count(spec, rows, graph) for name, spec in about["counts"].items()}
    assert got == {"members": 43, "declares": 1, "deps": 9, "testsOnly": 12, "crates": 22}
    assert all("{" + v["v"] + "}" in about["headline"] for v in about["figures"])


def test_relate_wasm_is_not_reached():
    # relate-wasm depends on relate, and relate's dev-dependencies reach rustls. Cargo never builds those for relate-wasm.
    assert ("DEPENDS_ON", "relate-wasm", "relate") in {("DEPENDS_ON", r["a"], r["b"]) for r in graph["rels"]["DEPENDS_ON"]}
    assert "relate" in TESTS
    rows = {CRATES[k]["crate"] for k in ROWS}
    assert "relate-wasm" not in rows
    assert not set(NOT_REACHED) & rows


def test_five_hops_go_through_ureq():
    # A path in the resolved lockfile through a crates.io package: ureq requires rustls.
    assert VIA["ureq@3.4.2"] == ("REQUIRES", "ureq@3.4.2", START)
    assert sorted(r["a"] for r in graph["rels"]["DEPENDS_ON>Package"] if r["b"] == "ureq@3.4.2") == [
        "relate-cli", "relate-feedback", "relate-graph-examples", "relate-load", "relate-test-support"]


def test_every_hop_holds_in_the_recorded_authority():
    """The source check, offline: every edge between reached nodes (any of them can be a hop) is in its authority's record."""
    nodes = {n["id"]: n for l in ("Crate", "Package") for n in graph["nodes"][l]}
    checks = {s["carry"]: s for s in profile["sourceCheck"]}
    fill = lambda s, a, b: s.replace("{a.crate}", a["crate"]).replace("{b.crate}", b["crate"]).replace(
        "{b.path}", b.get("path", "")).replace("{b.version}", b.get("version", ""))
    n = 0
    hops = [(c["type"], a, b) for c in profile["carries"] for a, b in edges(c) if a in VIA and b in VIA]
    for hop in hops:
        t, dependent, dependency = hop
        s = checks[t]
        a, b = nodes[dependency], nodes[dependent]  # walk order: a is nearer the start
        body = recorded["responses"][fill(s["url"], a, b)]
        if s.get("format") == "toml":
            t = tomllib.loads(body)
            keys = set()
            for path in s["rows"]:
                tabs = [t] if not path.startswith("target.*.") else list((t.get("target") or {}).values())
                for tab in tabs:
                    keys |= set(tab.get(path.split(".")[-1]) or {})
            assert a["crate"] in keys, hop
        else:
            want = {k: fill(v, a, b) for k, v in s["match"].items()}
            assert any(all(r.get(k) == v for k, v in want.items()) for r in body[s["rows"]]), hop
        n += 1
    assert n == len(hops) == 38 and len(VIA) - 1 == 27


def test_snapshots_turn_over_at_the_fix():
    dates, commits = snaps["dates"], snaps["commits"]
    assert len(dates) == len(commits) == 58 and dates == sorted(dates)
    g = commits.index(about["graph"]["commit"])
    fix = commits.index(about["fix"]["commit"])
    assert fix == g + 1 and about["fix"]["date"].startswith("2026-11-16")
    assert snaps["nodes"][START][-1] == g
    for k, held in {**snaps["nodes"], **snaps["rels"]}.items():
        assert g in held, k
    assert len(snaps["rels"]) == sum(len(v) for k, v in graph["rels"].items() if k != "NAMED")


def test_only_the_five_fixed_advisories():
    ids = {i for n in graph["nodes"]["Advisory"] for i in n["ids"].split()}
    assert ids == {"RUSTSEC-2026-0346", "RUSTSEC-2026-0347", "RUSTSEC-2026-0348", "RUSTSEC-2026-0349",
                   "RUSTSEC-2026-0382", "RUSTSEC-2026-0435", "RUSTSEC-2026-0442", "RUSTSEC-2025-0020", "RUSTSEC-2026-0177"}
    osv = {u.rsplit("/", 1)[1] for u in recorded["responses"] if "api.osv.dev" in u}
    assert osv == ids
    assert len(graph["nodes"]["Advisory"]) == 5


def test_bundle_shape_and_words():
    assert sum(f.stat().st_size for f in B.iterdir()) < 1_000_000
    assert about["caveat"] == "A path in the resolved lockfile, not a finding that the code is compiled in or called."
    assert about["notice"]["named"] == 1 and about["frozen"] == "2026-12-02"
    labels = graph["schema"]["nodes"]
    assert profile["profile"] == 1 and profile["target"] in labels and profile["start"]["label"] in labels
    assert set(profile["nodes"]) <= set(labels)
    assert START in {n["id"] for n in graph["nodes"][profile["start"]["label"]]}
    for c in profile["carries"]:
        assert c["along"] in ("in", "out") and list(edges(c)), c
    shown = json.dumps([profile, about, graph["nodes"]]).lower()
    for word in ("vulnerab", "exposed", "affected", "infected", "compromised"):
        assert word not in shown, word
