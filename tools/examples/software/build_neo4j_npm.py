"""Build web/data/examples/neo4j-npm/: Neo4j's npm packages as of the Sep 8, 2025 npm compromise.

The rule for Neo4j's packages (ROOTS_RULE below): every package the npm registry lists for the npm organizations
neo4j, neo4j-cypher, neo4j-devtools, neo4j-labs, neo4j-ndl and neo4j-nvl, plus the four packages published from
github.com/neo4j/neo4j-javascript-driver; each at its highest release published before the first bad release (AS_OF).

  Package  a Neo4j package at that version (key "<name>@<version>")
  Release  any other package version on a path (key "<name>@<version>")
  Advisory the 18 OSV records MAL-2025-46966 to 46983, as one node

  DEPENDS_ON  version -> version: a "dependencies" or "optionalDependencies" range, resolved to its highest
              version published before AS_OF; to the bad release itself when the range admitted it (p.range)
  NAMED       advisory -> each of the 18 bad releases

Kept: every Neo4j package, and the releases on a path to a bad release.

Run:  .venv/bin/python tools/examples/software/build_neo4j_npm.py [--fetch]
Registry and OSV responses are cached in RAW (trimmed packuments); --fetch allows network, 4 requests at a time.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "web/data/examples/neo4j-npm"
RAW = Path.home() / "Desktop/Projects/relate-hackathon/moonshot-2026-12-03/d1-raw/npm"
FETCH = "--fetch" in sys.argv
REGISTRY = "https://registry.npmjs.org"
ORGS = ["neo4j", "neo4j-cypher", "neo4j-devtools", "neo4j-labs", "neo4j-ndl", "neo4j-nvl"]
DRIVERS = ["neo4j-driver", "neo4j-driver-core", "neo4j-driver-bolt-connection", "neo4j-driver-lite"]
DRIVER_REPO = "neo4j/neo4j-javascript-driver"
MAL = [f"MAL-2025-{n}" for n in range(46966, 46984)]
OSV = "https://api.osv.dev/v1/vulns/{}"
READ_ON = "2026-12-03"
MANIFEST = ("name", "version", "dependencies", "optionalDependencies")
ROOTS_RULE = (f"Every package the npm registry lists for the npm organizations {', '.join(ORGS)} "
              f"({REGISTRY}/-/org/<org>/package, read on {READ_ON}), plus the four packages published from "
              f"github.com/{DRIVER_REPO}; each at its highest release published before the first bad release.")
CAVEAT = "A version range that admitted a compromised release, not a finding that a bad version was installed."


# --- semver: the npm range syntax, as node-semver reads it (tests/examples/test_software_npm.py checks it against npm's own) ---

def version(s):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?", s.strip())
    if not m:
        return None
    return (int(m[1]), int(m[2]), int(m[3])), tuple(int(x) if x.isdigit() else x for x in m[4].split(".")) if m[4] else ()


def cmp(a, b):
    if a[0] != b[0]:
        return -1 if a[0] < b[0] else 1
    pa, pb = a[1], b[1]
    if pa == pb:
        return 0
    if not pa or not pb:
        return -1 if pa else 1  # a pre-release sorts before its release
    for x, y in zip(pa, pb):
        if x == y:
            continue
        if type(x) is not type(y):
            return -1 if isinstance(x, int) else 1  # numeric identifiers sort first
        return -1 if x < y else 1
    return -1 if len(pa) < len(pb) else 1


def _partial(s):
    m = re.fullmatch(r"v?=?\s*(\d+|[xX*])?(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?", s)
    if not m:
        raise ValueError(f"not a version: {s!r}")
    parts = [None if p is None or p in "xX*" else int(p) for p in m.groups()[:3]]
    pre = tuple(int(x) if x.isdigit() else x for x in m[4].split(".")) if m[4] else ()
    for i in range(1, 3):  # 1.x.3 reads as 1.x
        if parts[i - 1] is None:
            parts[i] = None
    return parts, pre


def _comparators(tok):
    """One range token as (op, version) pairs. An upper bound is "<X.Y.Z-0", so pre-releases of X.Y.Z stay out."""
    op, rest = re.fullmatch(r"(<=|>=|<|>|=|~>|~|\^)?(.*)", tok).groups()
    (M, m, p), pre = _partial(rest)
    lo = lambda a, b, c, pr=(): (">=", ((a, b, c), pr))
    below = lambda a, b, c: ("<", ((a, b, c), (0,)))
    if op in (None, "=") and M is not None and m is not None and p is not None:
        return [("=", ((M, m, p), pre))]
    if op in (None, "="):
        op = "~" if M is not None else None
        if op is None:
            return []
        pre = ()
    if M is None:
        return [] if op in (">=", "<=", "~", "~>", "^") else [("<", ((0, 0, 0), (0,)))]
    if op in ("~", "~>"):
        return [lo(M, m or 0, p or 0, pre), below(M + 1, 0, 0) if m is None else below(M, m + 1, 0)]
    if op == "^":
        if M > 0 or m is None:
            up = below(M + 1, 0, 0)
        elif m > 0 or p is None:
            up = below(0, m + 1, 0)
        else:
            up = below(0, 0, p + 1)
        return [lo(M, m or 0, p or 0, pre), up]
    if op == ">":
        return [lo(M + 1, 0, 0)] if m is None else [lo(M, m + 1, 0)] if p is None else [(">", ((M, m, p), pre))]
    if op == ">=":
        return [lo(M, m or 0, p or 0, pre)]
    if op == "<":
        return [below(M, 0, 0)] if m is None else [below(M, m, 0)] if p is None else [("<", ((M, m, p), pre))]
    # "<="
    return [below(M + 1, 0, 0)] if m is None else [below(M, m + 1, 0)] if p is None else [("<=", ((M, m, p), pre))]


def satisfies(v, rng):
    """node-semver's satisfies(v, rng) without options. Raises ValueError on syntax it does not know (dist-tags, URLs)."""
    v = version(v) if isinstance(v, str) else v
    for part in rng.split("||"):
        part = re.sub(r"(<=|>=|<|>|=|~>|~|\^)\s+", r"\1", part.strip())
        if re.search(r"\s-\s", part):
            a, b = re.split(r"\s+-\s+", part)
            (bM, bm, bp), bpre = _partial(b)
            comps = _comparators(">=" + a) + ([("<=", ((bM, bm, bp), bpre))] if bp is not None else _comparators("<=" + b))
        else:
            comps = [c for tok in part.split() for c in _comparators(tok)]
        ok = all({"=": lambda c: c == 0, ">": lambda c: c > 0, ">=": lambda c: c >= 0, "<": lambda c: c < 0,
                  "<=": lambda c: c <= 0}[op](cmp(v, w)) for op, w in comps)
        if ok and v[1] and not any(w[1] and w[0] == v[0] for _, w in comps):
            ok = False  # a pre-release matches only a comparator that names a pre-release of the same version
        if ok:
            return True
    return False


