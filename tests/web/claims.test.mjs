// "Check every number": the panel's list, run in Node against relate-wasm, must match the values tools/claims.py
// read from the store. Fails when graph.json changed since claims.json was written (rerun the tool).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { openDb } from "../../web/db.js";
import { CLAIMS, runClaims } from "../../web/claims.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const file = JSON.parse(read("web/data/claims.json"));
const graph = JSON.parse(read("web/data/graph.json"));

test("claims.json is current: written from this graph.json (rerun .venv/bin/python -m tools.claims if not)", () => {
  assert.equal(file.graph_sha256, createHash("sha256").update(read("web/data/graph.json")).digest("hex"));
  assert.deepEqual(Object.keys(file.expect).sort(), CLAIMS.map((c) => c.key).sort());
});

test("every claim rerun in relate-wasm matches claims.json, the plain walk included", async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries: JSON.parse(read("web/data/queries.json")) });
  const lines = await runClaims({ db, graph, sweep: JSON.parse(read("web/data/sweep.json")) }, file);
  const run = lines.filter((l) => !l.cli);
  assert.equal(run.length, 11); // wave 13: listed_numbers (J7 step 5) is the 11th run in the tab
  for (const l of run) assert.ok(l.ok, `${l.key} differs: got ${JSON.stringify(l.got)}, want ${JSON.stringify(file.expect[l.key])}`);
  assert.deepEqual(lines.filter((l) => l.cli).map((l) => l.key), ["zones"]);
  // A hand-edited expected value shows "differs".
  const edited = structuredClone(file);
  edited.expect.river_only += 1;
  const [first, second] = await runClaims({ db, graph, sweep: { outfalls: [] } }, edited);
  assert.equal(first.ok, true);
  assert.equal(second.ok, false);
});
