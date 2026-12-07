"""Build web/data/examples/relate-cargo/ from Relate's own git history.

The graph is Relate's Cargo workspace at commit cfb62150 (2026-11-16, the last lockfile commit
before rustls moved to 0.23.46), as Cargo resolves it:

  Crate    a workspace member (key: its name), or the test build of one (key: "<name> tests")
  Package  a crate from crates.io as Cargo.lock resolved it (key: "<name>@<version>")
  Advisory one of the five fixed RustSec advisories this example covers (key: its first id)

  DEPENDS_ON  member -> member or package: [dependencies] and [build-dependencies] in its Cargo.toml
  TESTS_WITH  "<name> tests" -> member or package: [dev-dependencies]. A test build has no incoming
              edges, so a walk stops there, the way Cargo never builds another crate's dev-dependencies.
  REQUIRES    package -> package: the dependencies Cargo.lock lists for a crates.io package
  NAMED       advisory -> each package version in the lockfile its ranges cover

Packages are kept only when they are on a lockfile path to one of the five advisory crates.
snapshots.json says which lockfile commits (up to FREEZE) each node and relationship holds in.

Run:  .venv/bin/python tools/examples/software/build_relate_cargo.py [--fetch]
It reads a clone of github.com/relatedb/relate in RAW/relate (cloned if missing) and caches every
authority response in RAW/cache. --fetch allows network for responses not yet cached (one at a time).
"""
import fnmatch
import json
import subprocess
import sys
import time
import tomllib
import urllib.request
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "web/data/examples/relate-cargo"
RAW = Path.home() / "Desktop/Projects/relate-hackathon/moonshot-2026-12-03/d1-raw"
REPO = RAW / "relate"
CACHE = RAW / "cache"
REPO_URL = "https://github.com/relatedb/relate"
FREEZE = "2026-12-02"  # lockfile commits up to the end of this day (UTC)
GRAPH_SHA = "cfb62150db4147853587f53af1f978ab223f9198"
FIX_SHA = "d19eee83"
START = "rustls@0.23.45"
CAVEAT = "A path in the resolved lockfile, not a finding that the code is compiled in or called."
# The five fixed advisories: one node per crate, every RustSec id for that crate.
ADVISORIES = {
    "rustls": ["RUSTSEC-2026-0346", "RUSTSEC-2026-0347", "RUSTSEC-2026-0348", "RUSTSEC-2026-0349"],
    "rustls-webpki": ["RUSTSEC-2026-0382"],
    "thrift": ["RUSTSEC-2026-0435"],
    "arrow-data": ["RUSTSEC-2026-0442"],
    "pyo3": ["RUSTSEC-2025-0020", "RUSTSEC-2026-0177"],
}
OSV = "https://api.osv.dev/v1/vulns/{}"
RAW_TOML = "https://raw.githubusercontent.com/relatedb/relate/{sha}/{path}/Cargo.toml"
CRATES_IO = "https://crates.io/api/v1/crates/{crate}/{version}/dependencies"
FETCH = "--fetch" in sys.argv
NORMAL = ("dependencies", "build-dependencies")


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, check=True).stdout


def get(url):
    """An authority response, from the cache or (with --fetch) the network. JSON bodies parsed, text kept."""
    f = CACHE / url.split("://", 1)[1].replace("/", "_")
    if not f.exists():
        if not FETCH:
            sys.exit(f"not cached: {url} (rerun with --fetch)")
        req = urllib.request.Request(url, headers={"User-Agent": "first-call-example-build"})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode()
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_text(body)
        time.sleep(1)  # one request at a time, one a second
    body = f.read_text()
    return json.loads(body) if url.endswith(("dependencies", ".json")) or "api.osv.dev" in url else body


def vkey(v):
    """Semver order for the versions these advisories use: numeric parts, a pre-release sorts first."""
    main, _, pre = v.partition("-")
    return tuple(int(x) for x in main.split(".")), (0, pre) if pre else (1, "")


