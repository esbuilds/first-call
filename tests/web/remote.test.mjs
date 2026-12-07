// web/remote.js: a Neo4j as a db for the engine (openRemote) and copied into the tab (copyIn).
// The first four tests need nothing. The rest need a Neo4j with the store pushed (tools/neo4j/push.sh):
//   FIRST_CALL_NEO4J_ENV=<push.sh's env file> npm test
// and are skipped, saying so, without it. NEO4J_BOLT_URI in the env file, else bolt://127.0.0.1:7687.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb, writeOperators } from "../../web/db.js";
import { loadProfile } from "../../web/profile.js";
import { reach, supportingRecords } from "../../web/engine.js";
import { checkUri, planTree, openRemote, copyIn, HTTPS_ONLY, driverConfig, notLetIn, unreachable, UNREACHABLE } from "../../web/remote.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");
const nc = loadProfile(JSON.parse(read("web/data/examples/nc-water/profile.json")));
const ASHEBORO = "NC0026123001";

test("checkUri: encrypted addresses anywhere, plain ones only to this machine from an https page", () => {
  for (const ok of ["neo4j+s://abcd1234.databases.neo4j.io", "bolt+s://db.example.com:7687", "bolt://localhost:7687",
    "neo4j://127.0.0.1:7687", "bolt://[::1]:7687", " NEO4J+S://abcd.databases.neo4j.io "]) assert.doesNotThrow(() => checkUri(ok, "https:"), ok);
  for (const bad of ["bolt://db.example.com:7687", "neo4j://10.0.0.5", "bolt://localhost.example.com"])
    assert.throws(() => checkUri(bad, "https:"), { message: HTTPS_ONLY }, bad);
  assert.doesNotThrow(() => checkUri("bolt://db.example.com:7687", "http:")); // a page served from this machine
  for (const bad of ["http://localhost:7474", "https://abcd.databases.neo4j.io", "localhost:7687", ""])
    assert.throws(() => checkUri(bad, "https:"), /starts neo4j\+s:\/\//, bad);
});

test("driverConfig: a plain address is told encrypted: false, so an https page opens ws:// to relate serve, not wss://", () => {
  assert.deepEqual(checkUri("bolt://localhost:7687", "https:"), { host: "localhost", encrypted: false });
  assert.deepEqual(driverConfig("bolt://localhost:7687", "https:"), { disableLosslessIntegers: true, encrypted: false });
  assert.deepEqual(driverConfig("neo4j://127.0.0.1:7687", "http:"), { disableLosslessIntegers: true, encrypted: false });
  // An encrypted address keeps the driver's own choice; neo4j-driver refuses an encrypted setting beside +s.
  assert.deepEqual(driverConfig("neo4j+s://abcd.databases.neo4j.io", "https:"), { disableLosslessIntegers: true });
});

test("a web page relate serve didn't let in gets a line naming --ws-allow-origin and the page's origin", () => {
  const line = notLetIn("https://esbuilds.github.io");
  assert.match(line, /--ws-allow-origin https:\/\/esbuilds\.github\.io /);
  assert.ok(!/[\u2014\u2013]/.test(line + UNREACHABLE));
  // This machine's server from a hosted page names the flag; from this machine's own page, or a server elsewhere, it doesn't.
  assert.equal(unreachable("localhost", "https://esbuilds.github.io"), line);
  assert.equal(unreachable("127.0.0.1", "https://esbuilds.github.io"), line);
  for (const origin of ["http://127.0.0.1:8000", "http://localhost:9030", "http://[::1]:8000", undefined])
    assert.equal(unreachable("localhost", origin), UNREACHABLE, String(origin));
  assert.equal(unreachable("abcd.databases.neo4j.io", "https://esbuilds.github.io"), UNREACHABLE);
});

test("planTree: Neo4j's operator names become relate.plan/v1's, so the engine's write check reads them", () => {
  const plan = { operatorType: "ProduceResults@neo4j", children: [{ operatorType: "Create@neo4j",
    children: [{ operatorType: "NodeByLabelScan@neo4j" }] }] };
  assert.deepEqual(planTree(plan), { operator: "ProduceResults", children: [{ operator: "Create",
    children: [{ operator: "NodeByLabelScan", children: [] }] }] });
  assert.deepEqual(writeOperators({ root: planTree(plan) }), ["Create"]);
});

test("remote.js keeps credentials in memory: no storage, no logging, no address bar", () => {
  const src = read("web/remote.js");
  for (const word of ["localStorage", "sessionStorage", "indexedDB", "document.cookie", "console.", "history.", "location.href", "location.search"])
    assert.ok(!src.includes(word), word);
});

test("copyIn: the profile's part in graph.json's shape, and a plain refusal past the cap", async () => {
  const seen = [];
  const fake = { query: async (q) => {
    seen.push(q);
    if (q.includes("-[r:")) return { rows: q.includes(" SKIP 0 ") ? [{ a: "x", b: "y", p: { w: 1 } }] : [] };
    const label = /MATCH \(n:`(\w+)`\)/.exec(q)[1];
    return { rows: q.includes(" SKIP 0 ") ? [{ p: { [nc.nodes[label]?.key ?? "id"]: `${label}-1`, name: "n" } }] : [] };
  } };
  const g = await copyIn(fake, nc);
  assert.deepEqual(Object.keys(g.nodes).sort(), ["Intake", "Notice", "Outfall", "Seg", "Utility"]);
  assert.deepEqual(Object.keys(g.rels).sort(), ["ABOUT", "BUYS_FROM", "DISCHARGES_TO", "DRAWS_FROM", "FLOWS_TO", "NAMED", "OPERATES"]);
  assert.deepEqual(g.schema.rels.ABOUT, ["Notice", "Outfall"]);
  assert.deepEqual(g.schema.rels.NAMED, ["Notice", "Utility"]);
  assert.equal(g.counts.nodes, 5);
  assert.equal(g.counts.relationships, 7);
  assert.ok(seen.every((q) => /^MATCH /.test(q) && !/\b(CREATE|SET|DELETE|MERGE)\b/.test(q)), "copyIn only reads");

  const big = { query: async () => ({ rows: Array.from({ length: 10000 }, (_, i) => ({ p: { id: i, pad: "x".repeat(100) } })) }) };
  await assert.rejects(copyIn(big, nc, { capBytes: 5e6 }), /more than 5 MB, more than the tab will hold/);
});

// ---- Against a Neo4j with the store pushed.
const envPath = process.env.FIRST_CALL_NEO4J_ENV;
const env = envPath ? Object.fromEntries(readFileSync(envPath, "utf8").split("\n").filter((l) => /^\w+=/.test(l))
  .map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)])) : null;
