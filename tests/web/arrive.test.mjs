// The route and the arrival line (wave 13 V7, docs/showpiece.md): every time, tag and total comes from the rows
// call_list_one returns. Nothing here types an hour or a total that the rows could supply.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callListOne, riverSegments, toFixedEven } from "../../web/calllist.js";
import { buildSegIndex, snapPin } from "../../web/snap.js";
import { arrivalPlan, arrivalLine, arrivalSentence, hourText } from "../../web/map.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const riversJson = JSON.parse(read("web/data/rivers.geojson"));
const rivers = riverSegments(riversJson);
const placedIds = new Set(JSON.parse(read("web/data/utilities.json")).filter((u) => u.lat != null).map((u) => u.pwsid));
let ash, chem, gso;
before(async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")) });
  ash = await callListOne(db, "NC0026123001");
  chem = await callListOne(db, "NC0003573002");
  const hit = snapPin(36.08587, -79.79704, buildSegIndex(riversJson)); // the page's Greensboro pin
  gso = await callListOne(db, { seg: hit.segId, comid: hit.comid }, { rivers });
});
const riverRows = (cl) => cl.rows.filter((r) => r.kind === "intake");
const buyerRows = (cl) => cl.rows.filter((r) => r.kind === "buyer");
const hourOf = (r) => (r.clock === "refused" ? "tidal, no estimate" : `${r.clock === "warning" ? "at least " : ""}${toFixedEven(r.hours, 0)} h`);

test("Asheboro: totals are the list's, and the last step is the total", () => {
  const p = arrivalPlan(ash.rows);
  assert.equal(p.total.systems, ash.systems);
  assert.equal(p.total.people, ash.people);
  assert.equal(p.total.systems, 77);
  assert.equal(p.total.people, 1_322_885);
  assert.deepEqual(p.steps.at(-1), { t: p.steps.at(-1).t, systems: p.total.systems, people: p.total.people });
  assert.ok(p.steps.every((s, i) => !i || s.t >= p.steps[i - 1].t));
});

