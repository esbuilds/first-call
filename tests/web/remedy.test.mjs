// The plan's own remedy (web/remedy.js, wave 12 D3): call_list_one with its intake match started from Intake gives the same
// 77 rows, row for row, with fewer db hits and no Estimation miss, through the Edit view's own guarded run. call_list_one stays as it is.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { openDb } from "../../web/db.js";
import { planTotals, REMEDY_PARAMS, remedyHtml, remedyText } from "../../web/remedy.js";

const require = createRequire(import.meta.url);
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const db = await openDb({ wasm: readFileSync(require.resolve("@relate/relate-wasm/relate_bg.wasm")), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });

test("the remedy: same 77 rows as call_list_one, fewer db hits and node reads, under the 10x line, and the engine's remedy text lists a reorder", async () => {
  const text = remedyText(db.queries.call_list_one);
  assert.ok(text, "call_list_one still has the intake match the remedy reorders");
  const orig = await db.editRun(db.queries.call_list_one, REMEDY_PARAMS, { profile: true });
  const rem = await db.editRun(text, REMEDY_PARAMS, { profile: true });
  assert.ok(orig.ok && rem.ok, orig.error ?? rem.error);
  assert.equal(orig.rows.length, 77);
  assert.deepEqual(rem.rows, orig.rows);
  const a = planTotals(orig.plan), b = planTotals(rem.plan);
  assert.equal(a.operators, 16, "call_list_one keeps its 16 operators");
  assert.ok(b.dbHits < a.dbHits, `${b.dbHits} db hits should be under ${a.dbHits}`);
  assert.ok(a.dbHits / b.dbHits > 5, `${a.dbHits} to ${b.dbHits}`);
  // Pinned for the committed graph on relate-wasm 1.5.0: the gallery and the video print these two numbers.
  assert.equal(a.dbHits, 7403);
  assert.equal(b.dbHits, 1036);
  assert.deepEqual(a.warnings.map((w) => w.title), ["Estimation miss"]);
  assert.match(a.warnings[0].remedy, /reorder the join/);
  assert.deepEqual(b.warnings, []);
  // The node reads that moved: 6,552 from the cheapest start at the Seg end, against 185 Intake + 31 Utility.
  assert.deepEqual(a.intake.map((x) => x.reads), [6552]);
  assert.deepEqual(b.intake.map((x) => x.reads).sort((x, y) => x - y), [31, 185]);
  // No warning because the reordered estimate is under ten times the rows, not because the engine proposed this plan.
  const est = b.intake.find((x) => x.estimated != null);
  assert.deepEqual([est.estimated, est.rows], [185, 31]);
  const html = remedyHtml(orig, rem);
  assert.match(html, /Same 77 rows, row for row/);
  assert.match(html, /reorder the join/);
  assert.match(html, /remedy text for an Estimation miss/);
  assert.match(html, /6,552 node reads/);
  assert.match(html, /216 node reads \((31 \+ 185|185 \+ 31)\)/);
  assert.match(html, /estimated at 185 rows and gets 31, under the 10x line/);
});

test("the remedy also matches call_list_one with emergency sales and from another start", async () => {
  const text = remedyText(db.queries.call_list_one);
  for (const p of [{ ...REMEDY_PARAMS, include_emergency: true }, { ...REMEDY_PARAMS, start_id: "NC0024881001" }]) {
    assert.deepEqual((await db.query(text, p)).rows, (await db.query(db.queries.call_list_one, p)).rows, JSON.stringify(p));
  }
});

test("remedyText refuses a statement without that intake match", () => {
  assert.equal(remedyText("MATCH (n) RETURN n"), null);
  assert.equal(remedyText(undefined), null);
});