const target = env && { uri: env.NEO4J_BOLT_URI ?? "bolt://127.0.0.1:7687", user: env.NEO4J_USERNAME,
  password: env.NEO4J_PASSWORD, database: env.NEO4J_DATABASE ?? "neo4j" };
let skip = envPath ? false : "no Neo4j: set FIRST_CALL_NEO4J_ENV to tools/neo4j/push.sh's env file, with the store pushed";
if (!skip) {
  try { await (await openRemote(target)).close(); } catch (err) { skip = `no Neo4j reachable at ${target.uri}: ${err.message.split("\n")[0]}`; }
}

test("reach over openRemote on Neo4j: Asheboro's 77, 10 named", { skip }, async () => {
  const db = await openRemote(target);
  try {
    const r = await reach(db, nc, ASHEBORO);
    assert.equal(r.rows.length, 77);
    assert.equal(r.named.length, 10);
  } finally { await db.close(); }
});

test("a write through openRemote is refused before it is sent", { skip }, async () => {
  const db = await openRemote(target);
  try {
    for (const w of ["CREATE (:Probe) RETURN 1", "MATCH (u:Utility) SET u.active = false RETURN count(u)",
      "MATCH (n:Probe) DETACH DELETE n", "EXPLAIN MERGE (:Probe {id: 1})", "MATCH (n) RETURN n; CREATE (:Probe)"])
      await assert.rejects(db.query(w), /^Error: Not sent: the statement has \w+, and this connection only reads\.$/, w);
    assert.equal((await db.query("MATCH (n:Probe) RETURN count(n) AS n")).rows[0].n, 0);
    const ex = await db.query("EXPLAIN MATCH (u:Utility {pwsid: $k}) RETURN u.name AS name", { k: "NC0410020" });
    assert.ok(ex.plan.root.operator === "ProduceResults" && writeOperators(ex.plan).length === 0);
  } finally { await db.close(); }
});

test("copyIn from Neo4j, then openDb and supportingRecords in the tab: 143", { skip }, async () => {
  const db = await openRemote(target);
  let graph;
  try { graph = await copyIn(db, nc); } finally { await db.close(); }
  assert.deepEqual(graph.counts, { nodes: 8964, relationships: 9935 });
  const local = await openDb({ wasm: readFileSync(new URL("../../web/vendor/relate-wasm/relate_bg.wasm", import.meta.url)), graph, queries: {} });
  const s = await supportingRecords(local, nc, ASHEBORO);
  assert.equal(s.kept.length, 143);
  assert.deepEqual(s.byType, { FLOWS_TO: 66, DRAWS_FROM: 10, BUYS_FROM: 67 });
});
