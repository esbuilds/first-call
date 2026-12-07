// The engine on D1's Relate Cargo bundle: a Package start, an Advisory that names the start and no Crate, and
// two carries that share a type (DEPENDS_ON Crate to Package, Crate to Crate).
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { loadProfile } from "../../web/profile.js";
import { reach, supportingRecords, noticeChain, sourceCheck, pastRecords, readToml } from "../../web/engine.js";

const B = new URL("../../web/data/examples/relate-cargo/", import.meta.url);
const load = (n) => JSON.parse(readFileSync(new URL(`${n}.json`, B)));
const [graph, about, recorded, snapshots] = ["graph", "about", "recorded", "snapshots"].map(load);
const p = loadProfile(load("profile"));
const START = p.start.default;
const offline = () => Promise.reject(new Error("network off"));
let db;

before(async () => {
  db = await openDb({ wasm: readFileSync(new URL("../../web/vendor/relate-wasm/relate_bg.wasm", import.meta.url)), graph, queries: {} });
});

test("Relate Cargo: 26 rows (16 test builds), none named, 27 supporting records, 25 alone", async () => {
  const r = await reach(db, p, START);
  const crates = new Map(graph.nodes.Crate.map((c) => [c.id, c]));
  assert.equal(r.rows.length, 26);
  assert.equal(r.rows.filter((x) => crates.get(x.key).tests).length, 16);
  assert.deepEqual(r.named, []);
  assert.equal(r.rows.filter((x) => x.kind === "named").length, 0);
  const keys = [];
  const visit = (n) => (keys.push(n.key), n.children.forEach(visit));
  noticeChain(r.rows, p).roots.forEach(visit);
  assert.deepEqual(keys.sort(), r.rows.map((x) => x.key).sort());
  const s = await supportingRecords(db, p, START);
  assert.equal(s.kept.length, 27);
  assert.deepEqual(s.byType, { REQUIRES: 1, DEPENDS_ON: 10, TESTS_WITH: 16 });
  assert.equal(s.alone, 25);
});

// Every carried relationship between two nodes the walk reaches, as D1's test_every_hop_holds_in_the_recorded_authority builds them.
async function edgesAmongReached() {
  const r = await reach(db, p, START);
  const reached = new Set([START, ...r.rows.flatMap((x) => x.via.flatMap((h) => [h.a, h.b]))]);
  const out = [];
  for (const c of p.carries) {
    for (const [g, [f, t]] of Object.entries(graph.schema.rels)) {
      if (g.split(">")[0] !== c.type || f !== c.from || t !== c.to) continue;
      for (const { a, b } of graph.rels[g]) if (reached.has(a) && reached.has(b)) out.push({ relKey: `${c.type}:${a}>${b}`, type: c.type, a, b });
    }
  }
  return out;
}

test("sourceCheck on Relate Cargo: all 38 relationships among reached nodes are in crates.io's lists or Relate's Cargo.toml", async () => {
  const hops = await edgesAmongReached();
  assert.equal(hops.length, 38);
  const s = await sourceCheck(p, hops, { fetchJson: offline, fetchText: offline, recorded, db });
  assert.deepEqual({ hops: s.hops, matched: s.matched, differs: s.differs, unanswered: s.unanswered, usedRecorded: s.usedRecorded },
    { hops: 38, matched: 38, differs: [], unanswered: 0, usedRecorded: true });
  assert.equal(s.recordedOn, recorded.recorded);
  // A dependency Relate's Cargo.toml does not declare: relate-bolt on relate-wasm.
  const madeUp = { relKey: "DEPENDS_ON:relate-bolt>relate-wasm", type: "DEPENDS_ON", a: "relate-bolt", b: "relate-wasm" };
  const m = await sourceCheck(p, [madeUp], { fetchJson: offline, fetchText: offline, recorded, db });
  assert.equal(m.matched, 0);
  assert.match(m.differs[0].url, /surfaces\/relate-bolt\/Cargo\.toml$/);
  assert.match(m.differs[0].said, /has no record with key relate-wasm\.$/);
  // The live path reads TOML text too.
  const live = await sourceCheck(p, hops, { fetchJson: async (u) => recorded.responses[u], fetchText: async (u) => recorded.responses[u], recorded: null, db });
  assert.equal(live.matched, 38);
  assert.equal(live.usedRecorded, false);
});