def covered(version, osv):
    """True when an OSV record's ranges for its crate cover this version."""
    for aff in osv["affected"]:
        for rng in aff["ranges"]:
            inside = False
            for ev in rng["events"]:
                if "introduced" in ev and vkey(version) >= vkey(ev["introduced"]):
                    inside = True
                if "fixed" in ev and vkey(version) >= vkey(ev["fixed"]):
                    inside = False
            if inside:
                return True
    return False


def snapshot(sha):
    """One commit's workspace: members {name: path}, package versions {key: (crate, version)}, edges {(type, a, b)}."""
    files = git("ls-tree", "-r", "--name-only", sha).split()
    show = lambda p: git("show", f"{sha}:{p}")
    ws = tomllib.loads(show("Cargo.toml"))["workspace"]
    renames = {k: v["package"] for k, v in ws.get("dependencies", {}).items() if isinstance(v, dict) and "package" in v}
    dirs = [f[: -len("/Cargo.toml")] for f in files if f.endswith("/Cargo.toml")]
    paths = [d for d in dirs if d not in ws.get("exclude", [])
             and any(fnmatch.fnmatch(d, m) and d.count("/") == m.count("/") for m in ws["members"])]
    members, kinds = {}, {}
    for path in paths:
        t = tomllib.loads(show(path + "/Cargo.toml"))
        name = t["package"]["name"]
        members[name] = path
        k = kinds[name] = {}
        tables = [t, *(t.get("target") or {}).values()]
        for tab in tables:
            for sect in (*NORMAL, "dev-dependencies"):
                for dep, spec in (tab.get(sect) or {}).items():
                    pkg = spec.get("package") if isinstance(spec, dict) else None
                    if isinstance(spec, dict) and spec.get("workspace"):
                        pkg = renames.get(dep, pkg)
                    k.setdefault(pkg or dep, set()).add("dev" if sect == "dev-dependencies" else "normal")
    lock = tomllib.loads(show("Cargo.lock"))["package"]
    by_name = {}
    for p in lock:
        by_name.setdefault(p["name"], []).append(p["version"])
    key = lambda p: p["name"] if "source" not in p and p["name"] in members else f'{p["name"]}@{p["version"]}'
    pkgs = {key(p): (p["name"], p["version"]) for p in lock if key(p) not in members}

    def resolve(dep):
        name, *rest = dep.split()
        if name in members:
            return name, name
        assert rest or len(by_name[name]) == 1, dep
        return f"{name}@{rest[0] if rest else by_name[name][0]}", name

    edges = set()
    for p in lock:
        a = key(p)
        for dep in p.get("dependencies", []):
            b, name = resolve(dep)
            if a in pkgs:
                edges.add(("REQUIRES", a, b))
                continue
            got = kinds[a].get(name)
            assert got, f"{sha[:8]}: {a} lists {dep} in Cargo.lock but its Cargo.toml does not"
            # ponytail: a dependency declared as normal and dev is only a DEPENDS_ON; the test build has it through the crate
            edges.add(("DEPENDS_ON", a, b) if "normal" in got else ("TESTS_WITH", f"{a} tests", b))
    return members, pkgs, edges


def reach(edges, start, members):
    """Every node with a path to start (edges walked backwards), and the hops used, shallowest first."""
    into = {}
    for t, a, b in edges:
        into.setdefault(b, []).append((t, a, b))
    via, q = {start: None}, deque([start])
    while q:
        x = q.popleft()
        for e in sorted(into.get(x, [])):
            if e[1] not in via:
                via[e[1]] = e
                q.append(e[1])
    return via


