import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { loadProfile } from "../../web/profile.js";
import { reach, removeOne, supportingRecords, noticeChain, sharedKey } from "../../web/engine.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));

// A graph with no water in it: one advisory, six packages, a dependency cycle core -> cli -> http -> core,
// and a dev dependency (docs on core) in a type the profile does not carry.
const dep = (a, b) => ({ a, b, p: { dev: false } });
const toy = {
  version: 1,
  schema: { nodes: { Advisory: "id", Package: "name" },
    rels: { AFFECTS: ["Advisory", "Package"], DEPENDS_ON: ["Package", "Package"], DEV_DEPENDS_ON: ["Package", "Package"] } },
  counts: {},
  load: {
    indexes: ["CREATE INDEX adv IF NOT EXISTS FOR (n:Advisory) ON (n.id)", "CREATE INDEX pkg IF NOT EXISTS FOR (n:Package) ON (n.name)"],
    nodes: { Advisory: "UNWIND $rows AS r CREATE (n:Advisory) SET n = r", Package: "UNWIND $rows AS r CREATE (n:Package) SET n = r" },
    rels: {
      AFFECTS: "UNWIND $rows AS r MATCH (a:Advisory {id: r.a}) MATCH (b:Package {name: r.b}) CREATE (a)-[x:AFFECTS]->(b)",
      DEPENDS_ON: "UNWIND $rows AS r MATCH (a:Package {name: r.a}) MATCH (b:Package {name: r.b}) CREATE (a)-[x:DEPENDS_ON]->(b) SET x = r.p",
      DEV_DEPENDS_ON: "UNWIND $rows AS r MATCH (a:Package {name: r.a}) MATCH (b:Package {name: r.b}) CREATE (a)-[x:DEV_DEPENDS_ON]->(b)",
    },
  },
  nodes: {
    Advisory: [{ id: "ADV-1", title: "toy" }],
    Package: ["core", "http", "cli", "web", "docs", "other"].map((name, i) => ({ name, downloads: 100 - i })),
  },
  rels: {
    AFFECTS: [{ a: "ADV-1", b: "core" }],
    DEPENDS_ON: [dep("http", "core"), dep("cli", "http"), dep("web", "http"), dep("web", "core"), dep("core", "cli"), dep("other", "docs")],
    DEV_DEPENDS_ON: [{ a: "docs", b: "core" }],
  },
};
const toyProfile = {
  profile: 1,
  title: "toy advisories",
  nodes: { Advisory: { key: "id", name: "title" }, Package: { key: "name", name: "name", weight: "downloads" } },
  start: { label: "Advisory", default: "ADV-1" },
  target: "Package",
  carries: [
    { type: "AFFECTS", from: "Advisory", to: "Package", along: "out" },
    { type: "DEPENDS_ON", from: "Package", to: "Package", along: "in", max: 5, where: "NOT r.dev", removable: true },
  ],
};
let db;

before(async () => {
  db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: toy, queries: {} });
});

test("toy: the walk ends on a cycle, each package once at its shallowest depth", async () => {
  const r = await reach(db, loadProfile(toyProfile), "ADV-1");
  assert.equal(r.named, null);
  assert.deepEqual(r.rows.map((x) => [x.key, x.depth, x.kind]).sort(), [
    ["cli", 2, "reached"], ["core", 0, "named"], ["http", 1, "reached"], ["web", 1, "reached"],
  ]);
  assert.equal(r.rows.filter((x) => x.kind === "named").length, 1);
  assert.equal(r.rows.length, 4);
  const web = r.rows.find((x) => x.key === "web");
  assert.deepEqual(web.via.map((h) => h.relKey), ["AFFECTS:ADV-1>core", "DEPENDS_ON:web>core"]);
  assert.equal(web.weight, 97);
});

test("toy: max caps the carried hops along one path", async () => {
  const p = loadProfile({ ...toyProfile, carries: [toyProfile.carries[0], { ...toyProfile.carries[1], max: 1 }] });
  const r = await reach(db, p, "ADV-1");
  assert.deepEqual(r.rows.map((x) => x.key).sort(), ["core", "http", "web"]);
});

test("toy: removeOne drops what rested on one relationship", async () => {
  const r = await removeOne(db, loadProfile(toyProfile), "ADV-1", "DEPENDS_ON:http>core");
  assert.deepEqual(r.after.map((x) => x.key).sort(), ["core", "web"]);
  assert.deepEqual(r.lost.map((x) => x.key).sort(), ["cli", "http"]);
  const r2 = await removeOne(db, loadProfile(toyProfile), "ADV-1", "DEPENDS_ON:cli>http");
  assert.deepEqual(r2.lost.map((x) => x.key), ["cli"]);
});

test("loadProfile refuses a bad profile with one line naming the field", () => {
  const bad = (patch, field) =>
    assert.throws(() => loadProfile({ ...toyProfile, ...patch }), (e) => e.message.includes(field) && !e.message.includes("\n"), field);
  const { target, ...noTarget } = toyProfile;
  assert.throws(() => loadProfile(noTarget), /target/);
  bad({ carries: [{ ...toyProfile.carries[0], along: "sideways" }] }, "along");
  bad({ start: { label: "Nope" } }, "start");
  bad({ carries: [{ ...toyProfile.carries[0], type: "X]-() DETACH DELETE n //" }] }, "type");
});

