// The sample handoff (web/drill-play.js) and drill links, on the real graph in relate-wasm. Every number the
// page shows comes from these statements; the test pins them at each step.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callListOne, clockAt, riverSegments } from "../../web/calllist.js";
import { runTool } from "../../web/agent/tools.js";
import { SAMPLE_LABEL, endDrill, exportDrill, handoff, importDrill, mark, newRevision, openNow, packDrill, sellersOpen, unpackDrill } from "../../web/drill.js";
import { SAMPLE_CUT, closingLine, countLine, resume, shiftOne, shiftTwoLine } from "../../web/drill-play.js";

const ASHEBORO = "NC0026123001";
const HARNETT = "NC0343045";
const CFPUA = "NC0465010";
const SMITHFIELD = "NC0351010"; // buys from Johnston Co-West, so it leaves the list with the struck sale
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const graph = JSON.parse(read("web/data/graph.json"));
const queries = JSON.parse(read("agent/queries.json"));
const rivers = riverSegments(JSON.parse(read("web/data/rivers.geojson")));
const open = () => openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries });
const PARAMS = { start_id: ASHEBORO, include_emergency: false, max_sales: 3 }; // as the page runs call_list_one
const drillNodes = async (d) => (await d.query("MATCH (n) WHERE n:Drill OR n:Revision OR n:Attempt RETURN count(n) AS c")).rows[0].c;
const agentReads = (d) => Promise.all([
  ["downstream_call_list", { from: "outfall", start_id: ASHEBORO }],
  ["explain_path", { utility_pwsid: "NC0410020", start_id: ASHEBORO }],
  ["what_if_intake_closed", { utility_pwsid: "NC0353010" }],
].map(([n, a]) => runTool(d, n, a)));

let list;
const play = async (d, steps) => {
  const out = [];
  for await (const st of steps) out.push(st);
  return out;
};

test("sample handoff: shift 1 counts at every step, the strike recomputes with replies kept, and the closing line is the graph's", async () => {
  const d = await open();
  const before = await agentReads(d);
  list = { query: "call_list_one", params: PARAMS, rows: (await callListOne(d, ASHEBORO, { rivers })).rows };
  const seen = [];
  for await (const st of shiftOne(d, list)) {
    if (st.kind === "strike") {
      // Before the sale is set aside, Harnett has 16 buyers on the list that have not acknowledged.
      const pre = await sellersOpen(d);
      assert.deepEqual(pre.rows[0], { pwsid: HARNETT, seller: "HARNETT REGIONAL WATER", buyers_open: 16 });
      seen.push("strike");
      continue;
    }
    seen.push(`${st.kind} ${st.s.open}/${st.s.listed}`);
    if (st.kind === "end") {
      assert.deepEqual(st.top, { pwsid: HARNETT, seller: "HARNETT REGIONAL WATER", buyers_open: 15 });
      assert.equal(closingLine(st.top), "HARNETT REGIONAL WATER has acknowledged. 15 systems on this list that buy water from it have not.");
      assert.equal(countLine(st.s), "54 of 61 systems have not acknowledged.");
    }
  }
  assert.deepEqual(seen, ["start 77/77", "ack 76/77", "ack 75/77", "ack 74/77", "ack 73/77", "ack 72/77",
    "strike", "struck 56/61", "ack 55/61", "ack 54/61", "end 54/61"]);
  assert.deepEqual(await agentReads(d), before, "drill writes leave the agent's reads as they were");
  await endDrill(d);
  assert.equal(await drillNodes(d), 0, "Reset leaves no Drill, Revision or Attempt node");
});

