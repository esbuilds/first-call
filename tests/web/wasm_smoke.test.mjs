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