test("loadProfile refuses a where that would change the graph or hold a second statement", () => {
  const withWhere = (where) => ({ ...toyProfile, carries: [toyProfile.carries[0], { ...toyProfile.carries[1], where }] });
  assert.throws(() => loadProfile(withWhere("true RETURN 1; MATCH (n) DETACH DELETE n")), /would change the graph/);
  assert.throws(() => loadProfile(withWhere("true RETURN 1; MATCH (n) RETURN n")), /where/);
  for (const w of ["SET", "CREATE", "MERGE", "DELETE", "REMOVE"]) {
    for (const word of [w, w.toLowerCase()]) {
      assert.throws(() => loadProfile(withWhere(`true ${word} b.x = 1`)), /would change the graph/, word);
    }
  }
  // A keyword inside a string literal is only text.
  assert.doesNotThrow(() => loadProfile(withWhere("r.note <> 'SET'")));
});

test("reach refuses a write even when the profile skipped loadProfile, and nothing changes", async () => {
  const p = loadProfile(toyProfile);
  const raw = { ...p, carries: [p.carries[0], { ...p.carries[1], where: "true DETACH DELETE b" }] };
  await assert.rejects(reach(db, raw, "ADV-1"), /would change the graph/);
  assert.equal((await db.query("MATCH (n:Package) RETURN count(n) AS n")).rows[0].n, 6);
});

test("toy: supporting records keep 3 of 6 dependencies, 2 alone; the tree hangs cli under http", async () => {
  const p = loadProfile(toyProfile);
  const s = await supportingRecords(db, p, "ADV-1");
  assert.deepEqual(s.kept, ["DEPENDS_ON:http>core", "DEPENDS_ON:cli>http", "DEPENDS_ON:web>core"]);
  assert.deepEqual(s.byType, { DEPENDS_ON: 3 });
  assert.equal(s.alone, 2);
  const { roots } = noticeChain((await reach(db, p, "ADV-1")).rows, p);
  const shape = (n) => [n.key, n.children.map(shape)];
  assert.deepEqual(roots.map(shape), [["core", [["http", [["cli", []]]], ["web", []]]]]);
});

test("engine-worker: the same supporting records off the main thread, with progress", async () => {
  const msgs = [];
  globalThis.self = { postMessage: (m) => msgs.push(m) };
  await import("../../web/engine-worker.js");
  await self.onmessage({ data: { open: { wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: toy, profile: toyProfile } } });
  assert.deepEqual(msgs.shift(), { ready: true });
  await self.onmessage({ data: { records: { start: "ADV-1" } } });
  const done = msgs.pop();
  assert.equal(done.records.kept.length, 3);
  assert.equal(done.records.alone, 2);
  assert.ok(msgs.length > 0 && msgs.every((m) => m.progress && m.progress.done <= m.progress.total));
  await self.onmessage({ data: { records: { start: "NOPE" } } });
  assert.match(msgs.pop().error, /NOPE.*not found/);
});

// ---- Graphs that aren't ours (fable-2026-12-04b relate.md, R3): one test per failure found there.

/** A graph.json of one node label N (key id) and the given relationships, each type N to N. */
function small(label, ids, rels) {
  const types = [...new Set(rels.map(([t]) => t))];
  return {
    version: 1, counts: {},
    schema: { nodes: { [label]: "id" }, rels: Object.fromEntries(types.map((t) => [t, [label, label]])) },
    load: {
      indexes: [`CREATE INDEX ${label.toLowerCase()}_id IF NOT EXISTS FOR (n:${label}) ON (n.id)`],
      nodes: { [label]: `UNWIND $rows AS r CREATE (n:${label}) SET n = r` },
      rels: Object.fromEntries(types.map((t) => [t, `UNWIND $rows AS r MATCH (a:${label} {id: r.a}) MATCH (b:${label} {id: r.b}) CREATE (a)-[x:${t}]->(b)`])),
    },
    nodes: { [label]: ids.map((id) => ({ id, name: id })) },
    rels: Object.fromEntries(types.map((t) => [t, rels.filter(([x]) => x === t).map(([, a, b]) => ({ a, b }))])),
  };
}
const wasm = () => read("web/vendor/relate-wasm/relate_bg.wasm");

