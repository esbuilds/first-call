// tools/neo4j/barrier.mjs: the one-line planner note for Neo4j, checked without Neo4j. The barrier goes before each
// shortest-path MATCH line and nowhere else, adding it twice changes nothing, and every statement in the parity
// table gives the same rows on relate-wasm with it as without it. docs/neo4j.md's wasm column is checked here too.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { addBarrier, BARRIER } from "../../tools/neo4j/barrier.mjs";
import { parityCases, canon } from "../../tools/neo4j/cases.mjs";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");
const queries = JSON.parse(read("agent/queries.json"));
const ids = JSON.parse(read("web/data/claims.json")).ids;
const STEP = /^(MATCH p = ALL SHORTEST|MATCH ANY SHORTEST)/;
let db, cases;

before(async () => {
  db = await openDb({ wasm: readFileSync(new URL("../../web/vendor/relate-wasm/relate_bg.wasm", import.meta.url)),
    graph: JSON.parse(read("web/data/graph.json")), queries });
  cases = await parityCases(db, queries, ids);
});

test("addBarrier: one line before each shortest-path MATCH line, nothing else changed", () => {
  let steps = 0;
  for (const [name, q] of Object.entries(queries)) {
    const lines = q.split("\n"), out = addBarrier(q).split("\n");
    const n = lines.filter((l) => STEP.test(l)).length;
    steps += n;
    assert.equal(out.length, lines.length + n, name);
    assert.deepEqual(out.filter((l) => l !== BARRIER), lines, name);
    out.forEach((l, i) => { if (l === BARRIER) assert.match(out[i + 1], STEP, name); });
  }
  assert.equal(steps, 20); // 17 statements (call_list_one_before and call_list_sources since 2026-12-08), then trace_next and trace_down (their EXISTS lines are left alone), then watch_lists
  assert.equal(addBarrier("MATCH (a)\n  MATCH ANY SHORTEST (a)-->(b)\nRETURN b"), "MATCH (a)\n  MATCH ANY SHORTEST (a)-->(b)\nRETURN b");
});

test("addBarrier is idempotent", () => {
  for (const q of Object.values(queries)) assert.equal(addBarrier(addBarrier(q)), addBarrier(q));
});

test("all 29 parity statements give identical rows on relate-wasm with the barrier", async () => {
  assert.equal(cases.length, 29);
  for (const [name, q, p] of cases) {
    const a = (await db.query(q, p)).rows, b = (await db.query(addBarrier(q), p)).rows;
    assert.equal(canon(b), canon(a), name);
  }
});

test("docs/neo4j.md's relate-wasm column is what relate-wasm returns", async () => {
  const doc = read("docs/neo4j.md");
  const table = doc.split("<!-- parity:start -->")[1].split("<!-- parity:end -->")[0];
  const rows = Object.fromEntries(table.split("\n").filter((l) => l.startsWith("| `"))
    .map((l) => l.split("|").map((c) => c.trim())).map((c) => [c[1].replace(/`/g, ""), c[2]]));
  for (const [name, q, p] of cases) assert.equal(rows[name], String((await db.query(q, p)).rows.length), name);
});