test("sample handoff: the link carries retained, pending and removed to a fresh tab, and shift 2 resumes without repeating a reply", async () => {
  const a = await open();
  await play(a, shiftOne(a, list));
  await mark(a, SMITHFIELD, "acknowledged"); // a reply from a system the struck sale takes off the list
  const cut = [SAMPLE_CUT];
  const h1 = await handoff(a, null, { cut });
  assert.deepEqual([h1.revision, h1.listed, h1.retained.length, h1.pending.length, h1.removed.length], [1, 61, 7, 54, 16]);
  assert.deepEqual(h1.kept_off_list, [SMITHFIELD], "a reply off the list is kept, not lost");
  assert.equal(h1.pending[0], CFPUA, "next, in river order");
  assert.ok(h1.removed.includes("NC0351070") && h1.removed.includes(SMITHFIELD));

  const link = packDrill(await exportDrill(a));
  const b = await open();
  await importDrill(b, unpackDrill(link));
  const h2 = await handoff(b, null, { cut });
  for (const k of ["revision", "listed", "retained", "pending", "removed", "kept_off_list"]) assert.deepEqual(h2[k], h1[k], k);

  const attempts = async (d) => (await d.query("MATCH (x:Attempt) RETURN count(x) AS c")).rows[0].c;
  const n0 = await attempts(b);
  const steps = await play(b, resume(b, list, cut));
  assert.equal(steps.filter((s) => s.kind === "ack").length, 3, "only the three river systems that had not replied");
  assert.equal(steps[0].pwsid, CFPUA);
  assert.equal(await attempts(b), n0 + 3, "no completed reply is written again");
  const end = steps.at(-1);
  assert.equal(countLine(end.s), "51 of 61 systems have not acknowledged.");
  assert.equal(shiftTwoLine(end.s), "Shift 2 ends here: 10 systems have acknowledged, and the 51 systems still open are the next calls.");
  assert.equal(closingLine(end.top), "HARNETT REGIONAL WATER has acknowledged. 15 systems on this list that buy water from it have not.");
});

test("sample handoff: a flow-only change keeps every reply and the order; a list change re-plans; a new message reopens all", async () => {
  const d = await open();
  await play(d, shiftOne(d, list));
  const cut = [SAMPLE_CUT];
  const s0 = await openNow(d, null, { cut });
  const [jul, nov] = [await clockAt(d, ASHEBORO, "2026-07-10"), await clockAt(d, ASHEBORO, "2026-11-24")];
  assert.ok([...jul].some(([p, v]) => v.hoursAt !== nov.get(p)?.hoursAt), "the flow clock moves the hours");
  assert.deepEqual((await openNow(d, null, { cut })).openSet, s0.openSet, "flow only: same open systems, same order");
  const back = await openNow(d);
  assert.deepEqual([back.listed, back.listed - back.open], [77, 7], "the sale put back: 77 listed, the 7 replies kept");
  await newRevision(d);
  const r2 = await openNow(d, null, { cut });
  assert.deepEqual([r2.revision, r2.open, r2.listed], [2, 61, 61], "a new message reopens every system");
});

test("drill link: a full 77-row drill fits under 2,000 characters and comes back the same", async () => {
  const d = await open();
  await play(d, shiftOne(d, list));
  for (const r of list.rows) await mark(d, r.pwsid, "called");
  for (const p of (await openNow(d)).openSet) await mark(d, p, "acknowledged");
  await newRevision(d);
  await mark(d, HARNETT, "acknowledged");
  const x = await exportDrill(d);
  const link = packDrill(x);
  assert.ok(link.length < 2000, `${link.length} characters`);
  const y = unpackDrill(link);
  const strip = (f) => ({ ...f, note: undefined, attempts: f.attempts.map(({ at, ...a }) => a) }); // a link keeps each revision's time, not each reply's
  assert.deepEqual(strip({ ...y, attempts: [...y.attempts].sort((p, q) => p.n - q.n || p.pwsid.localeCompare(q.pwsid) || p.status.localeCompare(q.status)) }), strip(x));
  assert.equal(y.drill.label, SAMPLE_LABEL);
  for (const bad of ["", "%%%", btoa("[]"), btoa(JSON.stringify({ v: 2, r: [{ at: "t", i: "NC1", s: "2" }] }))]) assert.throws(() => unpackDrill(bad), /Not a call log link/);
  const e = await open();
  await assert.rejects(importDrill(e, unpackDrill(packDrill({ ...x, drill: { ...x.drill, query: "set_intake_closed" } }))), /Not a call log file/);
  assert.equal(await drillNodes(e), 0);
});