test("readToml: Cargo.toml tables, quoted target names, [dependencies.x] headers, dotted keys", () => {
  const t = readToml([
    "[package]", 'name = "x"', "", "[dependencies]", 'serde = { version = "1" }', "tokio.workspace = true", '"quoted-name" = "2"',
    "features = [", '  "derive",', "]", "", "[dependencies.rustls]", 'version = "0.23"', "",
    "[target.'cfg(target_arch = \"wasm32\")'.dependencies]", 'getrandom = "0.2"', "# comment = 1", "",
    '[target."cfg(unix)".dev-dependencies] # trailing', "libc = '0.2'", "[[bin]]", 'name = "tool"',
  ].join("\n"));
  assert.deepEqual(Object.keys(t.dependencies).sort(), ["features", "quoted-name", "rustls", "serde", "tokio"]);
  assert.deepEqual(Object.keys(t.target), ['cfg(target_arch = "wasm32")', "cfg(unix)"]);
  assert.deepEqual(Object.keys(t.target["cfg(unix)"]["dev-dependencies"]), ["libc"]);
  assert.deepEqual(Object.keys(t.package), ["name"]);
});

test("readToml on the 22 recorded Cargo.toml files: 281 distinct keys under the six dependency tables, as Python's tomllib reads them", () => {
  const paths = ["dependencies", "build-dependencies", "dev-dependencies", "target.*.dependencies", "target.*.build-dependencies", "target.*.dev-dependencies"];
  const dig = (x, s) => (!s.length ? [x] : s[0] === "*" ? Object.values(x ?? {}).flatMap((v) => dig(v, s.slice(1))) : x?.[s[0]] ? dig(x[s[0]], s.slice(1)) : []);
  let files = 0, keys = 0;
  for (const [u, body] of Object.entries(recorded.responses)) {
    if (!u.endsWith("/Cargo.toml")) continue;
    files++;
    const t = readToml(body);
    for (const path of paths) keys += new Set(dig(t, path.split(".")).flatMap((x) => Object.keys(x))).size;
  }
  assert.equal(files, 22);
  assert.equal(keys, 281); // tomllib over the same bodies and tables, Dec 3
});

// The plain method with no Relate: walk graph.json into each node along the carries (all go "in"), leaving out
// what snapshots.json says does not hold at date i.
function plainList(i) {
  const holds = (m, k) => !(k in m) || m[k].includes(i);
  if (!holds(snapshots.nodes, START)) return [];
  const into = new Map();
  for (const c of p.carries) {
    for (const [g, [f, t]] of Object.entries(graph.schema.rels)) {
      if (g.split(">")[0] !== c.type || f !== c.from || t !== c.to) continue;
      for (const { a, b } of graph.rels[g]) {
        if (holds(snapshots.rels, `${c.type}:${a}>${b}`) && holds(snapshots.nodes, a)) (into.get(b) ?? into.set(b, []).get(b)).push(a);
      }
    }
  }
  const seen = new Set([START]), queue = [START];
  while (queue.length) for (const x of into.get(queue.shift()) ?? []) if (!seen.has(x)) seen.add(x), queue.push(x);
  const crates = new Set(graph.nodes.Crate.map((c) => c.id));
  return [...seen].filter((k) => crates.has(k)).sort();
}

test("pastRecords on Relate Cargo: each of the 58 snapshots gives the plain walk's list; 26 rows at cfb62150, none at the fix", async () => {
  const r = await pastRecords(db, p, START, snapshots);
  assert.equal(r.dates.length, 58);
  for (const [i, rows] of r.lists.entries()) assert.deepEqual(rows.map((x) => x.key).sort(), plainList(i), r.dates[i]);
  const g = snapshots.commits.indexOf(about.graph.commit);
  const fix = snapshots.commits.indexOf(about.fix.commit);
  assert.equal(fix, g + 1);
  const crates = new Map(graph.nodes.Crate.map((c) => [c.id, c.crate]));
  assert.equal(r.lists[g].length, 26);
  assert.equal(new Set(r.lists[g].map((x) => crates.get(x.key))).size, 22);
  assert.equal(r.lists[fix].length, 0);
  console.log(`# past records: ${r.lists.map((l, i) => `${r.dates[i].slice(0, 10)} ${l.length}`).join(", ")}`);
});