test("Asheboro: the river in row order, numbered 1 to 10, never earlier than the row before", () => {
  const p = arrivalPlan(ash.rows);
  assert.deepEqual(p.river.map((r) => r.pwsid), riverRows(ash).map((r) => r.pwsid));
  assert.deepEqual(p.river.map((r) => r.n), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  assert.ok(p.river.every((r, i) => !i || r.t >= p.river[i - 1].t));
  assert.deepEqual(p.river.map((r) => r.intake), riverRows(ash).map((r) => r.path.at(-2)));
});

test("Asheboro: tag text by the list's own rule, from the rows", () => {
  const p = arrivalPlan(ash.rows);
  assert.deepEqual(p.river.map((r) => r.text), riverRows(ash).map(hourOf));
  assert.deepEqual(p.river.map((r) => r.text), ["85 h", "110 h", "123 h", "133 h", "160 h", "at least 188 h", ...Array(4).fill("tidal, no estimate")]);
  assert.deepEqual(p.tags.map((t) => t.ns), [[1], [2], [3], [4], [5], [6], [7, 8, 9], [10]]);
  assert.equal(p.firstText, "85 h");
  assert.equal(arrivalSentence(p), "10 on the river, first at 85 hours. 67 more buy water from them.");
});

test("Asheboro: every buyer once, rooted on a river row, after its root and after its own seller", () => {
  const p = arrivalPlan(ash.rows), t = new Map(p.river.map((r) => [r.pwsid, r.t])), s = new Map(p.sales.map((x) => [x.pwsid, x]));
  assert.deepEqual(p.sales.map((x) => x.pwsid).sort(), buyerRows(ash).map((r) => r.pwsid).sort());
  for (const x of p.sales) {
    assert.ok(t.has(x.root), x.pwsid);
    assert.ok(x.t0 >= t.get(x.root), x.pwsid);
    if (x.depth > 1) assert.ok(x.t0 > s.get(x.via).t0, x.pwsid);
  }
});

test("the run fits in 4 s: Asheboro, Outfall 002, the Greensboro pin", () => {
  for (const cl of [ash, chem, gso]) assert.ok(arrivalPlan(cl.rows).ms <= 4000, `${arrivalPlan(cl.rows).ms}`);
  const p = arrivalPlan(ash.rows);
  assert.equal(p.ms, Math.max(2800, ...p.sales.map((x) => x.t1)) + 340); // 3,605 ms: the coast's 2-deep sales land last
});

test("Outfall 002: one hour, four tidal rows, rows 2 to 4 on one tag, the list's totals", () => {
  const p = arrivalPlan(chem.rows);
  assert.deepEqual(p.river.map((r) => r.text), riverRows(chem).map(hourOf));
  assert.deepEqual(p.river.map((r) => r.text), ["at least 5 h", ...Array(4).fill("tidal, no estimate")]);
  assert.equal(p.tags.length, 3);
  assert.deepEqual(p.tags[1].ns, [2, 3, 4]);
  assert.deepEqual([p.total.systems, p.total.people], [chem.systems, chem.people]);
  assert.deepEqual([p.total.systems, p.total.people], [14, 452_109]);
  assert.equal(p.firstText, "at least 5 h");
  assert.equal(arrivalSentence(p), "5 on the river, the first at least 5 hours downstream. 9 more buy water from them.");
});

test("totals come from rows: a null people adds 0; placed changes unplaced and nothing else", () => {
  assert.equal(riverRows(ash).find((r) => r.pwsid === "NC5009012").people, null);
  const all = arrivalPlan(ash.rows), some = arrivalPlan(ash.rows, { placed: placedIds });
  assert.equal(all.unplaced, 0);
  assert.equal(some.unplaced, 11);
  assert.equal(arrivalPlan(chem.rows, { placed: placedIds }).unplaced, 3);
  assert.deepEqual(some.total, all.total);
  assert.deepEqual(some.steps, all.steps);
});

test("the swap test: change the rows and the drawing changes with them", () => {
  const swapped = structuredClone(ash.rows);
  [swapped[0].hours, swapped[1].hours] = [swapped[1].hours, swapped[0].hours];
  const p = arrivalPlan(swapped);
  assert.equal(p.river[0].text, `${toFixedEven(ash.rows[1].hours, 0)} h`);
  assert.equal(p.firstText, "110 h");
  assert.match(arrivalSentence(p), /first at 110 hours/);
  const leaf = buyerRows(ash).find((b) => !ash.rows.some((r) => r.via === b.pwsid) && b.people);
  const q = arrivalPlan(ash.rows.filter((r) => r !== leaf));
  assert.equal(q.total.systems, 76);
  assert.equal(q.total.people, ash.people - leaf.people);
  assert.equal(q.sales.length, 66);
});

test("hourText: the cell's words", () => {
  assert.equal(hourText({ clock: "ok", hours: 85.1782 }), "85 h");
  assert.equal(hourText({ clock: "warning", hours: 188.4771 }), "at least 188 h");
  assert.equal(hourText({ clock: "refused", hours: null }), "tidal, no estimate");
});

test("the arrival line at 390: a disc per river row at its km, a stroke per buyer, all from the rows", () => {
  const svg = arrivalLine(ash.rows, { width: 390, height: 190 }), endKm = riverRows(ash).at(-1).riverKm;
  const discs = [...svg.matchAll(/<circle class="disc" data-pwsid="([^"]+)" cx="([\d.]+)"/g)];
  assert.equal(discs.length, 10);
  for (const [, id, cx] of discs) {
    const r = ash.rows.find((x) => x.pwsid === id);
    assert.ok(Math.abs(Number(cx) - (26 + 300 * r.riverKm / endKm)) <= 0.1, id);
  }
  const strokes = [...svg.matchAll(/<line data-pwsid="([^"]+)"/g)].map((m) => m[1]);
  assert.equal(strokes.length, 67);
  assert.deepEqual(strokes.sort(), buyerRows(ash).map((r) => r.pwsid).sort());
  assert.match(svg, />77 systems, 1,322,885 people served</);
  assert.match(svg, />10 on the river, first at 85 hours\. 67 more through water sales\.</);
  assert.equal((svg.match(/class="stop on"/g) ?? []).length, 10);
  assert.equal((arrivalLine(ash.rows, { width: 390, height: 190, progress: 0.5 }).match(/class="stop on"/g) ?? []).length,
    riverRows(ash).filter((r) => r.riverKm <= endKm / 2).length); // 3: to km 184.3
});

test("an empty list has no plan and no line", () => {
  assert.equal(arrivalPlan([]), null);
  assert.equal(arrivalLine([], { width: 390, height: 190 }), "");
});
