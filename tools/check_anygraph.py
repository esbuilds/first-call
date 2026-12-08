"""The any-graph page (web/anygraph.html): every number on it comes from a run, and its refusals hold.

    /usr/bin/python3 tools/check_anygraph.py [--port 9005]

Needs Playwright for Python and Chrome (channel="chrome"); serves web/ itself and stops that server by PID.
For each built-in example whose bundle is in web/data/examples/:
- every <span data-v> on the page (figures, headline, cards, the walk's column counts, the statement count)
  equals the same count from a Node run of web/engine.js on that bundle, recomputed here from the rows
  (the expected numbers come from that run at check time, never typed in);
- the list shows reach()'s rows in its order, with each row's depth;
- Remove one, on the relationship it offers first, gives removeOne()'s after and lost counts;
- the cards name the thing (never "Each relationship"), Supporting records gives the list's size in the example's
  words (about.listed, e.g. "22 crates on 26 rows") and says "from the whole graph", no "1 <plural>".
Then: ?graph=nope says so and shows NC; ?start=nope says so and keeps the default; with recorded.json blocked
Source check says no record answered, never "Asked live"; a 51 MB file is refused before reading; malformed JSON,
a graph.json of the wrong shape (one line naming the field), a carry with no relationships in the graph, and a
profile whose where has DETACH DELETE are refused and nothing runs; a toy graph from files opens, and so do the
two example files From files offers; From Neo4j loads neither remote.js nor the driver with the page, refuses a
Query API address, says "Couldn't reach that address" for a closed port, and from an https page refuses a plain
bolt:// to another host; offline after one visit (this server stopped, since the browser's offline mode doesn't
reach the service worker) NC opens again, FDA's Source check answers from recorded.json and Past records walks
every date, and an example never opened says it needs the network once; no sideways scroll at 360, 390, 1024 and
1440 px; index.html's strip counts the other graphs. Exits 1 on the first failure.

With FIRST_CALL_NEO4J_ENV set to an env file (NEO4J_BOLT_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE) for a
Neo4j that holds the NC store (local, or Aura), it also copies NC in through the form: 8,964 nodes and 9,935
relationships, 77 systems, Supporting records 143, the password in no console message, storage or the URL.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
# The page's fixed list (web/anygraph.js EXAMPLES). NC reuses the main page's graph.json.
EXAMPLES = {"nc-water": "data/graph.json", "relate-cargo": None, "neo4j-npm": None, "fda-predicates": None}

# The expected numbers, from a Node run of the engine on the bundle. Counting rules restate web/anygraph.js's
# header comment on their own, so a slip in the page's counting shows up as a difference here.
NODE = r"""
import { readFileSync } from "node:fs";
const [root, dir, graphPath, start, names] = process.argv.slice(1);
const { openDb } = await import(`${root}/web/db.js`);
const { loadProfile } = await import(`${root}/web/profile.js`);
const { reach, removeOne, supportingRecords, noticeChain, sourceCheck, pastRecords } = await import(`${root}/web/engine.js`);
import { existsSync } from "node:fs";
const j = (f) => JSON.parse(readFileSync(f, "utf8"));
const p = loadProfile(j(`${dir}/profile.json`)), about = j(`${dir}/about.json`), graph = j(graphPath);
const db = await openDb({ wasm: readFileSync(`${root}/web/vendor/relate-wasm/relate_bg.wasm`), graph, queries: {} });
const key = start || p.start.default;
const r = await reach(db, p, key), rows = r.rows;
const counts = about.counts ?? {};
const want = new Set();
for (const g of Object.values(counts)) { if (g.count) continue; if (g.distinct) want.add(g.distinct); for (const k of Object.keys({ ...g.where, ...g.only })) want.add(k); }
const props = new Map();
for (const row of rows) {
  if (!want.size) break;
  const T = p.target, one = {};
  for (const k of want) one[k] = (await db.query(`MATCH (n:${T} {${p.nodes[T].key}: $k}) RETURN n.${k} AS v`, { k: row.key })).rows[0]?.v;
  props.set(row.key, one);
}
const val = (name, rows = r.rows) => {
  if (name in counts) {
    const g = counts[name], ids = new Map();
    if (g.count) return graph.nodes[g.count].filter((n) => Object.entries(g.where ?? {}).every(([k, v]) => n[k] === v)).length;
    const has = (row, cond) => Object.entries(cond ?? {}).every(([k, v]) => props.get(row.key)?.[k] === v);
    for (const row of rows) {
      if ((g.kind && row.kind !== g.kind) || !has(row, g.where)) continue;
      if ((g.hops != null && row.via.length !== g.hops) || (g.minHops != null && row.via.length < g.minHops)) continue;
      const id = g.distinct ? props.get(row.key)?.[g.distinct] ?? row.key : row.key;
      ids.set(id, (ids.get(id) ?? true) && (!g.only || has(row, g.only)));
    }
    return [...ids.values()].filter(Boolean).length;
  }
  const [k, a] = name.split(":");
  return {
    named: () => rows.filter((x) => x.kind === "named").length,
    reached: () => rows.filter((x) => x.kind === "reached").length,
    total: () => rows.length,
    weight: () => rows.reduce((s, x) => s + (Number(x.weight) || 0), 0),
    depth: () => rows.filter((x) => x.depth === Number(a)).length,
    via: () => rows.filter((x) => x.via.some((h) => h.type === a)).length,
    count: () => graph.nodes[a].length,
    statements: () => r.statements,
  }[k]?.() ?? null;
};
const out = { values: Object.fromEntries(JSON.parse(names).map((n) => [n, val(n)])), keys: rows.map((x) => String(x.key)), depths: rows.map((x) => x.depth) };
// about.listed: the list's size in words where a target can take more than one row (Relate: "{crates} crates on {total} rows").
const listed = [...String(about.listed ?? "").matchAll(/\{([A-Za-z]+(?::[A-Za-z0-9_]+)?)\}/g)].map((m) => m[1]);
out.listed = Object.fromEntries(listed.map((n) => [n, val(n)]));
const ok = new Set(p.carries.filter((c) => c.removable && c.words).map((c) => c.type)), on = new Map();
for (const row of rows) for (const k of new Set(row.via.filter((h) => ok.has(h.type)).map((h) => h.relKey))) on.set(k, (on.get(k) ?? 0) + 1);
const first = [...on].sort((x, y) => y[1] - x[1] || (x[0] < y[0] ? -1 : 1))[0]?.[0];
if (first) {
  const rm = await removeOne(db, p, key, first);
  out.remove = { relKey: first, after: rm.after.length, lost: rm.lost.length, extra: Object.fromEntries(listed.filter((n) => n !== "total").map((n) => [`after:${n}`, val(n, rm.after)])) };
}
const s = await supportingRecords(db, p, key);
out.records = { kept: s.kept.length, alone: s.alone, walks: s.walks, ...Object.fromEntries(Object.entries(s.byType).map(([t, n]) => [`kept:${t}`, n])) };
out.records.total = rows.length;
Object.assign(out.records, out.listed);
const flat = [], walkTree = (ns, d) => { for (const n of ns) { flat.push([d, String(n.key)]); walkTree(n.children, d + 1); } };
walkTree(noticeChain(rows, p).roots, 0);
out.chain = flat;
if (p.sourceCheck?.length) {
  const off = async () => { throw new Error("network off in the check"); };
  const recorded = existsSync(`${dir}/recorded.json`) ? j(`${dir}/recorded.json`) : null, hops = rows.flatMap((x) => x.via);
  out.source = { values: {}, record: [] };
  let differs = 0;
  for (const c of p.sourceCheck) {
    const mine = hops.filter((h) => h.type === c.carry);
    if (!mine.length) continue;
    const sc = await sourceCheck(p, mine, { recorded, db, fetchJson: off, fetchText: off });
    Object.assign(out.source.values, { [`sc:${c.carry}:matched`]: sc.matched, [`sc:${c.carry}:hops`]: sc.hops }, sc.unanswered ? { [`sc:${c.carry}:unanswered`]: sc.unanswered } : {});
    differs += sc.differs.length;
    out.source.recordedOn ??= sc.recordedOn;
    if (c.confirms === "record") out.source.record.push({ carry: c.carry, hops: sc.hops, quoted: graph.rels[c.carry]?.some((r) => r.p) ?? false });
  }
  if (differs) out.source.values["sc:differs"] = differs;
}
if (typeof p.snapshots === "string") {
  const pr = await pastRecords(db, p, key, j(`${dir}/${p.snapshots}`));
  out.past = { dates: pr.dates.length, counts: pr.lists.map((l) => l.length) };
}
// relate-wasm 1.5.1+ (1.6.0 too): a Node process that ran supportingRecords stays idle and never exits; the
// browser is unaffected. Exit once stdout is flushed (a pipe on macOS is asynchronous).
process.stdout.write(JSON.stringify(out) + "\n", () => process.exit(0));
"""

FAILS = []
EXP = {}  # each example's Node run at its default start, reused by the offline step
UNREACHABLE = "Couldn't reach that address. Check that it's right and the database is running."
# web/remote.js notLetIn: a web page that relate serve on this machine didn't let in.
notLetIn = lambda origin: (f"Couldn't reach that address from this page. If it's relate serve on this machine, check that it's running and "  # noqa: E731
                           f"was started with --ws-allow-origin {origin} (tools/neo4j/serve.sh adds the hosted page's).")


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        FAILS.append(what)
        sys.exit(1)


def expected(key, start, names):
    d = os.path.join(WEB, "data", "examples", key)
    graph = os.path.join(WEB, EXAMPLES[key] or f"data/examples/{key}/graph.json")
    r = subprocess.run(["node", "--input-type=module", "-e", NODE, ROOT, d, graph, start or "", json.dumps(names)],
                       capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        sys.exit(f"node run for {key} failed:\n{r.stderr[-2000:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


READY = "document.body.dataset.ready === 'true'"
VALUES = "() => [...document.querySelectorAll('[data-v]')].map((e) => [e.dataset.v, e.textContent])"
NUM = lambda s: int(s.replace(",", ""))  # noqa: E731
# The plate key, built from each example's words (judge pass 4: "one more citation away from the recall").
KEY_LINE = {
    "nc-water": "Each column is one more sale record away from the outfall.",
    "relate-cargo": "Each column is one more Relate crate away from rustls.",
    "neo4j-npm": "Each column is one more Neo4j package away from the advisories.",
    "fda-predicates": "Each column is one more predicate citation away from the recall.",
}
OVERFLOW = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


def numbers(page, key, start=None):
    found = page.evaluate(VALUES)
    names = sorted({n for n, _ in found})
    exp = expected(key, start, names)
    if not start:
        EXP[key] = exp
    bundle, key = key, f"{key} {start}" if start else key
    bad = [f"{n} shows {t}, engine {exp['values'].get(n)}" for n, t in found if NUM(t) != exp["values"].get(n)]
    check(found and not bad, f"{key}: {len(found)} numbers on screen ({', '.join(names)}) equal the engine's run" + (f": {bad}" if bad else ""))
    with open(os.path.join(WEB, "data", "examples", bundle, "about.json")) as fh:
        about = json.load(fh)
    # The headline is the example's own sentence, its {vars} filled with numbers (wave 9: Relate and npm had lost theirs).
    head = about.get("headlineUnnamed") if exp["values"].get("named") == 0 and about.get("headlineUnnamed") else about.get("headline")
    if isinstance(head, str):
        pattern = re.escape(head)
        pattern = re.sub(r"\\\{[A-Za-z]+(?:\\?:[A-Za-z0-9_]+)?\\\}", r"[\\d,]+", pattern)
        line = page.text_content("#line")
        check(re.fullmatch(pattern, line) is not None, f"{key}: the headline is about.json's own sentence ({line[:90]!r})")
    if about.get("statement"):
        check(ran_line(page, about, exp), f"{key}: Relate ran this: {page.text_content('#ran-sum')!r}")
    if about.get("caveat"):
        # A start no notice is about (NC: not Asheboro's outfall) takes caveatUnnamed, and never the notice start's caveat.
        unnamed = "caveatUnnamed" in about and exp["values"].get("named") == 0
        cav = about["caveatUnnamed"] if unnamed else about["caveat"]
        check(cav in page.text_content("#caveat") and page.text_content("#list-caveat") == cav
              and not (unnamed and about["caveat"] in page.text_content("#caveat")),
              f"{key}: the {'unnamed start' if unnamed else ''} caveat shows by the figures and over the list".replace("the  ", "the "))
    # A long floor: the short line under the caveat, the rest behind "What this leaves out", closed.
    if about.get("floorShort"):
        check(page.text_content("#caveat").endswith(about["floorShort"]) and about["floor"] not in page.text_content("#caveat")
              and page.is_hidden("#floor-text") and page.text_content("#floor-text") == about["floor"] and page.text_content("#floor summary") == "What this leaves out",
              f"{key}: the floor's short line under the caveat, the rest behind What this leaves out")
    else:
        check(page.is_hidden("#floor"), f"{key}: no floor disclosure")
    if not start:
        check(page.text_content("#k-cols") == KEY_LINE[bundle], f"{key}: the plate key reads {page.text_content('#k-cols')!r}")
    starts =[x for x in about.get("starts", []) if x.get("title")]
    if len(starts) > 1 and not start:
        shown = page.eval_on_selector_all("#starts a", "as => as.map((a) => [a.textContent, a.getAttribute('aria-current')])")
        check([t for t, _ in shown] == [x["title"] for x in starts] and [t for t, c in shown if c] == [starts[0]["title"]],
              f"{key}: {len(starts)} starts offered by title, the default marked")
    # The cards name the thing (a sale record, a dependency), and give the list's size in the example's own words.
    with open(os.path.join(WEB, "data", "examples", bundle, "profile.json")) as fh:
        prof = json.load(fh)
    cards = page.text_content("#cards")
    check(not re.search(r"\b(Each|one) relationship\b", cards), f"{key}: the cards name the thing, not 'relationship'")
    size = sized(about, exp)
    card = f"{exp['values'][about.get('nounCount', 'total')]:,} {about.get('noun', {}).get('many', 'rows')}"
    check(f"A set of relationships the {card} can't do without" in cards, f"{key}: Supporting records card says 'A set of relationships the {card} can't do without'")
    keys = page.eval_on_selector_all("#rows li", "ls => ls.map((l) => l.dataset.key)")
    check(keys == exp["keys"], f"{key}: the list is reach()'s {len(exp['keys'])} rows in its order")
    depths = page.eval_on_selector_all("#rows li", "ls => ls.map((l) => +l.querySelector('.r').textContent)")
    check(depths == exp["depths"], f"{key}: each row shows its depth")
    page.click('[data-go="chain"]')
    chain = page.eval_on_selector_all("#chain-out li", "ls => ls.map((l) => { let d = 0; for (let x = l.parentElement; x && x.id !== 'chain-out'; x = x.parentElement) if (x.tagName === 'LI') d++; return [d, l.dataset.key]; })")
    check(chain == exp["chain"], f"{key}: Notice chain is noticeChain()'s tree, {len(chain)} rows")
    page.click('[data-go="records"]')
    page.wait_for_selector("#rec-out [data-v=kept]", timeout=600000)
    got = dict(page.evaluate("() => [...document.querySelectorAll('#rec-out [data-v]')].map((e) => [e.dataset.v, +e.textContent.replace(/,/g, '')])"))
    check(got == exp["records"], f"{key}: Supporting records in the worker equal supportingRecords() ({got})")
    rec = page.text_content("#rec-out")
    check(f"give the same {size}." in rec and "left out on their own from the whole graph." in rec, f"{key}: Supporting records gives the list as {size}, and 'alone' is from the whole graph")
    words = {c["words"]["many"]: c["words"]["one"] for c in prof["carries"] if c.get("words")}
    if "source" in exp:
        page.click('[data-go="source"]')
        page.wait_for_selector("#src-out [data-v]", timeout=120000)
        got = dict(page.evaluate("() => [...document.querySelectorAll('#src-out [data-v]')].map((e) => [e.dataset.v, +e.textContent.replace(/,/g, '')])"))
        check(got == exp["source"]["values"], f"{key}: Source check with the network blocked equals sourceCheck() on recorded.json, entry by entry ({got})")
        text = page.text_content("#src-out")
        check(not [m for m in words if re.search(rf"(?<![\d,])1 {re.escape(m)}\b", text + rec)], f"{key}: no '1 <plural>' in Source check or Supporting records")
        check("Asked live just now" not in text, f"{key}: with every live request blocked, it never says Asked live just now")
        for rc in exp["source"]["record"]:
            check(f"the check confirms only that the record at the far end" in text and (not rc["quoted"] or page.locator("#src-out .quote").count() >= rc["hops"]),
                  f"{key}: {rc['carry']} is counted as record-only ({rc['hops']}), said so, each with its quote")
        if exp["source"]["recordedOn"]:
            check("the answers saved on " in page.text_content("#src-out"), f"{key}: Source check says the answers saved on, for {exp['source']['recordedOn']}")
    if "past" in exp:
        page.click('[data-go="past"]')
        page.wait_for_selector("#past-out [data-v]", timeout=300000)
        got = dict(page.evaluate("() => [...document.querySelectorAll('#past-out [data-v]')].map((e) => [e.dataset.v, +e.textContent.replace(/,/g, '')])"))
        c = exp["past"]["counts"]
        bad = [k for k, v in got.items() if k != "past:dates" and v != c[int(k.split(":")[1])]]
        check(got.get("past:dates") == exp["past"]["dates"] and not bad and "past:0" in got and f"past:{len(c) - 1}" in got,
              f"{key}: Past records shows {len(got) - 1} of {len(c)} dates (first, last, every change), each equal to pastRecords()")
        when = page.eval_on_selector_all("#past-out tbody tr td:first-child", "ts => ts.map((t) => t.textContent)")
        check(len(set(when)) == len(when), f"{key}: no two Past records rows read the same date ({[w for w in when if when.count(w) > 1][:2]})")
    if "remove" in exp:
        page.click('[data-go="remove"]')
        check(page.eval_on_selector("#rm-pick", "s => s.value") == exp["remove"]["relKey"], f"{key}: Remove one offers {exp['remove']['relKey']} first")
        # A name two rows share (FDA: CARESCAPE R860) carries its key wherever a sentence names it.
        bare = page.evaluate("""() => {
          const ns = [...document.querySelectorAll('#rows li .nm')].map((e) => e.firstChild.textContent);
          const two = [...new Set(ns.filter((n, i) => ns.indexOf(n) !== i))];
          // A longer name that holds a shared one ("MODIFICATION TO LTV 1000 VENTILATOR/...") is its own name: drop it first.
          const longer = [...new Set(ns)].filter((n) => !two.includes(n) && two.some((d) => n.includes(d))).sort((a, b) => b.length - a.length);
          const said = [...document.querySelectorAll('#rm-pick option, #rows .via')].map((e) => longer.reduce((t, n) => t.split(n).join(""), e.textContent));
          return [two, said.filter((t) => two.some((n) => t.split(n).slice(1).some((rest) => !rest.startsWith(' ('))))];
        }""")
        check(not bare[1], f"{key}: names two rows share ({bare[0]}) carry their key in Remove one and the list ({bare[1][:2]})")
        page.click("#rm-go")
        page.wait_for_selector("#rm-out [data-v=after]", timeout=60000)
        got = dict(page.evaluate("() => [...document.querySelectorAll('#rm-out [data-v]')].map((e) => [e.dataset.v, +e.textContent.replace(/,/g, '')])"))
        want = {"after": exp["remove"]["after"], **exp["remove"]["extra"], **({"lost": exp["remove"]["lost"]} if exp["remove"]["lost"] else {})}
        check(got == want, f"{key}: Remove one gives {want}, as removeOne() does (page {got})")
        # Wave 9 R1: the same removal as one statement, or the example's note where this engine can't run that form.
        if about.get("statement"):
            out = page.inner_text("#rm-out")
            if about.get("cutStatement") and (not about.get("cutNeeds") or at_least(RELATE_WASM, about["cutNeeds"])):
                check(f"One statement, with it refused inside the path search, gives the same {exp['remove']['after']:,} rows" in out,
                      f"{key}: Remove one as one statement gives the same {exp['remove']['after']} rows ({out[-110:]!r})")
            else:
                check(about["cutNote"] in out, f"{key}: Remove one says why there is no one-statement form on relate-wasm {RELATE_WASM}")


RELATE_WASM = json.load(open(os.path.join(WEB, "vendor", "relate-wasm", "package.json")))["version"]


def at_least(have, need):
    a, b = ([int(x) for x in v.split(".")] for v in (have, need))
    return a >= b


def ran_line(page, about, exp):
    """Wave 9 R1: the collapsed "Relate ran this" line under the cards, its rows and statements from this run."""
    n, st = f"{len(exp['keys']):,}", f"{exp['values']['statements']:,}"
    depth = ", each at the same depth," if about["statement"].get("depth", "depth") is not None else ""
    want = rf"Relate ran this: one statement, {n} rows, \d+ ms\. Same {n} rows{depth} as the walk's {st} statements\."
    return (page.is_visible("#ran") and not page.eval_on_selector("#ran", "d => d.open")
            and re.fullmatch(want, page.text_content("#ran-sum")) is not None)


def sized(about, exp):
    """The list's size as the page words it: about.listed with the run's numbers, else '<total> <noun.many>'."""
    if not about.get("listed"):
        return f"{exp['values'].get('total', len(exp['keys'])):,} {about.get('noun', {}).get('many', 'rows')}"
    return re.sub(r"\{([A-Za-z]+(?::[A-Za-z0-9_]+)?)\}", lambda m: f"{exp['listed'][m.group(1)]:,}", about["listed"])


def toy(tmp):
    graph = {"version": 1, "schema": {"nodes": {"Pkg": "id"}, "rels": {"DEP": ["Pkg", "Pkg"]}}, "counts": {"nodes": 4, "relationships": 4},
             "load": {"indexes": [], "nodes": {"Pkg": "UNWIND $rows AS r CREATE (n:Pkg) SET n = r"},
                      "rels": {"DEP": "UNWIND $rows AS r MATCH (a:Pkg {id: r.a}), (b:Pkg {id: r.b}) CREATE (a)-[:DEP]->(b)"}},
             "nodes": {"Pkg": [{"id": k, "name": k.upper()} for k in "abcd"]},
             "rels": {"DEP": [{"a": "b", "b": "a"}, {"a": "c", "b": "b"}, {"a": "b", "b": "c"}, {"a": "d", "b": "d"}]}}
    prof = {"profile": 1, "title": "Toy", "nodes": {"Pkg": {"key": "id", "name": "name"}}, "start": {"label": "Pkg", "default": "a"}, "target": "Pkg",
            "carries": [{"type": "DEP", "from": "Pkg", "to": "Pkg", "along": "in", "max": 5, "removable": True,
                         "words": {"one": "dependency", "many": "dependencies", "hop": "{b} depends on {a}"}}]}
    bad = json.loads(json.dumps(prof))
    bad["carries"][0]["where"] = "true DETACH DELETE b"
    nope = json.loads(json.dumps(prof))
    nope["carries"][0]["type"] = "NOPE"
    shape = json.loads(json.dumps(graph))
    shape["load"]["indexes"] = {}
    dup = json.loads(json.dumps(graph))  # two Pkg nodes keyed "c": the walk would join them
    dup["nodes"]["Pkg"].append({"id": "c", "name": "C2"})
    files = {}
    for name, body in [("graph.json", graph), ("profile.json", prof), ("bad-profile.json", bad), ("nope-profile.json", nope), ("shape-graph.json", shape), ("dup-graph.json", dup)]:
        files[name] = os.path.join(tmp, name)
        with open(files[name], "w") as f:
            json.dump(body, f)
    files["broken.json"] = os.path.join(tmp, "broken.json")
    with open(files["broken.json"], "w") as f:
        f.write('{"profile": 1,')
    files["big.json"] = os.path.join(tmp, "big.json")
    with open(files["big.json"], "wb") as f:
        f.truncate(51 * 1024 * 1024)
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9005)
    args = ap.parse_args()
    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    serve = lambda: subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", WEB, str(args.port)],  # noqa: E731
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    server = serve()
    url = f"http://127.0.0.1:{args.port}/anygraph.html"
    try:
        time.sleep(1)
        with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
            browser = p.chromium.launch(channel="chrome")
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            # Only this server answers, so Source check takes each bundle's recorded.json, as Node does below.
            local = f"http://127.0.0.1:{args.port}/"
            ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(local) else r.abort())
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            built = [k for k in EXAMPLES if os.path.exists(os.path.join(WEB, "data", "examples", k, "about.json"))]
            for key in EXAMPLES:
                if key not in built:
                    print(f"skip  {key}: no bundle in web/data/examples/{key} yet")
            for key in built:
                page.goto(f"{url}?graph={key}")
                page.wait_for_function(READY, timeout=60000)
                check(page.is_hidden("#msg"), f"{key}: opens with no message")
                numbers(page, key)
                with open(os.path.join(WEB, "data", "examples", key, "about.json")) as fh:
                    others = [s["key"] for s in json.load(fh).get("starts", [])][1:]
                for s in others:
                    page.goto(f"{url}?graph={key}&start={s}")
                    page.wait_for_function(READY, timeout=60000)
                    check(page.is_hidden("#msg") and page.get_attribute("#starts [aria-current]", "href").endswith(f"start={s}"), f"{key}: start {s} opens and is marked")
                    numbers(page, key, s)
            # Wave 9 R1 at phone width, network blocked as above: the line shows on every example.
            page.set_viewport_size({"width": 390, "height": 844})
            for key in built:
                page.goto(f"{url}?graph={key}")
                page.wait_for_function(READY, timeout=60000)
                with open(os.path.join(WEB, "data", "examples", key, "about.json")) as fh:
                    about = json.load(fh)
                if about.get("statement"):
                    check(ran_line(page, about, EXP[key]), f"390 px, {key}: Relate ran this: {page.text_content('#ran-sum')!r}")
            page.set_viewport_size({"width": 1440, "height": 900})

            # recorded.json unreachable and every live request blocked: it says no record answered, never "Asked live".
            page.route("**/recorded.json", lambda r: r.abort())
            page.goto(f"{url}?graph=fda-predicates")
            page.wait_for_function(READY, timeout=60000)
            page.click('[data-go="source"]')
            page.wait_for_selector("#src-out p.small", timeout=120000)
            text = page.text_content("#src-out")
            check("No record answered here, live or recorded. The recorded answers need the network once." in text and "Asked live" not in text,
                  f"fda-predicates: with no answer live or recorded, Source check says so ({text[-160:]})")
            page.unroute("**/recorded.json")
            page.goto(f"{url}?graph=nope")
            page.wait_for_function(READY, timeout=60000)
            check(page.text_content("#msg") == "No example called nope. Showing NC water.", "?graph=nope says so in one line")
            check(page.get_attribute('.pick [data-ex="nc-water"]', "aria-current") == "page" and page.text_content('[data-v="total"]') == "77", "?graph=nope shows NC water, 77 systems")
            page.goto(f"{url}?start=nope")
            page.wait_for_function(READY, timeout=60000)
            check(page.text_content("#msg").startswith('Start "nope" not found') and page.text_content('[data-v="total"]') == "77",
                  "?start=nope gives the engine's one line and keeps the default start")
            # A start no notice is about: the example's own headline, never "The notice named 0".
            page.goto(f"{url}?graph=nc-water&start=NC0003573002")
            page.wait_for_function(READY, timeout=60000)
            line = page.text_content("#line")
            with open(os.path.join(WEB, "data", "examples", "nc-water", "about.json")) as fh:
                head = json.load(fh)["headlineUnnamed"]
            check(line.startswith(head.split(" {")[0]) and "named 0" not in line, f"a start the notice is not about gets its own headline ({line})")
            numbers(page, "nc-water", "NC0003573002")

            f = toy(tmp)
            page.goto(url)
            page.wait_for_function(READY, timeout=60000)

            def load(graph, prof):
                page.evaluate("document.getElementById('msg').hidden = true")
                page.set_input_files("#f-graph", graph)
                page.set_input_files("#f-prof", prof)
                page.click("#f-go")
                page.wait_for_function("!document.getElementById('msg').hidden && !document.getElementById('msg').textContent.startsWith('Opening')", timeout=20000)
                return page.text_content("#msg")

            stmts = page.text_content('[data-v="statements"]')
            check(load(f["big.json"], f["profile.json"]) == "This file is 51 MB; the page takes up to 50 MB.", "a 51 MB file is refused before reading")
            check(load(f["graph.json"], f["broken.json"]).startswith("profile.json is not valid JSON:"), "malformed JSON is refused with its message")
            msg = load(f["graph.json"], f["bad-profile.json"])
            check(msg.startswith("Profile carries[0].where:") and "would change the graph" in msg, f"a profile whose where has DETACH DELETE is refused ({msg})")
            msg = load(f["shape-graph.json"], f["profile.json"])
            check(msg == "graph.json load.indexes must be a list of statements, in the shape the examples use.", f"a graph.json of the wrong shape names the field in one line ({msg})")
            msg = load(f["graph.json"], f["nope-profile.json"])
            check(msg == "No NOPE relationships between Pkg and Pkg in this graph.", f"a carry with no relationships in the graph says so ({msg})")
            msg = load(f["dup-graph.json"], f["profile.json"])
            check(msg == "Pkg.id isn't unique: 2 nodes share 'c'. The tools need one node per key.", f"a key two nodes share is refused, named, before anything opens ({msg})")
            check(page.text_content('[data-v="statements"]') == stmts and page.text_content('[data-v="total"]') == "77", "after a refusal nothing ran: NC is still on screen")
            page.evaluate("document.getElementById('msg').hidden = true")
            page.set_input_files("#f-graph", f["graph.json"])
            page.set_input_files("#f-prof", f["profile.json"])
            page.click("#f-go")
            page.wait_for_function("document.querySelector('[data-v=total]')?.textContent === '3'", timeout=30000)
            check(page.eval_on_selector_all("#rows li", "ls => ls.map((l) => l.dataset.key)") == ["a", "b", "c"], "a toy graph from files opens: a, then b, then c once (the b-c cycle ends)")
            # The two example files under From files are NC's own, and opened from files they give NC's list.
            hrefs = [page.get_attribute(f"#{i}", "href") for i in ("ex-graph", "ex-prof")]
            check(hrefs == ["data/graph.json", "data/examples/nc-water/profile.json"] and all(page.get_attribute(f"#{i}", "download") for i in ("ex-graph", "ex-prof")),
                  f"From files offers NC's graph.json and profile.json as downloads ({hrefs})")
            page.set_input_files("#f-graph", os.path.join(WEB, hrefs[0]))
            page.set_input_files("#f-prof", os.path.join(WEB, hrefs[1]))
            page.click("#f-go")
            page.wait_for_function("document.querySelector('[data-v=total]')?.textContent === '77'", timeout=60000)
            check(True, "the two example files, opened from files, give NC's 77 systems")
            # From Neo4j: nothing of the driver loads with the page; a bad address gets checkUri's own line.
            page.goto(url)
            page.wait_for_function(READY, timeout=60000)
            loaded = lambda: page.evaluate("performance.getEntriesByType('resource').map((e) => e.name).filter((n) => /remote\\.js|neo4j-driver/.test(n))")  # noqa: E731
            check(not loaded(), "the page loads neither remote.js nor the Neo4j driver until asked")
            page.fill("#n-uri", "http://127.0.0.1:7474")
            page.dispatch_event("#n-uri", "change")
            page.wait_for_function("!document.getElementById('msg').hidden", timeout=20000)
            check(page.text_content("#msg").startswith("Give a Neo4j address that starts"), f"a Query API address is refused with remote.js's line ({page.text_content('#msg')})")
            check(not [n for n in loaded() if "neo4j-driver" in n], "checking an address loads remote.js but not the driver")
            # An address where nothing listens: one plain line, not the driver's WebSocket paragraph.
            closed = socket.socket()
            closed.bind(("127.0.0.1", 0))
            port = closed.getsockname()[1]
            closed.close()
            page.fill("#n-uri", f"bolt://127.0.0.1:{port}")
            page.click("#n-go")
            page.wait_for_function("!/^(Connecting|$)/.test(document.getElementById('n-msg').textContent)", timeout=120000)
            check(page.text_content("#n-msg") == UNREACHABLE, f"a closed Neo4j address gets one plain line ({page.text_content('#n-msg')})")
            # Served over https (a made-up origin, each request answered from this server), a plain bolt:// to
            # another host is refused with remote.js's https line before anything connects.
            sctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            sctx.route("https://first-call.test/**", lambda r: r.fulfill(response=sctx.request.get(local + r.request.url.split("first-call.test/", 1)[1])))
            spage = sctx.new_page()
            spage.goto("https://first-call.test/anygraph.html")
            spage.wait_for_function(READY, timeout=60000)
            spage.fill("#n-uri", "bolt://neo4j.example.org:7687")
            spage.dispatch_event("#n-uri", "change")
            spage.wait_for_function("!document.getElementById('msg').hidden", timeout=20000)
            check(spage.text_content("#msg").startswith("This page is served over https, so it can only reach encrypted Neo4j addresses"),
                  f"from https, a plain bolt:// to another host is refused ({spage.text_content('#msg')})")
            sctx.close()
            # From https to relate serve on this machine, the way the hosted page reaches it: plain ws:// (the driver
            # is told encrypted: false) and the page's Origin let in by tools/neo4j/serve.sh. Chrome's local-network
            # prompt can't show headless, so this browser has it off, as tools/check_neo4j_tools.py does.
            bolt = args.port + 2
            probe = socket.socket()
            bolt_free = probe.connect_ex(("127.0.0.1", bolt)) != 0
            probe.close()
            if shutil.which("relate") and bolt_free:
                pw = secrets.token_hex(12)

                def relate_serve(origin):
                    proc = subprocess.Popen([os.path.join(ROOT, "tools", "neo4j", "serve.sh")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                            env={**os.environ, "NEO4J_PASSWORD": pw, "BOLT_PORT": str(bolt), "PAGE_ORIGIN": origin})
                    for _ in range(100):
                        with socket.socket() as sk:
                            if sk.connect_ex(("127.0.0.1", bolt)) == 0:
                                return proc
                        time.sleep(0.1)
                    proc.terminate()
                    raise RuntimeError("relate serve did not open its Bolt port")

                lbrowser = p.chromium.launch(channel="chrome", args=["--disable-features=LocalNetworkAccessChecks"])
                try:
                    for origin, want in (("https://first-call.test", "Copied 8,964 nodes and 9,935 relationships from Neo4j."),
                                         ("https://esbuilds.github.io", notLetIn("https://first-call.test"))):
                        rs = relate_serve(origin)
                        try:
                            # The refusal at phone width, where the flag line wraps: the flag itself stays on one line.
                            lctx = lbrowser.new_context(viewport={"width": 1440 if want.startswith("Copied") else 390, "height": 900}, service_workers="block")
                            lctx.route("https://first-call.test/**", lambda r: r.fulfill(response=lctx.request.get(local + r.request.url.split("first-call.test/", 1)[1])))
                            lpage = lctx.new_page()
                            lpage.goto("https://first-call.test/anygraph.html")
                            lpage.wait_for_function(READY, timeout=60000)
                            lpage.fill("#n-uri", f"bolt://localhost:{bolt}")
                            lpage.fill("#n-user", "neo4j")
                            lpage.fill("#n-pass", pw)
                            lpage.click("#n-go")
                            lpage.wait_for_function("/^(Copied|Not|Give|This|No |Couldn)/.test(document.getElementById('n-msg').textContent)", timeout=300000)
                            got = lpage.text_content("#n-msg")
                            if want.startswith("Copied"):
                                check(got == want and lpage.text_content('[data-v="total"]') == "77",
                                      f"from https, relate serve on this machine with the page's Origin let in copies NC: {got}")
                            else:
                                check(got == want, f"from https, relate serve without the page's Origin gets a line naming --ws-allow-origin ({got})")
                                flag = lpage.eval_on_selector_all("#n-msg .nb", "es => es.map((e) => [e.textContent, e.getClientRects().length])")
                                check(flag == [["--ws-allow-origin", 1]], f"390 px: --ws-allow-origin stays on one line in that message ({flag})")
                            lctx.unroute_all(behavior="ignoreErrors")  # a request still in flight must not fail the next context
                            lctx.close()
                        finally:
                            rs.terminate()
                            rs.wait()
                finally:
                    lbrowser.close()
            else:
                print(f"skip  From https to relate serve: {'relate is not on PATH' if not shutil.which('relate') else f'port {bolt} is in use'}")
            env = os.environ.get("FIRST_CALL_NEO4J_ENV")
            if env:
                # A Neo4j with the store pushed (C's docs/neo4j.md), local or Aura. Read like tests/web/remote.test.mjs; the
                # password goes into the form as a person would type it and is never printed.
                with open(env) as fh:
                    cfg = dict(line.strip().split("=", 1) for line in fh if re.match(r"^\w+=", line))
                page.goto(url)
                page.wait_for_function(READY, timeout=60000)
                page.evaluate("document.body.removeAttribute('data-ready')")
                nc_list = page.text_content("#list-caveat")
                page.fill("#n-uri", cfg.get("NEO4J_BOLT_URI", "bolt://127.0.0.1:7687"))
                page.fill("#n-user", cfg["NEO4J_USERNAME"])
                page.fill("#n-pass", cfg["NEO4J_PASSWORD"])
                said = []
                page.on("console", lambda m: said.append(m.text))
                page.fill("#n-db", cfg.get("NEO4J_DATABASE", "neo4j"))
                page.click("#n-go")
                page.wait_for_function("/^(Copied|Not|Give|This)/.test(document.getElementById('n-msg').textContent)", timeout=300000)
                msg = page.text_content("#n-msg")
                copied = "Copied 8,964 nodes and 9,935 relationships from Neo4j."
                check(msg == copied, f"NC copied in from Neo4j: {msg}")
                # The copied line once, under the headline: no banner on success, and The list keeps NC's own note.
                check(page.is_hidden("#msg"), "no top banner after a successful copy-in")
                check(page.text_content("#caveat").startswith(copied + " Read only:"), "the copied line sits under the headline")
                check(page.text_content("#list-caveat") == nc_list, f"The list keeps the example's own note ({page.text_content('#list-caveat')})")
                check(page.text_content('[data-v="total"]') == "77" and page.input_value("#n-pass") == "", "the copy walks to 77 systems, and the password field is empty")
                check(page.evaluate("localStorage.length + sessionStorage.length") == 0 and "bolt" not in page.url and "7687" not in page.url,
                      "nothing of the connection is in storage or the URL")
                check(not [m for m in said if cfg["NEO4J_PASSWORD"] in m], f"the password is in none of the {len(said)} console messages")
                page.click('[data-go="records"]')
                page.wait_for_selector("#rec-out [data-v=kept]", timeout=600000)
                check(page.text_content('#rec-out [data-v="kept"]') == "143", "Supporting records on the copy: 143, as on the bundle")
                # Another example's profile on this database: none of its labels, and the line says what to do next.
                page.goto(f"{url}?graph=fda-predicates")
                page.wait_for_function(READY, timeout=60000)
                page.fill("#n-uri", cfg.get("NEO4J_BOLT_URI", "bolt://127.0.0.1:7687"))
                page.fill("#n-user", cfg["NEO4J_USERNAME"])
                page.fill("#n-pass", cfg["NEO4J_PASSWORD"])
                page.fill("#n-db", cfg.get("NEO4J_DATABASE", "neo4j"))
                page.click("#n-go")
                page.wait_for_function("/^(Copied|Not|Give|This|No )/.test(document.getElementById('n-msg').textContent)", timeout=300000)
                msg = page.text_content("#n-msg")
                check(msg == "This database has none of FDA predicate lineage's labels. Add a profile.json for it: field list in docs/page.md.",
                      f"the open example's profile on a database without its labels says what to do next ({msg})")
            else:
                print("skip  From Neo4j copy-in: FIRST_CALL_NEO4J_ENV is not set")
            check(not errors, f"no page errors ({errors})")
            ctx.close()

            # Offline after one visit.
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.goto(url)
            page.wait_for_function(READY, timeout=60000)
            page.wait_for_function("navigator.serviceWorker.controller || navigator.serviceWorker.ready.then(() => true)", timeout=30000)
            missing = None
            for _ in range(60):
                missing = page.evaluate("""async () => {
                  const urls = [location.origin + location.pathname, ...performance.getEntriesByType('resource').map((e) => e.name)]
                    .filter((u) => u.startsWith(location.origin + '/') && !u.endsWith('/sw.js'));
                  const miss = [];
                  for (const u of new Set(urls)) if (!(await caches.match(u))) miss.push(u);
                  return miss;
                }""")
                if not missing:
                    break
                page.wait_for_timeout(500)
            check(not missing, f"after one visit every file the page fetched is in the worker's cache ({missing})")
            # FDA opened once online, tools never pressed: offline, Source check and Past records still answer.
            page.goto(f"{url}?graph=fda-predicates")
            page.wait_for_function(READY, timeout=60000)
            for _ in range(60):
                missing = page.evaluate("""async () => {
                  const miss = [];
                  for (const f of ['recorded.json', 'snapshots.json', 'graph.json', 'profile.json', 'about.json'])
                    if (!(await caches.match(new URL('data/examples/fda-predicates/' + f, location.href).href))) miss.push(f);
                  return miss;
                }""")
                if not missing:
                    break
                page.wait_for_timeout(500)
            check(not missing, f"fda-predicates: after one open its recorded.json and snapshots.json are cached too ({missing})")
            # Network off for real: the server stops (the browser's offline mode doesn't reach the service worker's
            # own fetches), and starts again after.
            server.terminate()
            server.wait()
            ctx.set_offline(True)
            page.goto(url)
            page.wait_for_function(READY, timeout=60000)
            check(page.text_content('[data-v="total"]') == "77", "network off, reload: NC opens again, 77 systems")
            page.goto(f"{url}?graph=fda-predicates")
            page.wait_for_function(READY, timeout=60000)
            exp = EXP["fda-predicates"]
            page.click('[data-go="source"]')
            page.wait_for_selector("#src-out p.small", timeout=120000)
            got = dict(page.evaluate("() => [...document.querySelectorAll('#src-out [data-v]')].map((e) => [e.dataset.v, +e.textContent.replace(/,/g, '')])"))
            text = page.text_content("#src-out")
            check(got == exp["source"]["values"] and "the answers saved on " in text and "Asked live" not in text,
                  f"network off: FDA Source check answers from recorded.json ({got}), says the answers saved on, never Asked live")
            page.click('[data-go="past"]')
            page.wait_for_selector("#past-out [data-v]", timeout=300000)
            check(page.text_content('#past-out [data-v="past:dates"]') == str(exp["past"]["dates"]),
                  f"network off: FDA Past records walks its {exp['past']['dates']} dates")
            # An example never opened online: a plain line, and NC opens.
            page.goto(f"{url}?graph=neo4j-npm")
            page.wait_for_function(READY + " && !document.getElementById('msg').hidden", timeout=60000)
            msg = page.text_content("#msg")
            check(msg == "Neo4j's npm packages needs the network once. Open it while online and it works offline after that. Showing NC water."
                  and page.text_content('[data-v="total"]') == "77", f"network off, an example never opened: one plain line, then NC ({msg})")
            ctx.close()
            server = serve()
            time.sleep(1)

            ctx = browser.new_context(service_workers="block")
            page = ctx.new_page()
            for w in (360, 390, 1024, 1440):
                page.set_viewport_size({"width": w, "height": 800 if w < 600 else 900})
                page.goto(url)
                page.wait_for_function(READY, timeout=60000)
                shown = page.eval_on_selector_all("#rows li", "ls => ls.filter((l) => l.offsetParent).length")
                if w < 600:
                    check(shown == 10 and page.text_content("#rows-all") == "Show all 77", f"{w} px: the list shows 10 of 77 rows and a Show all 77 button")
                    page.click("#rows-all")
                    shown = page.eval_on_selector_all("#rows li", "ls => ls.filter((l) => l.offsetParent).length")
                check(shown == 77 and page.is_hidden("#rows-all"), f"{w} px: all 77 rows shown")
                cards = page.eval_on_selector_all(".try .t", "ts => ts.filter((t) => t.offsetParent && t.getBoundingClientRect().width > 0).map((t) => t.textContent)")
                check({"Source check", "Supporting records", "Notice chain", "Remove one"} <= set(cards), f"{w} px: each card shows its name before it is pressed ({cards})")
                tags = page.eval_on_selector_all("#rows li.named", "ls => ls.map((l) => l.querySelector('small').getBoundingClientRect().top - l.querySelector('.nm').getBoundingClientRect().top)")
                check(len(tags) == 10 and min(tags) > 10, f"{w} px: each of the 10 Named tags sits on its own line under the name")
                page.click('[data-go="remove"]')
                check(page.evaluate(OVERFLOW) <= 0, f"{w} px: no sideways scroll")
                if w >= 1024:
                    for key in built:
                        page.goto(f"{url}?graph={key}")
                        page.wait_for_function(READY, timeout=60000)
                        tops = page.eval_on_selector_all(".fig", "fs => fs.map((f) => Math.round(f.getBoundingClientRect().top))")
                        check(len(set(tops)) == 1, f"{w} px, {key}: its {len(tops)} figures share one row")
            browser.close()
    finally:
        server.terminate()
        server.wait()
    # The main page's strip says how many graphs open here: the page's fixed list, one picker link each.
    with open(os.path.join(WEB, "index.html")) as fh:
        strips = re.findall(r'class="anygraph-strip[^"]*" href="anygraph.html"><span class="n">(\d+)</span><span class="o">other graphs\.', fh.read())
    with open(os.path.join(WEB, "anygraph.html")) as fh:
        links = len(re.findall(r'<a data-ex="', fh.read()))
    # NC is the main page's own graph, so the strip counts the others.
    check(len(strips) == 2 and {int(n) for n in strips} == {len(EXAMPLES) - 1, links - 1},
          f"index.html's strip (both copies) says {strips[0] if strips else None} other graphs: {len(EXAMPLES) - 1} examples besides NC, {links - 1} picker links")
    print("check_anygraph: all ok")


if __name__ == "__main__":
    main()
