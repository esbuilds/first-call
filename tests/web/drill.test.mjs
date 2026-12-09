// The communication drill (web/drill.js) on the real graph in relate-wasm.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callListMany, callListOne, riverSegments } from "../../web/calllist.js";
import { buildSegIndex, snapPin } from "../../web/snap.js";
import { runTool } from "../../web/agent/tools.js";
import { DRILL_ID, Q, drillInfo, drillFileProblem, endDrill, exportDrill, importDrill, mark, newRevision, openNow, startDrill, statuses } from "../../web/drill.js";

const ASHEBORO = "NC0026123001";
const BRUNSWICK = "NC0410045";
const OAK_ISLAND = "NC0410020";
const SANFORD = "NC0353010";
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const graph = JSON.parse(read("web/data/graph.json"));
const queries = JSON.parse(read("agent/queries.json"));
const riversGeo = JSON.parse(read("web/data/rivers.geojson"));
const rivers = riverSegments(riversGeo);
const open = () => openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries });
const ASHEBORO_LIST = { label: "Asheboro WWTP", query: "call_list_one", params: { start_id: ASHEBORO, include_emergency: false } };

let db;
before(async () => {
  db = await open();
});

// Every agent tool, with the inputs that touch the systems the drill writes to.
const AGENT_CALLS = [
  ["find_start", { text: "Asheboro" }],
  ["downstream_call_list", { from: "outfall", start_id: ASHEBORO }],
  ["explain_path", { utility_pwsid: OAK_ISLAND, start_id: ASHEBORO }],
  ["upstream_outfalls", { utility_pwsid: OAK_ISLAND }],
  ["what_if_intake_closed", { utility_pwsid: SANFORD }],
];
const agentReads = async (d) => Promise.all(AGENT_CALLS.map(([name, args]) => runTool(d, name, args)));

test("drill: each system closes only on its own acknowledgment, a new revision reopens all 77, and the agent's reads do not change", async () => {
  const d = await open();
  const before = await agentReads(d);
  const list = await callListOne(d, ASHEBORO, { rivers });
  assert.equal(await openNow(d), null, "no drill open yet");

  await startDrill(d, ASHEBORO_LIST);
  await assert.rejects(startDrill(d, ASHEBORO_LIST), /already open/);
  let s = await openNow(d);
  assert.deepEqual([s.revision, s.listed, s.open], [1, 77, 77]);
  assert.deepEqual(new Set(s.openSet), new Set(list.rows.map((r) => r.pwsid)), "open now is the page's call list, pwsid for pwsid");

  await mark(d, BRUNSWICK, "acknowledged");
  s = await openNow(d);
  assert.equal(s.open, 76);
  assert.ok(!s.openSet.includes(BRUNSWICK) && s.openSet.includes(OAK_ISLAND), "Brunswick's acknowledgment does not close Oak Island, which buys water from it");

  await mark(d, OAK_ISLAND, "called");
  assert.equal((await openNow(d)).open, 76, "a call that is not acknowledged leaves the system open");
  await mark(d, BRUNSWICK, "acknowledged");
  const keys = (await d.query("MATCH (a:Attempt) RETURN a.key AS k ORDER BY k")).rows.map((r) => r.k);
  assert.deepEqual(keys, [`${DRILL_ID}:1:${OAK_ISLAND}:called`, `${DRILL_ID}:1:${BRUNSWICK}:acknowledged`], "a second click writes nothing; one key per drill, revision, system and status");

  await mark(d, OAK_ISLAND, "acknowledged");
  assert.equal((await openNow(d)).open, 75);
  assert.deepEqual(await statuses(d), new Map([[BRUNSWICK, new Set(["acknowledged"])], [OAK_ISLAND, new Set(["called", "acknowledged"])]]));
  await mark(d, OAK_ISLAND, "acknowledged", false);
  assert.equal((await openNow(d)).open, 76, "undoing an acknowledgment reopens that system only");
  await mark(d, OAK_ISLAND, "acknowledged");

  assert.equal(await newRevision(d), 2);
  s = await openNow(d);
  assert.deepEqual([s.revision, s.open], [2, 77], "a new revision reopens everyone");
  assert.deepEqual(await statuses(d), new Map(), "revision 1's attempts do not carry over");
  await mark(d, BRUNSWICK, "acknowledged");
  assert.equal((await openNow(d)).open, 76);

  // Export, then import into a fresh tab: the same drill and the same open set.
  const file = await exportDrill(d);
  assert.deepEqual(file.revisions, [{ n: 1, at: file.revisions[0].at, supersedes: null }, { n: 2, at: file.revisions[1].at, supersedes: 1 }]);
  assert.equal(file.attempts.length, 4);
  const d2 = await open();
  await importDrill(d2, JSON.parse(JSON.stringify(file)));
  assert.deepEqual(await exportDrill(d2), file);
  assert.deepEqual((await openNow(d2)).openSet, (await openNow(d)).openSet);

  // The drill's writes leave every agent tool's answer as it was, and so does ending it.
  assert.deepEqual(await agentReads(d), before);
  const cl = await callListOne(d, ASHEBORO, { rivers });
  assert.deepEqual([cl.rows.length, cl.people], [77, 1_322_885]);
  await endDrill(d);
  assert.equal(await drillInfo(d), null);
  assert.deepEqual((await d.query("MATCH (n) WHERE n:Drill OR n:Revision OR n:Attempt RETURN count(n) AS c")).rows[0].c, 0);
});