test("a type walked both ways: supporting records keep each relationship once, never more than the graph holds", async () => {
  // Movies in miniature: people ACTED_IN movies, walked out from a person and back in to the co-actors.
  const roles = [["keanu", "matrix"], ["carrie", "matrix"], ["laurence", "matrix"], ["keanu", "speed"], ["sandra", "speed"],
    ["sandra", "gravity"], ["george", "gravity"], ["carrie", "memento"], ["guy", "memento"]];
  const g = {
    version: 1, counts: {}, schema: { nodes: { Person: "id", Movie: "id" }, rels: { ACTED_IN: ["Person", "Movie"] } },
    load: {
      indexes: ["CREATE INDEX person_id IF NOT EXISTS FOR (n:Person) ON (n.id)", "CREATE INDEX movie_id IF NOT EXISTS FOR (n:Movie) ON (n.id)"],
      nodes: { Person: "UNWIND $rows AS r CREATE (n:Person) SET n = r", Movie: "UNWIND $rows AS r CREATE (n:Movie) SET n = r" },
      rels: { ACTED_IN: "UNWIND $rows AS r MATCH (a:Person {id: r.a}) MATCH (b:Movie {id: r.b}) CREATE (a)-[x:ACTED_IN]->(b)" },
    },
    nodes: { Person: [...new Set(roles.map(([p]) => p))].map((id) => ({ id })), Movie: [...new Set(roles.map(([, m]) => m))].map((id) => ({ id })) },
    rels: { ACTED_IN: roles.map(([a, b]) => ({ a, b })) },
  };
  const p = loadProfile({ profile: 1, title: "movies", nodes: { Person: { key: "id" }, Movie: { key: "id" } },
    start: { label: "Person", default: "keanu" }, target: "Person",
    carries: [{ type: "ACTED_IN", from: "Person", to: "Movie", along: "out", max: 5, removable: true },
      { type: "ACTED_IN", from: "Person", to: "Movie", along: "in", max: 5, removable: true }] });
  const mdb = await openDb({ wasm: wasm(), graph: g, queries: {} });
  const r = await reach(mdb, p, "keanu");
  assert.deepEqual(r.rows.map((x) => x.key).sort(), ["carrie", "george", "guy", "keanu", "laurence", "sandra"]);
  const s = await supportingRecords(mdb, p, "keanu");
  assert.equal(new Set(s.kept).size, s.kept.length, `a relationship kept twice: ${s.kept}`);
  assert.ok(s.kept.length <= roles.length && s.alone <= s.kept.length, `${s.kept.length} kept, ${s.alone} alone, of ${roles.length}`);
});

test("max goes by the best path: two carries with different caps give the same list in either order", async () => {
  // s-A->m and s-B->m, then m-A->t. A may be used once along a path, B five times: t is reached by s-B->m-A->t.
  const g = small("N", ["s", "m", "t"], [["A", "s", "m"], ["B", "s", "m"], ["A", "m", "t"]]);
  const ndb = await openDb({ wasm: wasm(), graph: g, queries: {} });
  const A = { type: "A", from: "N", to: "N", along: "out", max: 1 }, B = { type: "B", from: "N", to: "N", along: "out", max: 5 };
  const prof = (carries) => loadProfile({ profile: 1, title: "max", nodes: { N: { key: "id" } }, start: { label: "N", default: "s" }, target: "N", carries });
  const ab = (await reach(ndb, prof([A, B]), "s")).rows.map((x) => [x.key, x.depth]);
  const ba = (await reach(ndb, prof([B, A]), "s")).rows.map((x) => [x.key, x.depth]);
  assert.deepEqual(ab, [["s", 0], ["m", 1], ["t", 2]]);
  assert.deepEqual(ba, ab);
});

test("a node with 200,000 neighbours: reach and removeOne finish without overflowing the call stack", async () => {
  const leaves = Array.from({ length: 200000 }, (_, i) => `n${i}`);
  const g = small("N", ["hub", ...leaves], leaves.map((x) => ["LINK", "hub", x]));
  const sdb = await openDb({ wasm: wasm(), graph: g, queries: {} });
  const p = loadProfile({ profile: 1, title: "star", nodes: { N: { key: "id" } }, start: { label: "N", default: "hub" }, target: "N",
    carries: [{ type: "LINK", from: "N", to: "N", along: "out" }] });
  const r = await reach(sdb, p, "hub");
  assert.equal(r.rows.length, 200001);
  const rm = await removeOne(sdb, p, "hub", "LINK:hub>n7");
  assert.deepEqual(rm.lost.map((x) => x.key), ["n7"]);
});

test("a key two nodes share is refused with one line naming it; the four examples' keys are unique", () => {
  const g = small("T", ["a", "b", "dup", "dup", "far"], []);
  const p = loadProfile({ profile: 1, title: "dup", nodes: { T: { key: "id" } }, start: { label: "T", default: "a" }, target: "T",
    carries: [{ type: "R", from: "T", to: "T", along: "out" }] });
  assert.equal(sharedKey(g, p), "T.id isn't unique: 2 nodes share 'dup'. The tools need one node per key.");
  assert.equal(sharedKey(small("T", ["a", "b"], []), p), null);
  for (const k of ["nc-water", "relate-cargo", "neo4j-npm", "fda-predicates"]) {
    const graph = JSON.parse(read(k === "nc-water" ? "web/data/graph.json" : `web/data/examples/${k}/graph.json`));
    assert.equal(sharedKey(graph, loadProfile(JSON.parse(read(`web/data/examples/${k}/profile.json`)))), null, k);
  }
});
