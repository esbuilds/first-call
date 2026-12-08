import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { initSync, RelateDb } from "@relate/relate-wasm";

const require = createRequire(import.meta.url);
const wasmPath = require.resolve("@relate/relate-wasm/relate_bg.wasm");
initSync({ module: readFileSync(wasmPath) });

const run = (db, q, params = null) => {
  const r = JSON.parse(db.execute(q, params === null ? null : JSON.stringify(params)));
  assert.equal(r.error, null, `query error: ${JSON.stringify(r.error)}`);
  return r;
};

function chain(n) {
  const db = new RelateDb();
  run(db, "UNWIND range(1, $n) AS i CREATE (:Seg {id: i})", { n });
  run(db, "MATCH (a:Seg), (b:Seg) WHERE b.id = a.id + 1 CREATE (a)-[:FLOWS_TO]->(b)");
  return db;
}

test("300-node chain: quantified path anchored at both ends has 299 relationships", () => {
  const db = chain(300);
  const r = run(
    db,
    "MATCH p = (:Seg {id: 1}) ((a:Seg)-[:FLOWS_TO]->(b:Seg)){1,300} (:Seg {id: 300}) RETURN length(p) AS n",
  );
  assert.deepEqual(r.rows, [{ n: 299 }]);
});

test("300-node chain: longest quantified path from the first node is 299", () => {
  const db = chain(300);
  const r = run(
    db,
    "MATCH p = (:Seg {id: 1}) ((a:Seg)-[:FLOWS_TO]->(b:Seg)){1,300} RETURN length(p) AS n ORDER BY n DESC LIMIT 1",
  );
  assert.deepEqual(r.rows, [{ n: 299 }]);
});

test("params travel as a JSON string", () => {
  const db = chain(10);
  const r = run(db, "MATCH (s:Seg {id: $x}) RETURN s.id AS id", { x: 5 });
  assert.deepEqual(r.rows, [{ id: 5 }]);
});

// Plan strip (Card 4): db.query(..., { profile: true }) runs PROFILE and returns the engine's plan tree.
// The schema string and the operator names are relate-wasm's own; a wasm bump that changes them fails here.
test("PROFILE call_list_one for Asheboro: 77 rows and a relate.plan/v1 tree, ProduceResults down to a NodeIndexSeek on Outfall(id)", async () => {
  const { openDb } = await import("../../web/db.js");
  const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
  const db = await openDb({ wasm: readFileSync(wasmPath), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });
  const params = { start_id: "NC0026123001", include_emergency: false, max_sales: 3 };
  const plain = await db.query(db.queries.call_list_one, params);
  assert.equal(plain.rows.length, 77);
  assert.equal(plain.plan, undefined, "a plain query carries no plan");
  // graph.json's load makes each of the nine node keys a uniqueness constraint (pipeline/build_store.py), here as in the store
  assert.deepEqual((await db.query("SHOW CONSTRAINTS", {})).rows.map((c) => `${c.labelsOrTypes[0]}.${c.properties[0]}`).sort(),
    Object.entries(JSON.parse(read("web/data/graph.json")).schema.nodes).map(([l, k]) => `${l}.${k}`).sort());
  const r =await db.query(db.queries.call_list_one, params, { profile: true });
  assert.equal(r.rows.length, 77);
  assert.equal(r.plan.schema, "relate.plan/v1");
  assert.equal(r.plan.profiled, true);
  assert.equal(r.plan.root.operator, "ProduceResults");
  const ops = [];
  const walk = (n) => { ops.push(n); (n.children ?? []).forEach(walk); };
  walk(r.plan.root);
  // relate-wasm 1.5.0 (wave 6 A): 16 operators, was 14 on 1.1.0; 17 since 2026-12-08, when the intake match started
  // from Intake (call_list_one_before keeps 16, tests/web/remedy.test.mjs). The seek on Outfall(id) is fused with its
  // first expand into one counted operator, and its two steps are listed under it with actual: null.
  assert.equal(ops.length, 17);
  const counted = ops.filter((n) => n.actual), folded = ops.filter((n) => !n.actual);
  assert.deepEqual(folded.map((n) => n.operator), ["NodeIndexSeek", "Expand"]);
  const seek = counted.filter((n) => n.operator === "NodeIndexSeek");
  assert.equal(seek.length, 1);
  assert.match(seek[0].details, /Outfall\(id\)/);
  assert.ok(counted.every((n) => Number.isFinite(n.actual.rows) && Number.isFinite(n.actual.db_hits) && Number.isFinite(n.actual.time_ms)));
  // The same option works for the row check and the upstream walk.
  for (const [name, p, rows] of [["reach_check_row", { ...params, pwsid: "NC0410020" }, 1], ["upstream_of", { pwsid: "NC0410020", include_emergency: false }, 609]]) {
    const q = await db.query(db.queries[name], p, { profile: true });
    assert.equal(q.rows.length, rows, name);
    assert.equal(q.plan.root.operator, "ProduceResults", name);
  }
});
