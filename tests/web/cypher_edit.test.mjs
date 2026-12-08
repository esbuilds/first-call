import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { initSync, RelateDb } from "@relate/relate-wasm";
import { openDb, keywordHit, scrubLiterals, writeOperators, procedureNames } from "../../web/db.js";

// The Edit view's guard, driven through web/db.js on the shipped graph. Every write form must be
// refused and leave the counts unchanged; a read runs; a syntax error comes back as an error.
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const WASM = read("web/vendor/relate-wasm/relate_bg.wasm");
let db;

before(async () => {
  db = await openDb({
    wasm: WASM,
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
});

// Counts that a write would move: every node, every relationship, Utility.active, and the intake flags.
async function snapshot() {
  const nodes = await db.query("MATCH (n) RETURN count(n) AS n");
  const rels = await db.query("MATCH ()-[r]->() RETURN count(r) AS n");
  const active = await db.query("MATCH (u:Utility) RETURN u.active AS a ORDER BY a");
  const closed = await db.query("MATCH (i:Intake) RETURN i.closed AS c ORDER BY c");
  return JSON.stringify([nodes.rows, rels.rows, active.rows, closed.rows]);
}

const WRITE_FORMS = [
  "CREATE (:Utility {pwsid: 'NC9999999', name: 'Probe', active: true})",
  "MERGE (:Utility {pwsid: 'NC9999998'})",
  "MATCH (u:Utility {pwsid: 'NC0410020'}) SET u.active = false RETURN u.name",
  "MATCH (u:Utility {pwsid: 'NC0410020'}) REMOVE u.active RETURN u.name",
  "MATCH (u:Utility {pwsid: 'NC0410020'}) DELETE u",
  "MATCH (u:Utility {pwsid: 'NC0410020'}) DETACH DELETE u",
  "UNWIND [1, 2] AS i CALL { WITH i CREATE (:Probe {i: i}) } IN TRANSACTIONS",
  "LOAD CSV FROM 'file:///nowhere.csv' AS row CREATE (:Probe {row: row})",
  "CREATE INDEX probe_idx FOR (u:Utility) ON (u.name)",
  "CREATE CONSTRAINT probe_c FOR (u:Utility) REQUIRE u.pwsid IS UNIQUE",
  "DROP INDEX probe_idx",
  "FOREACH (x IN [1] | CREATE (:Probe {x: x}))",
  "MATCH (i:Intake) WHERE i.closed = false SET i.closed = true RETURN i.id",
  "  create (:Probe)",
  "MATCH (u:Utility) WITH u CREATE (:Probe) RETURN u.pwsid",
];

test("a read runs and returns its rows", async () => {
  const r = await db.editRun("MATCH (u:Utility {pwsid: 'NC0410020'}) RETURN u.name", null);
  assert.equal(r.ok, true, r.error);
  assert.equal(r.rows.length, 1);
  assert.ok(r.columns.includes("u.name"));
  assert.equal(typeof r.ms, "number");
  assert.equal(r.plan, undefined, "no plan unless Plan is pressed");
});

test("the shown statement, unedited, runs with its params (the call list, 77 rows)", async () => {
  const q = JSON.parse(read("agent/queries.json")).call_list_one;
  const r = await db.editRun(q, { start_id: "NC0026123001", include_emergency: false, max_sales: 3 });
  assert.equal(r.ok, true, r.error);
  assert.equal(r.rows.length, 77);
});

test("params pass through: a read with $pwsid", async () => {
  const r = await db.editRun("MATCH (u:Utility {pwsid: $p}) RETURN u.pwsid AS p", { p: "NC0410020" });
  assert.deepEqual(r.rows, [{ p: "NC0410020" }]);
});

test("Plan on an edited read: PROFILE returns the engine's plan tree and the rows", async () => {
  const r = await db.editRun("MATCH (u:Utility {pwsid: 'NC0410020'}) RETURN u.name", null, { profile: true });
  assert.equal(r.ok, true, r.error);
  assert.ok(r.plan?.root?.operator, "a plan root");
  assert.deepEqual(writeOperators(r.plan), []);
});

test("every write form is refused and the counts do not move", async () => {
  const before = await snapshot();
  for (const form of WRITE_FORMS) {
    const r = await db.editRun(form, null);
    assert.equal(r.ok, false, `ran: ${form}`);
    assert.equal(r.refused, true, `not refused: ${form}`);
    assert.match(r.error, /^Not run: /, form);
    const p = await db.editRun(form, null, { profile: true });
    assert.equal(p.ok, false, `profiled: ${form}`);
    assert.equal(p.refused, true, form);
  }
  assert.equal(await snapshot(), before, "a refused write changed the graph");
});

test("the shown set_intake_closed statement is refused, with its params", async () => {
  const before = await snapshot();
  const q = JSON.parse(read("web/data/queries.json")).set_intake_closed;
  const r = await db.editRun(q, { pwsid: "NC0026123001", closed: true });
  assert.equal(r.ok, false);
  assert.equal(r.refused, true);
  assert.equal(await snapshot(), before);
});

test("a syntax error comes back as an error, and the tab can run the next statement", async () => {
  const r = await db.editRun("MATCH (u:Utility RETURN u", null);
  assert.equal(r.ok, false);
  assert.equal(r.refused, true, "EXPLAIN could not classify it");
  assert.match(r.error, /^Relate couldn't parse that: parse error: /);
  const after = await db.editRun("MATCH (u:Utility {pwsid: 'NC0410020'}) RETURN u.name", null);
  assert.equal(after.ok, true);
});

test("an engine parse error with no keyword is returned as text, never thrown", async () => {
  const r = await db.editRun("MATCH (u:Utility) RETURN u.name +", null);
  assert.equal(r.ok, false);
  assert.equal(r.refused, true);
  assert.ok(typeof r.error === "string" && r.error.length > 0);
});

test("two statements, a PROFILE prefix and an empty edit are refused, not run", async () => {
  for (const s of ["MATCH (u:Utility) RETURN 1; MATCH (u) RETURN 2", "PROFILE MATCH (u:Utility) RETURN u", "   "]) {
    const r = await db.editRun(s, null);
    assert.equal(r.ok, false, s);
    assert.equal(r.refused, true, s);
  }
});

test("a keyword inside a string literal is allowed", async () => {
  const r = await db.editRun("RETURN 'CREATE' AS x", null);
  assert.equal(r.ok, true, r.error);
  assert.deepEqual(r.rows, [{ x: "CREATE" }]);
});

test("layer 1 on its own: EXPLAIN names a write operator for every write form and executes nothing", () => {
  // The engine, not the keyword layer: a fresh relate-wasm instance, EXPLAIN only.
  initSync({ module: WASM });
  const raw = new RelateDb();
  raw.execute("CREATE (:Probe {a: 1})-[:R]->(:Probe {a: 2})", null);
  const counts = () => JSON.stringify(JSON.parse(raw.execute("MATCH (n) OPTIONAL MATCH ()-[r]->() RETURN count(DISTINCT n) AS n, count(r) AS r", null)).rows);
  const start = counts();
  for (const form of WRITE_FORMS) {
    const r = JSON.parse(raw.execute(`EXPLAIN ${form}`, null));
    assert.equal(r.error, null, `EXPLAIN rejected ${form}`);
    assert.notEqual(writeOperators(r.plan).length, 0, `no write operator in the plan for ${form}`);
  }
  assert.equal(counts(), start, "EXPLAIN executed a write");
});

test("the keyword layer ignores literals, backtick names and comments, and sees the word anywhere else", () => {
  assert.equal(keywordHit("MATCH (u) RETURN 'CREATE' AS x"), null);
  assert.equal(keywordHit("MATCH (u) RETURN \"DELETE\""), null);
  assert.equal(keywordHit("MATCH (u) RETURN 'it''s CREATE'"), null);
  assert.equal(keywordHit("MATCH (u) RETURN `SET` AS s"), null);
  assert.equal(keywordHit("MATCH (u) // DROP it\nRETURN u"), null);
  assert.equal(keywordHit("MATCH (u) /* MERGE */ RETURN u"), null);
  assert.equal(keywordHit("MATCH (u) RETURN u"), null);
  assert.equal(keywordHit("MATCH (u) SET u.x = 1"), "SET");
  assert.equal(keywordHit("match (u) return u, 'x' set u.y = 1"), "SET");
  assert.equal(keywordHit("MATCH (u) WHERE u.x = 'a\\'b' DELETE u"), "DELETE");
  assert.equal(keywordHit("CALL db.labels()"), "CALL");
  assert.equal(keywordHit("MATCH (u) RETURN u.created"), null, "created is not CREATE");
  assert.equal(keywordHit("MATCH (n) RETURN n.set"), null, "a property named set is not SET");
  assert.equal(keywordHit("RETURN {set: 1, create: 2}"), null, "a map key is not a clause");
  assert.equal(keywordHit("MATCH (n) SET n:Probe"), "SET");
  assert.ok(!scrubLiterals("RETURN 'CREATE'").includes("CREATE"));
});

test("writeOperators finds write operators at any depth and ignores read operators", () => {
  const plan = { root: { operator: "ProduceResults", children: [{ operator: "Projection", children: [{ operator: "DetachDelete", children: [] }] }] } };
  assert.deepEqual(writeOperators(plan), ["DetachDelete"]);
  assert.deepEqual(writeOperators({ root: { operator: "NodeByLabelScan", children: [] } }), []);
  assert.deepEqual(writeOperators(null), []);
});

test("read-only CALLs and catalog reads run on the in-memory copy (wave 11; wave 13 for SHOW and read procedures)", async () => {
  const before = await snapshot();
  for (const q of ["MATCH (u:Utility {pwsid: 'NC0410020'}) RETURN u.set AS s",
    "CALL db.index.fulltext.queryNodes('facility_name_ft', 'asheboro') YIELD node RETURN node.name",
    "CALL { MATCH (u:Utility {pwsid: 'NC0410020'}) RETURN u.name AS n } RETURN n",
    "CALL db.labels() YIELD label RETURN label", "CALL db.relationshipTypes()", "CALL db.propertyKeys()",
    "SHOW INDEXES", "SHOW CONSTRAINTS", "SHOW PROCEDURES", "SHOW INDEXES YIELD name RETURN name",
    "CALL `db.labels`()", "CALL `db` . labels() YIELD label RETURN label"]) {
    const r = await db.editRun(q, null);
    assert.equal(r.ok, true, `${q}: ${r.error}`);
  }
  // Cold judge 7: after a Stop the tab falls back here, and SHOW INDEXES was refused as "would change the graph".
  assert.equal((await db.editRun("SHOW INDEXES", null)).rows.length, 14);
  assert.equal(await snapshot(), before, "a read-only CALL changed the graph");
});

test("catalog writes and write procedures are still refused on the in-memory copy, and the counts do not move (wave 13)", async () => {
  const before = await snapshot();
  const labels = await db.query("CALL db.labels() YIELD label RETURN label ORDER BY label");
  for (const q of ["CREATE CONSTRAINT probe_c FOR (u:Utility) REQUIRE u.pwsid IS UNIQUE", "DROP INDEX utility_pwsid",
    "CREATE INDEX probe_idx FOR (u:Utility) ON (u.name)", "CALL db.createLabel('Probe')",
    "SHOW INDEXES YIELD name CALL db.createLabel('Probe') RETURN name",
    // relate-wasm 1.6.0 plans these compatibility procedures as a bare CallSubquery, so only the name gives them away.
    "MATCH (u:Utility {pwsid: 'NC0410020'}) CALL apoc.create.addLabels(u, ['Probe']) YIELD node RETURN node.name",
    "MATCH (u:Utility {pwsid: 'NC0410020'}) CALL db.create.setNodeVectorProperty(u, 'v', [1.0]) RETURN 1",
    // Backtick names (coordinator probe of 28ee396): the first two ran and wrote before the name parser read backticks.
    "CALL `db.createLabel`('Probe')",
    "MATCH (u:Utility) WITH u LIMIT 1 CALL `apoc.create.addLabels`(u, ['Probe']) YIELD node RETURN node",
    "CALL `db`.`createLabel`('Probe')"]) {
    const r = await db.editRun(q, null);
    assert.equal(r.ok, false, q);
    assert.equal(r.refused, true, `${q}: ${r.error}`);
  }
  assert.equal(await snapshot(), before);
  assert.deepEqual((await db.query("CALL db.labels() YIELD label RETURN label ORDER BY label")).rows, labels.rows);
  assert.equal((await db.query("MATCH (n:Probe) RETURN count(n) AS n")).rows[0].n, 0);
  assert.equal((await db.query("MATCH (u:Utility {pwsid: 'NC0410020'}) RETURN u.v AS v")).rows[0].v, null);
  assert.match((await db.editRun("CALL `db`.`createLabel`('Probe')", null)).error, /doesn't list db\.createLabel as a read procedure/);
});

test("procedureNames reads bare and backtick names, and skips strings and comments", () => {
  assert.deepEqual(procedureNames("CALL `db`.`createLabel`('x') CALL `a``b` . c() RETURN 'CALL db.x' // CALL db.y\n CALL { RETURN 1 }"), ["db.createLabel", "a`b.c"]);
  assert.deepEqual(procedureNames("CALL db.labels() YIELD label RETURN label"), ["db.labels"]);
});