# --- registry ---

def _cache(url):
    return RAW / "cache" / urllib.parse.quote(url.split("://", 1)[1], safe="")


def get(url, trim=None):
    f = _cache(url)
    if not f.exists():
        if not FETCH:
            sys.exit(f"not cached: {url} (rerun with --fetch)")
        req = urllib.request.Request(url, headers={"User-Agent": "first-call-example-build"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            body = {}  # an alias or a name the registry does not have: no versions
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(trim(body) if trim else body))
    return json.loads(f.read_text())


def packument(name):
    def trim(d):
        keep = ("dependencies", "optionalDependencies", "peerDependencies", "devDependencies")
        return {"name": d.get("name", name), "time": d.get("time", {}),
                "versions": {v: {k: m[k] for k in keep if m.get(k)} for v, m in d.get("versions", {}).items()}}
    return get(f"{REGISTRY}/{name.replace('/', '%2f')}", trim)


def manifest_url(name, v):
    return f"{REGISTRY}/{name}/{v}"


def main():
    pool = ThreadPoolExecutor(4)  # at most 4 requests in flight to one host
    osv = {i: get(OSV.format(i)) for i in MAL}
    bad = {}
    for i, d in osv.items():
        (a,) = d["affected"]
        assert a["package"]["ecosystem"] == "npm" and len(a["versions"]) == 1, i
        bad[a["package"]["name"]] = (a["versions"][0], i)
    assert len(bad) == 18
    packs = dict(zip(bad, pool.map(packument, bad)))
    as_of = min(packs[n]["time"][v] for n, (v, _) in bad.items())  # the first bad release

    def pick(name, rng):
        pk = packument(name)
        vs = [v for v in pk["versions"] if pk["time"].get(v, "9") < as_of and version(v) and satisfies(v, rng)]
        best = None
        for v in vs:
            if best is None or cmp(version(v), version(best)) > 0:
                best = v
        return best

    orgs = {o: get(f"{REGISTRY}/-/org/{o}/package") for o in ORGS}
    names = sorted({n for o in orgs.values() for n in o} | set(DRIVERS))
    list(pool.map(packument, names))
    roots, late = {}, []
    for n in names:
        v = pick(n, "*")
        if v is None:
            late.append(n)
            continue
        if n in DRIVERS:
            repo = json.dumps(get(manifest_url(n, v)).get("repository", ""))
            assert DRIVER_REPO in repo, (n, repo)
        roots[n] = v

    # Resolve every runtime range, breadth first. A range on a named package that admits its bad release points there.
    nodes, edges, skipped = {}, {}, []
    front = [(n, v) for n, v in roots.items()]
    while front:
        list(pool.map(lambda nv: packument(nv[0]), front))
        deps = []
        for n, v in front:
            if f"{n}@{v}" in nodes:
                continue
            nodes[f"{n}@{v}"] = (n, v)
            m = packument(n)["versions"][v]
            spec = {**m.get("optionalDependencies", {}), **m.get("dependencies", {})}
            deps += [(n, v, d, r) for d, r in sorted(spec.items())]
        list(pool.map(packument, sorted({d for *_, d, _ in deps})))
        front = []
        for n, v, d, r in deps:
            if bad.get(d) and _try(satisfies, bad[d][0], r):
                edges[(f"{n}@{v}", f"{d}@{bad[d][0]}")] = r
                continue
            try:
                dv = pick(d, r)
            except ValueError:
                skipped.append((f"{n}@{v}", d, r))  # npm: aliases, URLs, dist-tags
                continue
            if dv is None:
                skipped.append((f"{n}@{v}", d, r))
                continue
            edges[(f"{n}@{v}", f"{d}@{dv}")] = r
            front.append((d, dv))
    for n, (v, _) in bad.items():
        nodes[f"{n}@{v}"] = (n, v)

    # Keep Neo4j's packages and the releases on a path to a bad release.
    into = {}
    for a, b in edges:
        into.setdefault(b, []).append(a)
    keep, q = set(), [f"{n}@{v}" for n, (v, _) in bad.items()]
    keep.update(q)
    while q:
        x = q.pop()
        for a in into.get(x, []):
            if a not in keep:
                keep.add(a)
                q.append(a)
    rootkeys = {f"{n}@{v}" for n, v in roots.items()}
    keep |= rootkeys
    edges = {k: r for k, r in edges.items() if k[0] in keep and k[1] in keep}
    label = lambda k: "Package" if k in rootkeys else "Release"
    node = lambda k: {"id": k, "name": f"{nodes[k][0]} {nodes[k][1]}", "pkg": nodes[k][0], "version": nodes[k][1],
                      "published": packument(nodes[k][0])["time"][nodes[k][1]][:10]}
    adv_id = MAL[0]
    g_nodes = {
        "Package": [node(k) for k in sorted(rootkeys)],
        "Release": [node(k) for k in sorted(keep - rootkeys)],
        "Advisory": [{"id": adv_id, "name": f"{MAL[0]} to {MAL[-1][-5:]} (18 npm packages)", "ids": " ".join(MAL),
                      "published": min(d["published"] for d in osv.values())[:10]}],
    }
    for n in g_nodes["Release"]:
        if n["pkg"] in bad and n["version"] == bad[n["pkg"]][0]:
            n["osv"], n["named"] = bad[n["pkg"]][1], True
    groups = {}
    for (a, b), r in sorted(edges.items()):
        groups.setdefault(f"DEPENDS_ON:{label(a)}>{label(b)}", []).append({"a": a, "b": b, "p": {"range": r}})
    groups["NAMED"] = [{"a": adv_id, "b": f"{n}@{v}"} for n, (v, _) in sorted(bad.items())]
    pairs = {g: g.split(":")[1].split(">") for g in groups if g != "NAMED"} | {"NAMED": ["Advisory", "Release"]}
    stmt = lambda g, f, t: (f"UNWIND $rows AS r MATCH (a:{f} {{id: r.a}}) MATCH (b:{t} {{id: r.b}}) "
                            f"CREATE (a)-[x:{g.split(':')[0]}]->(b)" + (" SET x = r.p" if g != "NAMED" else ""))
    graph = {
        "version": 1,
        "schema": {"nodes": {l: "id" for l in g_nodes}, "rels": pairs},
        "counts": {"nodes": sum(map(len, g_nodes.values())), "relationships": sum(map(len, groups.values()))},
        "load": {"indexes": [f"CREATE INDEX {l.lower()}_id IF NOT EXISTS FOR (n:{l}) ON (n.id)" for l in g_nodes],
                 "nodes": {l: f"UNWIND $rows AS r CREATE (n:{l}) SET n = r" for l in g_nodes},
                 "rels": {g: stmt(g, *pairs[g]) for g in groups}},
        "nodes": g_nodes,
        "rels": groups,
    }

    # The headline, from a walk of this graph (the test walks it again).
    via, front = {}, [f"{n}@{v}" for n, (v, _) in bad.items()]
    for k in front:
        via[k] = None
    while front:
        nxt = []
        for x in front:
            for a in sorted(into.get(x, [])):
                if a in keep and a not in via:
                    via[a] = x
                    nxt.append(a)
        front = nxt
    reached = sorted(k for k in rootkeys if k in via)
    hops = lambda k: 0 if via[k] is None else 1 + hops(via[k])
    direct = [k for k in reached if hops(k) == 1]

    # Dev and peer ranges, for the report: Neo4j packages whose own dev or peer ranges admitted a bad release directly.
    side = {kind: sorted(n for n, v in roots.items() for d, r in packument(n)["versions"][v].get(kind, {}).items()
                         if d in bad and _try(satisfies, bad[d][0], r)) for kind in ("devDependencies", "peerDependencies")}

    urls = [OSV.format(i) for i in MAL] + [f"{REGISTRY}/-/org/{o}/package" for o in ORGS]
    hop_urls = sorted({manifest_url(*nodes[a]) for a, b in edges if a in via and b in via})
    # No person named: OSV records lose "credits", registry manifests keep only the fields a check reads.
    rec = {u: {k: v for k, v in get(u).items() if k != "credits"} if "osv" in u else get(u) for u in urls}
    rec |= {u: {k: m[k] for k in MANIFEST if k in m} for u, m in zip(hop_urls, pool.map(get, hop_urls))}
    recorded = {"recorded": READ_ON, "note": "OSV records of the 18 packages (without credits), the registry's organization "
                "lists, and the registry manifest (name, version, dependencies, optionalDependencies) of every package "
                "version that is a hop on a reached path.", "responses": rec}

    profile = {
        "profile": 1,
        "title": "Neo4j's npm packages and the npm releases of Sep 8, 2025",
        "nodes": {"Package": {"key": "id", "name": "name"}, "Release": {"key": "id", "name": "name"},
                  "Advisory": {"key": "id", "name": "name"}},
        "start": {"label": "Advisory", "default": adv_id},
        "target": "Package",
        "carries": [{"type": "NAMED", "from": "Advisory", "to": "Release", "along": "out"}]
        + [{"type": "DEPENDS_ON", "from": f, "to": t, "along": "in", "max": 50, "removable": True,
            "words": {"one": "version range", "many": "version ranges", "hop": "{b} depends on {a}"}}
           for f, t in (pairs[g] for g in groups if g != "NAMED")],
        "notice": {"label": "Advisory", "about": "NAMED", "named": "NAMED"},
        "sourceCheck": [{"carry": "DEPENDS_ON", "authority": "npm registry", "url": REGISTRY + "/{b.pkg}/{b.version}",
                         "rows": ["dependencies", "optionalDependencies"], "match": {"key": "{a.pkg}"}}],
        "extras": [],
    }
    about = {
        "title": "Neo4j's npm packages and the npm releases of Sep 8, 2025",
        "notice": {"named": len(bad), "source": OSV.format(MAL[0]), "date": "2025-09-08"},
        "frozen": as_of[:10],
        "asOf": as_of,
        "caveat": CAVEAT,
        "rule": ROOTS_RULE,
        "counts": {"named": {"count": "Release", "where": {"named": True}}, "packages": {"count": "Package"},
                   "reached": {}, "direct": {"hops": 2}},
        "headline": "OSV names {named} npm releases of Sep 8, 2025. {reached} of Neo4j's {packages} npm packages had "
                    "a version range that admitted one of them, {direct} directly.",
        "figures": [{"v": "named", "unit": "releases named"}, {"v": "packages", "unit": "Neo4j packages"},
                    {"v": "reached", "unit": "with a range that admitted one"}, {"v": "direct", "unit": "directly"}],
        "notCounted": {"publishedLater": late, "devRangesAdmitting": side["devDependencies"],
                       "peerRangesAdmitting": side["peerDependencies"], "rangesNotResolved": len(skipped)},
        "credits": [f"npm registry, {REGISTRY}", "OSV malicious package records MAL-2025-46966 to 46983, https://osv.dev"],
    }

    OUT.mkdir(parents=True, exist_ok=True)
    for name, obj in [("graph", graph), ("profile", profile), ("recorded", recorded), ("about", about)]:
        (OUT / f"{name}.json").write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")
    size = sum(f.stat().st_size for f in OUT.iterdir())
    print(f"as of {as_of}; {len(names)} names, {len(roots)} with a release before then, late {late}")
    print(f"graph {graph['counts']}; bundle {size} bytes; ranges skipped {len(skipped)}: {skipped[:8]}")
    print(f"reached {len(reached)} of {len(roots)}; direct {len(direct)}; hops {sorted((hops(k), k) for k in reached)}")
    print(f"dev ranges admitting: {side['devDependencies']}; peer: {side['peerDependencies']}")


def _try(f, *a):
    try:
        return f(*a)
    except ValueError:
        return False


if __name__ == "__main__":
    main()
