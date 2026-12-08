// The Plan view's engine fields (web/plan-fields.js, wave 12 D1), checked against PROFILE's own output on relate-wasm.
// A version bump that renames a rung, a decline reason or a start reason fails here instead of the page printing stale words.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { openDb } from "../../web/db.js";
import { engineFields, engineLine, LEGEND, phaseSplit } from "../../web/plan-fields.js";

const require = createRequire(import.meta.url);
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const db = await openDb({ wasm: readFileSync(require.resolve("@relate/relate-wasm/relate_bg.wasm")), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });
const ASHEBORO = { start_id: "NC0026123001", include_emergency: false, max_sales: 3 };
const ops = (plan) => {
  const out = [];
  const walk = (n) => { out.push(n); (n.children ?? []).forEach(walk); };
  walk(plan.root);
  return out;
};
const text = (html) => html.replace(/<[^>]+>/g, "");

test("call_list_one from Asheboro: the three walks print the engine's own rung, decline, start and estimate", async () => {
  const r = await db.query(db.queries.call_list_one, ASHEBORO, { profile: true });
  assert.equal(r.rows.length, 77);
  const all = ops(r.plan);
  assert.equal(all.length, 16, "call_list_one keeps its 16 operators");
  const find = (re) => {
    const hit = all.filter((n) => n.actual && re.test(n.details ?? ""));
    assert.equal(hit.length, 1, String(re));
    return hit[0];
  };
  const river = find(/FLOWS_TO\*0\.\.200/), intake = find(/^\(u:Utility\)-\[:OPERATES\]->\(i:Intake\)/), seek = find(/Outfall\(id\)/);
  // PROFILE's own values, then the line the page prints from them.
  assert.equal(river.actual.kernel.rung, "shortest-route");
  assert.equal(river.actual.frontier_decline, "full-enumeration");
  assert.deepEqual(engineFields(river).map(text), ["Kernel: shortest-route", "Frontier declined: full-enumeration"]);
  assert.equal(seek.actual.kernel.rung, "chain");
  assert.equal(seek.actual.kernel.hops, 1);
  assert.equal(text(engineFields(seek)[0]), "Kernel: chain, 1 hop");
  const st = seek.actual.start;
  assert.ok(engineFields(seek).map(text).includes(`Start: #${st.element}, ${st.backward ? "backward" : "forward"}, ${st.reason}`));
  // The intake match starts at the pattern's element 1, the Intake, by the cheapest rule, and reads 370 nodes
  // (on 1.5.0 it started at element 2, the Seg end, and read 6,552).
  assert.deepEqual(intake.actual.start, { element: 1, backward: false, reason: "cheapest" });
  assert.equal(intake.actual.node_reads, 370);
  assert.equal(intake.estimated_rows, 700);
  assert.equal(intake.estimate_provenance, "measured");
  const line = engineFields(intake).map(text);
  assert.ok(line.includes("Start: #1, forward, cheapest"), line.join(" | "));
  assert.ok(line.includes(`Estimated 700 rows (measured), got ${intake.actual.rows}`), line.join(" | "));
  assert.ok(line.includes("Node reads 370"), line.join(" | "));
  // Folded steps (actual: null) print nothing, and neither does ProduceResults: its start is the RETURN's pattern
  // comprehension, which reports no kernel.
  assert.ok(all.filter((n) => !n.actual).every((n) => engineLine(n) === ""));
  assert.equal(engineLine(r.plan.root), "");
  // The split is the envelope's own three numbers.
  assert.match(phaseSplit(r.times), /^parse \d+\.\d ms · plan \d+\.\d ms · execute \d+\.\d ms$/);
  assert.equal(phaseSplit({}), "");
});

test("upstream_of and upstream_count: PROFILE names each walk's first frontier gate", async () => {
  const p = { pwsid: "NC0410020", include_emergency: false };
  const decline = async (name) => {
    const r = await db.query(db.queries[name], p, { profile: true });
    const river = ops(r.plan).filter((n) => /FLOWS_TO\*0\.\.200/.test(n.details ?? ""));
    assert.equal(river.length, 1, name);
    assert.equal(river[0].actual.kernel.rung, "shortest-route", name);
    return [r.rows.length, river[0].actual.frontier_decline];
  };
  assert.deepEqual(await decline("upstream_of"), [609, "full-enumeration"]);
  const [rows, why] = await decline("upstream_count");
  assert.equal(rows, 1);
  assert.equal(why, "path-consumer");
});

test("the legend quotes the spec's words for each rung, at the version in the tab, and explains strategy against Kernel", () => {
  for (const q of ["the unrolled fixed-k kernel", "the frontier-NFA rung", "the per-row walker, every gate's decline", "names the first gate that kept a single-quantified-pattern clause off the rung"]) assert.ok(LEGEND.includes(q), q);
  assert.match(LEGEND, /at v1\.6\.0, the version in this tab/);
  assert.match(LEGEND, /strategy:.*the planner's choice for that MATCH clause.*Kernel is the rung that ran it/);
});
