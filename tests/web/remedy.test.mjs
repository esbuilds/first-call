// The plan's own remedy (web/remedy.js, wave 12 D3; before and after since 2026-12-08): call_list_one as it shipped until
// Dec 8 (call_list_one_before) flags an Estimation miss; call_list_one now, with its intake match started from Intake and
// the sale filter inline, gives the same 77 rows, row for row, with fewer db hits and no warning, through the Edit
// view's own guarded run.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { openDb } from "../../web/db.js";
import { pinOffset, riverSegments } from "../../web/calllist.js";
import { buildSegIndex, snapPin } from "../../web/snap.js";
import { beforeOf, planTotals, REMEDY_PARAMS, remedyHtml, remedyRuns, remedyText } from "../../web/remedy.js";

const require = createRequire(import.meta.url);
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
// call_list_one's rows on the before's columns: own_source, the last column, was added after Dec 8. Every other value must match.
const old = (rows) => rows.map(({ own_source, ...r }) => r);
const db = await openDb({ wasm: readFileSync(require.resolve("@relate/relate-wasm/relate_bg.wasm")), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });

test("the before remedy.js rebuilds from call_list_one is call_list_one_before, byte for byte, and runs first", () => {
  assert.equal(beforeOf(db.queries.call_list_one), db.queries.call_list_one_before);
  const text = remedyText(db.queries.call_list_one);
  assert.ok(text.endsWith(db.queries.call_list_one));
  assert.deepEqual(remedyRuns(db.queries.call_list_one, text).map((r) => r.cypher), [db.queries.call_list_one_before, text]);
});

test("the remedy: the before's Estimation miss, then call_list_one with the same 77 rows, fewer db hits and node reads, under the 10x line", async () => {
  const [first, second] = remedyRuns(db.queries.call_list_one, remedyText(db.queries.call_list_one));
  const orig = await db.editRun(first.cypher, first.params, { profile: true });
  const rem = await db.editRun(second.cypher, second.params, { profile: true });
  assert.ok(orig.ok && rem.ok, orig.error ?? rem.error);
  assert.equal(orig.rows.length, 77);
  assert.deepEqual(old(rem.rows), orig.rows);
  assert.ok(rem.rows.every((r) => typeof r.own_source === "boolean"), "every Asheboro row carries own_source");
  const a = planTotals(orig.plan), b = planTotals(rem.plan);
  // Pinned for the committed graph on relate-wasm 1.6.0. The before has 16 operators (the number the v8.5 video and the
  // 1.6.0 gallery's Plan image show); call_list_one has 17, one more Expand because the intake match is two hops from Intake.
  assert.equal(a.operators, 16, "call_list_one_before: 16 operators");
  assert.equal(b.operators, 17, "call_list_one: 17 operators");
  assert.equal(a.dbHits, 1360);
  assert.equal(b.dbHits, 601);
  // The sale filter checked during the walk: the sales expand reads 158 db hits where the post-filter read 578.
  assert.deepEqual([a.salesHits, b.salesHits], [578, 158]);
  assert.deepEqual(a.warnings.map((w) => w.title), ["Estimation miss"]);
  assert.match(a.warnings[0].remedy, /reorder the join/);
  assert.deepEqual(b.warnings, []);
  // The node reads that moved: 370 from the cheapest start at the Intake, against 185 Intake + 31 Utility.
  assert.deepEqual(a.intake.map((x) => x.reads), [370]);
  assert.deepEqual(b.intake.map((x) => x.reads).sort((x, y) => x - y), [31, 185]);
  // No warning because the reordered estimate is under ten times the rows, not because the engine proposed this plan.
  const est = b.intake.find((x) => x.estimated != null);
  assert.deepEqual([est.estimated, est.rows], [185, 31]);
  const html = remedyHtml(orig, rem);
  assert.match(html, /Before \(call_list_one until Dec 8\)<\/b>: 16 operators · 77 rows · 1,360 db hits/);
  assert.match(html, /call_list_one now<\/b>: 17 operators · 77 rows · 601 db hits/);
  assert.match(html, /Same 77 rows, row for row/);
  assert.match(html, /reorder the join/);
  assert.match(html, /remedy text for an Estimation miss/);
  assert.match(html, /370 node reads/);
  assert.match(html, /216 node reads \((31 \+ 185|185 \+ 31)\)/);
  assert.match(html, /estimated at 185 rows and gets 31, under the 10x line/);
});

test("call_list_one(_seg) and the before give the same rows in the same order: the README's starts and pins, emergency sales, every depth", async () => {
  const rivers = riverSegments(JSON.parse(read("web/data/rivers.geojson"))), idx = buildSegIndex(JSON.parse(read("web/data/rivers.geojson")));
  const settings = [[false, 3], [true, 3], [false, 0], [false, 1], [false, 2]];
  let compared = 0;
  for (const id of ["NC0026123001", "NC0003573002", "NC0024881001"]) for (const [e, m] of settings) {
    const p = { start_id: id, include_emergency: e, max_sales: m };
    assert.deepEqual(old((await db.query(db.queries.call_list_one, p)).rows), (await db.query(db.queries.call_list_one_before, p)).rows, JSON.stringify(p));
    compared++;
  }
  // Lillington, the Greensboro diesel pin and the Coats overflow pin (tests/web/pages.test.mjs); the seg form's before is rebuilt the same way
  const segBefore = beforeOf(db.queries.call_list_one_seg);
  assert.ok(segBefore && segBefore !== db.queries.call_list_one_seg);
  for (const [lat, lon] of [[35.405, -78.81], [36.08587, -79.79704], [35.40662, -78.68063]]) for (const [e, m] of settings) {
    const hit = snapPin(lat, lon, idx);
    const p = { start_id: `pin:${hit.comid}`, seg_id: hit.segId, include_emergency: e, max_sales: m, ...pinOffset(rivers.get(hit.segId), hit.comid) };
    const now = (await db.query(db.queries.call_list_one_seg, p)).rows;
    assert.ok(now.length > 0 || m === 0, JSON.stringify(p));
    assert.deepEqual(old(now), (await db.query(segBefore, p)).rows, JSON.stringify(p));
    compared++;
  }
  assert.equal(compared, 30);
});

test("remedyText refuses a statement without the two edits", () => {
  assert.equal(remedyText("MATCH (n) RETURN n"), null);
  assert.equal(remedyText(undefined), null);
  assert.equal(remedyText(db.queries.call_list_one_before), null);
});

test("call_list_sources: of Asheboro's 67 buyers, 61 buy all their water and 6 also have their own source, the rows' own_source counted", async () => {
  const [split] = (await db.query(db.queries.call_list_sources, REMEDY_PARAMS)).rows;
  assert.deepEqual(split, { buyers: 67, buys_all: 61, own_source: 6, unknown: 0 });
  const buyers = (await db.query(db.queries.call_list_one, REMEDY_PARAMS)).rows.filter((r) => r.kind === "buyer");
  assert.deepEqual([buyers.length, buyers.filter((r) => r.own_source === false).length, buyers.filter((r) => r.own_source).length], [67, 61, 6]);
  // Johnston Co-West and Smithfield take their primary source from the Neuse (SW); the other four buy most of it (SWP) and run permanent wells
  assert.deepEqual(buyers.filter((r) => r.own_source).map((r) => r.pwsid).sort(), ["NC0309527", "NC0351010", "NC0351070", "NC0363108", "NC0410130", "NC0465020"]);
});