test("drill: with every system acknowledged, open now is empty (not missing)", async () => {
  const d = await open();
  await startDrill(d, ASHEBORO_LIST);
  for (const p of (await openNow(d)).openSet) await mark(d, p, "acknowledged");
  const s = await openNow(d);
  assert.deepEqual([s.revision, s.listed, s.open], [1, 77, 0]);
});

test("drill: on a list with emergency connections, open now follows that list (114)", async () => {
  const d = await open();
  await startDrill(d, { ...ASHEBORO_LIST, params: { start_id: ASHEBORO, include_emergency: true } });
  assert.equal((await openNow(d)).listed, 114);
});

// The page starts a drill with the statement and params its call list just ran with (app.js reads them from
// its traced runs); this wrapper records them the same way.
test("drill: on a pin's list and a storm box's list, open now is that list", async () => {
  const hit = snapPin(35.405, -78.81, buildSegIndex(riversGeo));
  const pin = { seg: hit.segId, comid: hit.comid };
  for (const [label, list] of [["Lillington pin", (t) => callListOne(t, pin, { rivers })], ["storm", (t) => callListMany(t, [ASHEBORO, "NC0047384001"])]]) {
    const d = await open();
    let ran = null;
    const names = new Map(Object.entries(queries).map(([k, v]) => [v, k]));
    const traced = { queries, query: (c, p) => { if (/^call_list_(one_seg|many)$/.test(names.get(c))) ran = { query: names.get(c), params: p }; return d.query(c, p); } };
    const cl = await list(traced);
    await startDrill(d, { label, ...ran });
    const s = await openNow(d);
    assert.deepEqual(new Set(s.openSet), new Set(cl.rows.map((r) => r.pwsid)), label);
    assert.equal(s.listed, cl.rows.length, label);
  }
});

test("drill: no agent template names a drill label or relationship", () => {
  for (const [name, cypher] of Object.entries(queries)) {
    assert.doesNotMatch(cypher, /:(Drill|Revision|Attempt|SUPERSEDES|FOR_REVISION)\b|\[:(HAS|TO)\]/, name);
  }
  for (const k of Object.keys(Q)) assert.ok(!(k in queries), `${k} is not an agent template`);
});

test("drill: a file that is not a drill export is refused before anything changes", async () => {
  await startDrill(db, ASHEBORO_LIST);
  await mark(db, BRUNSWICK, "acknowledged");
  const good = await exportDrill(db);
  const bad = [
    [null, /not a JSON object/],
    [{ ...good, format: "x" }, /format/],
    [{ ...good, drill: { ...good.drill, query: "set_intake_closed" } }, /label, query and params/],
    [{ ...good, revisions: [{ n: 1, at: "t" }, { n: 1, at: "t" }] }, /numbered 1, 2, 3/],
    [{ ...good, revisions: [{ n: 1, at: "t" }, { n: 2, at: "t" }] }, /one chain/],
    // From an independent review: a self-supersede and a two-cycle both passed the old check.
    [{ ...good, revisions: [{ n: 1, at: "t" }, { n: 2, at: "t", supersedes: 1 }, { n: 3, at: "t", supersedes: 3 }] }, /one chain/],
    [{ ...good, revisions: [{ n: 1, at: "t" }, { n: 2, at: "t", supersedes: 1 }, { n: 3, at: "t", supersedes: 4 }, { n: 4, at: "t", supersedes: 3 }] }, /one chain/],
    [{ ...good, drill: { ...good.drill, params: [] } }, /label, query and params/],
    [{ ...good, drill: { ...good.drill, params: { start_id: ASHEBORO } } }, /call list does not run/],
    [{ ...good, attempts: [{ n: 1, pwsid: BRUNSWICK, status: "sent", at: "t" }] }, /status/],
    [{ ...good, attempts: [{ n: 1, pwsid: "NC9999999", status: "called", at: "t" }] }, /no system NC9999999/],
  ];
  for (const [x, why] of bad) await assert.rejects(importDrill(db, x), why);
  assert.deepEqual(await exportDrill(db), good, "the open drill is untouched");
  assert.equal(drillFileProblem(good), null);

  // A write that fails partway puts the open drill back rather than leaving none.
  let fails = 1;
  const failing = { ...db, query: (c, p) => (c === Q.drill_import_attempts && fails-- > 0 ? Promise.reject(new Error("boom")) : db.query(c, p)) };
  await assert.rejects(importDrill(failing, { ...good, drill: { ...good.drill, label: "other" } }), /boom/);
  assert.deepEqual(await exportDrill(db), good);
  await endDrill(db);
});

test("Log this call (B4): one Called entry for the row's system, with its time, in the open call log; a second press changes nothing", async () => {
  const d = await open();
  await startDrill(d, ASHEBORO_LIST);
  const at = "2026-12-09T14:32:00.000Z";
  await mark(d, SANFORD, "called", true, at);
  await mark(d, SANFORD, "called", true, "2026-12-09T14:40:00.000Z");
  const file = await exportDrill(d);
  const entries = file.attempts.filter((a) => a.pwsid === SANFORD);
  assert.equal(entries.length, 1, "one entry for the system");
  assert.equal(entries[0].status, "called");
  assert.equal(entries[0].at, at, "the first press keeps its time");
  assert.equal(file.attempts.length, 1, "no other system is written");
  await endDrill(d);
});