def main():
    if not REPO.exists():
        subprocess.run(["git", "clone", "-q", REPO_URL + ".git", str(REPO)], check=True)
    commits = git("log", "--reverse", "--format=%H %cI", f"--until={FREEZE}T23:59:59Z", "--", "Cargo.lock").split("\n")
    commits = [c.split() for c in commits if c]
    shas = [c[0] for c in commits]
    assert GRAPH_SHA in shas and any(s.startswith(FIX_SHA) for s in shas)
    utc = lambda iso: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_epoch(iso)))
    dates = [utc(d) for _, d in commits]

    members, pkgs, edges = snapshot(GRAPH_SHA)
    osv = {i: get(OSV.format(i)) for ids in ADVISORIES.values() for i in ids}
    # Keep packages on a lockfile path to an advisory crate (any version), and every workspace member.
    seeds = [k for k, (n, _) in pkgs.items() if n in ADVISORIES]
    keep = set()
    for s in seeds:
        keep |= {k for k in reach({e for e in edges if e[0] == "REQUIRES"}, s, members) if k in pkgs}
    edges = {e for e in edges if (e[0] == "REQUIRES" and e[1] in keep and e[2] in keep)
             or (e[0] != "REQUIRES" and (e[2] in keep or e[2] in members))}
    tests = sorted({a for t, a, _ in edges if t == "TESTS_WITH"})

    named = []
    for crate, ids in ADVISORIES.items():
        bad = sorted(k for k, (n, v) in pkgs.items() if n == crate and any(covered(v, osv[i]) for i in ids))
        assert bad, f"no {crate} version in the lockfile at {GRAPH_SHA[:8]} is covered by {ids}"
        named += [{"a": ids[0], "b": k} for k in bad]

    nodes = {
        "Crate": [{"id": n, "name": n, "crate": n, "path": members[n], "tests": False} for n in sorted(members)]
        + [{"id": t, "name": f"{t[:-6]} (tests)", "crate": t[:-6], "path": members[t[:-6]], "tests": True} for t in tests],
        "Package": [{"id": k, "name": f"{n} {v}", "crate": n, "version": v} for k, (n, v) in sorted(pkgs.items()) if k in keep],
        "Advisory": [{"id": ids[0], "name": f"{ids[0]}" + (f" to {ids[-1][-4:]}" if len(ids) > 1 and ids[-1][:-4] == ids[0][:-4]
                      else "".join(f", {i}" for i in ids[1:])) + f" ({c})", "crate": c, "ids": " ".join(ids),
                      "published": min(osv[i]["published"][:10] for i in ids)} for c, ids in ADVISORIES.items()],
    }
    label = lambda k: "Package" if "@" in k else "Crate"
    groups = {}
    for t, a, b in sorted(edges):
        groups.setdefault(t if t == "REQUIRES" or label(b) == "Crate" else f"{t}>Package", []).append({"a": a, "b": b})
    groups["NAMED"] = named
    pairs = {"DEPENDS_ON": ["Crate", "Crate"], "DEPENDS_ON>Package": ["Crate", "Package"], "TESTS_WITH": ["Crate", "Crate"],
             "TESTS_WITH>Package": ["Crate", "Package"], "REQUIRES": ["Package", "Package"], "NAMED": ["Advisory", "Package"]}
    rel_stmt = lambda g, f, t: (f"UNWIND $rows AS r MATCH (a:{f} {{id: r.a}}) MATCH (b:{t} {{id: r.b}}) "
                                f"CREATE (a)-[x:{g.split('>')[0]}]->(b)")
    graph = {
        "version": 1,
        "schema": {"nodes": {l: "id" for l in nodes}, "rels": {g: pairs[g] for g in groups}},
        "counts": {"nodes": sum(map(len, nodes.values())), "relationships": sum(map(len, groups.values()))},
        "load": {
            "indexes": [f"CREATE INDEX {l.lower()}_id IF NOT EXISTS FOR (n:{l}) ON (n.id)" for l in nodes],
            "nodes": {l: f"UNWIND $rows AS r CREATE (n:{l}) SET n = r" for l in nodes},
            "rels": {g: rel_stmt(g, *pairs[g]) for g in groups},
        },
        "nodes": nodes,
        "rels": groups,
    }

    # Snapshots: which lockfile commits each node and relationship of this graph holds in.
    node_in = {n["id"]: [] for l in ("Crate", "Package") for n in nodes[l]}
    rel_in = {f"{t}:{a}>{b}": [] for t, a, b in sorted(edges)}
    for i, sha in enumerate(shas):
        m, p, e = snapshot(sha)
        here = set(m) | {f"{n} tests" for n in m} | set(p)
        for k in node_in:
            if k in here:
                node_in[k].append(i)
        for t, a, b in e:
            if f"{t}:{a}>{b}" in rel_in:
                rel_in[f"{t}:{a}>{b}"].append(i)
    snaps = {"dates": dates, "commits": shas, "note": f"Lockfile commits of {REPO_URL} up to {FREEZE}, and which of the "
             f"{GRAPH_SHA[:8]} graph's crates, packages and edges each one holds.", "nodes": node_in, "rels": rel_in}

    # The headline, from a walk of this graph (tests/examples/test_software_relate.py walks it again).
    via = reach(edges, START, members)
    rows = [k for k in via if label(k) == "Crate"]
    declares = sorted(r for r in rows if not r.endswith(" tests") and via[r][2] == START)
    built = sorted(r for r in rows if not r.endswith(" tests"))
    tests_only = sorted(r[:-6] for r in rows if r.endswith(" tests") and r[:-6] not in built)
    fix_i = next(i for i, s in enumerate(shas) if s.startswith(FIX_SHA))

    # Recorded responses: every authority record behind the hops into the reached crates.
    urls = {OSV.format(i) for ids in ADVISORIES.values() for i in ids}
    for k, e in via.items():
        if e is None:
            continue
        t, a, b = e
        if t == "REQUIRES":
            n, v = pkgs[a]
            urls.add(CRATES_IO.format(crate=n, version=v))
        else:
            urls.add(RAW_TOML.format(sha=GRAPH_SHA, path=members[a.removesuffix(" tests")]))
    recorded = {"recorded": time.strftime("%Y-%m-%d"), "note": "OSV advisories, crates.io dependency lists and Relate's "
                f"Cargo.toml files at {GRAPH_SHA[:8]}, for the source check offline.",
                "responses": {u: get(u) for u in sorted(urls)}}

    profile = {
        "profile": 1,
        "title": "Relate's Cargo workspace: who reaches rustls 0.23.45",
        "nodes": {"Crate": {"key": "id", "name": "name"}, "Package": {"key": "id", "name": "name"},
                  "Advisory": {"key": "id", "name": "name"}},
        "start": {"label": "Package", "default": START},
        "target": "Crate",
        "carries": [
            {"type": "REQUIRES", "from": "Package", "to": "Package", "along": "in", "max": 50, "removable": True,
             "words": {"one": "lockfile entry", "many": "lockfile entries", "hop": "{b} requires {a} in Cargo.lock"}},
            {"type": "DEPENDS_ON", "from": "Crate", "to": "Package", "along": "in", "removable": True,
             "words": {"one": "dependency", "many": "dependencies", "hop": "{b} depends on {a}"}},
            {"type": "TESTS_WITH", "from": "Crate", "to": "Package", "along": "in", "removable": True,
             "words": {"one": "test dependency", "many": "test dependencies", "hop": "{b} uses {a}"}},
            {"type": "DEPENDS_ON", "from": "Crate", "to": "Crate", "along": "in", "max": 50, "removable": True,
             "words": {"one": "dependency", "many": "dependencies", "hop": "{b} depends on {a}"}},
            {"type": "TESTS_WITH", "from": "Crate", "to": "Crate", "along": "in", "max": 1, "removable": True,
             "words": {"one": "test dependency", "many": "test dependencies", "hop": "{b} uses {a}"}},
        ],
        "notice": {"label": "Advisory", "about": "NAMED", "named": "NAMED"},
        "sourceCheck": [
            {"carry": "REQUIRES", "authority": "crates.io",
             "url": "https://crates.io/api/v1/crates/{b.crate}/{b.version}/dependencies",
             "rows": "dependencies", "match": {"crate_id": "{a.crate}", "kind": "normal"}},
            {"carry": "DEPENDS_ON", "authority": f"Relate's Cargo.toml at {GRAPH_SHA[:8]}",
             "url": RAW_TOML.format(sha=GRAPH_SHA, path="{b.path}"), "format": "toml",
             "rows": ["dependencies", "build-dependencies", "target.*.dependencies", "target.*.build-dependencies"],
             "match": {"key": "{a.crate}"}},
            {"carry": "TESTS_WITH", "authority": f"Relate's Cargo.toml at {GRAPH_SHA[:8]}",
             "url": RAW_TOML.format(sha=GRAPH_SHA, path="{b.path}"), "format": "toml",
             "rows": ["dev-dependencies", "target.*.dev-dependencies"], "match": {"key": "{a.crate}"}},
        ],
        "snapshots": "snapshots.json",
        "extras": [],
    }
    about = {
        "title": "Relate's Cargo workspace and the rustls advisories of Oct 14, 2026",
        "notice": {"named": 1, "source": OSV.format(ADVISORIES["rustls"][0]), "date": nodes["Advisory"][0]["published"]},
        "frozen": FREEZE,
        "caveat": CAVEAT,
        "graph": {"commit": GRAPH_SHA, "date": dates[shas.index(GRAPH_SHA)], "url": f"{REPO_URL}/tree/{GRAPH_SHA}"},
        "fix": {"commit": shas[fix_i], "date": dates[fix_i], "url": f"{REPO_URL}/commit/{shas[fix_i]}",
                "text": "Fixed in 0.23.46 on Nov 16, with a weekly scan added."},
        # B's page computes these from the reach rows (via = path from the start) and the graph; the test pins them.
        "counts": {"members": {"count": "Crate", "where": {"tests": False}},
                   "declares": {"where": {"tests": False}, "hops": 1, "distinct": "crate"},
                   "deps": {"where": {"tests": False}, "minHops": 2, "distinct": "crate"},
                   "testsOnly": {"distinct": "crate", "only": {"tests": True}},
                   "crates": {"distinct": "crate"}},
        "headline": "RustSec advisories name rustls 0.23.45. {declares} of Relate's {members} crates declares it, "
                    "{deps} more reach it through their dependencies, and {testsOnly} more only through their own tests.",
        "figures": [{"v": "members", "unit": "crates in the workspace"}, {"v": "declares", "unit": "declares rustls"},
                    {"v": "deps", "unit": "more through dependencies"}, {"v": "testsOnly", "unit": "more only through tests"}],
        "scope": "Workspace members and their test builds, and the crates.io packages on a lockfile path to rustls, "
                 "rustls-webpki, thrift, arrow-data or pyo3. Five fixed advisories only, frozen on " + FREEZE + ".",
        "credits": [f"Relate source and Cargo.lock history, {REPO_URL}", "RustSec advisories through OSV, https://osv.dev",
                    "Published crate dependencies, https://crates.io"],
    }

    OUT.mkdir(parents=True, exist_ok=True)
    for name, obj in [("graph", graph), ("profile", profile), ("recorded", recorded), ("snapshots", snaps), ("about", about)]:
        (OUT / f"{name}.json").write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    size = sum(f.stat().st_size for f in OUT.iterdir())
    print(f"{len(shas)} lockfile commits; graph {graph['counts']}; bundle {size} bytes")
    print(f"members {len(members)}; declares {declares}; through dependencies {len(built) - len(declares)}; "
          f"only through tests {len(tests_only)}; total {len(built) + len(tests_only)}")
    print(f"recorded {len(urls)} responses")


def _epoch(iso):
    from datetime import datetime
    return datetime.fromisoformat(iso).timestamp()


if __name__ == "__main__":
    main()
