import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { candidates, holdsUp, eachTaken, take, listRows, answerOf } from "../../web/holds.js";

const ASHEBORO = "NC0026123001";
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const graph = JSON.parse(read("web/data/graph.json"));
const cands = candidates(graph);
const open = () => openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries: JSON.parse(read("agent/queries.json")) });
let db;

// 20 outfalls whose lists reach a river system, evenly spaced through sweep.json sorted by id, plus Asheboro.
const reaching = JSON.parse(read("web/data/sweep.json")).outfalls.filter((o) => o.river > 0).map((o) => o.id).sort();
const SAMPLE = Array.from({ length: 20 }, (_, i) => reaching[Math.floor((i * reaching.length) / 20)]);

before(async () => {
  db = await open();
});

// The plain method with no Relate: a breadth-first walk of graph.json (as tests/pipeline/test_oracle.py walks
// it) with a set of relationships left out, and rollback deletion that walks once per candidate.
function oracle(start) {
  const util = new Map(graph.nodes.Utility.map((u) => [u.pwsid, u]));
  const s0 = graph.rels.DISCHARGES_TO.find((r) => r.a === start).b;
  const operator = new Map(graph.rels.OPERATES.map((r) => [r.b, r.a]));
  const down = new Map(), drawers = new Map(), buyersOf = new Map();
  const push = (m, k, v) => (m.get(k) ?? m.set(k, []).get(k)).push(v);
  for (const r of graph.rels.FLOWS_TO) push(down, r.a, [r.b, `${r.a}>${r.b}`]);
  for (const r of graph.rels.DRAWS_FROM) push(drawers, r.b, [operator.get(r.a), `${r.a}>${r.b}`]);
  for (const r of graph.rels.BUYS_FROM) if (r.p.availability === "P") push(buyersOf, r.b, [r.a, `${r.a}>${r.b}`]);
  const walk = (gone) => {
    const seen = new Set([s0]), queue = [s0];
    while (queue.length) for (const [t, k] of down.get(queue.shift()) ?? []) if (!gone.has(k) && !seen.has(t)) { seen.add(t); queue.push(t); }
    const river = new Set();
    for (const s of seen) for (const [u, k] of drawers.get(s) ?? []) if (!gone.has(k)) river.add(u);
    const reached = new Set(river);
    let frontier = [...river];
    for (let d = 0; d < 3; d++) {
      const next = [];
      for (const u of frontier) for (const [b, k] of buyersOf.get(u) ?? []) if (!gone.has(k) && util.get(b).active && !reached.has(b)) { reached.add(b); next.push(b); }
      frontier = next;
    }
    return JSON.stringify([[...river].sort(), [...reached].filter((b) => !river.has(b)).sort()]);
  };
  const want = walk(new Set());
  const gone = new Set();
  const kept = [];
  for (const c of cands) {
    gone.add(c.key);
    if (walk(gone) !== want) { gone.delete(c.key); kept.push(c); }
  }
  return { want, kept, critical: kept.filter((c) => walk(new Set([...gone, c.key])) !== want).length };
}

const byType = (kept) => Object.fromEntries(["FLOWS_TO", "DRAWS_FROM", "BUYS_FROM"].map((t) => [t, kept.filter((c) => c.type === t).length]));

// Rollback deletion on a fresh store (it is left holding only the set), then every member taken in turn. Each
// member's take is rolled back, so the store holds the same list before and after those takes.
async function run(id) {
  const d = await open();
  const t = Date.now();
  const { kept, runs, base } = await holdsUp(d, id, cands);
  const ms = Date.now() - t;
  const want = answerOf(base);
  const before = await listRows(d, id);
  const changed = (await eachTaken(d, id, kept)).filter((x) => answerOf(x.rows) !== want).length;
  assert.deepEqual(await listRows(d, id), before, `${id}: the takes were rolled back`);
  return { kept, runs, ms, changed, want };
}

test("a failed statement inside a transaction: rollback() leaves the store as it was", async () => {
  const d = await open();
  const count = async () => (await d.query("MATCH ()-[r:FLOWS_TO]->() RETURN count(r) AS n")).rows[0].n;
  const before = await count();
  const c = cands.find((x) => x.type === "FLOWS_TO");
  d.begin();
  try {
    await take(d, [c]);
    assert.equal(await count(), before - 1, "the take is visible inside the transaction");
    await assert.rejects(d.query("MATCH (n) RETURN n.x +"), "the forced statement fails");
    assert.throws(() => d.commit(), /rollback required/, "commit refuses a failed transaction");
  } finally {
    d.rollback();
  }
  assert.equal(await count(), before, "the store has every relationship it had");
});

test("Asheboro: 19,046 relationships, 143 hold up the list (66 / 10 / 67), 143 of 143 change it, as the plain walk finds", async () => {
  const total = Object.values(graph.rels).reduce((n, rs) => n + rs.length, 0);
  assert.equal(total, 19_046);
  const base = (await db.query(db.queries.call_list_one, { start_id: ASHEBORO, include_emergency: false, max_sales: 3 })).rows;
  assert.equal(base.length, 77);
  const { kept, runs, ms, changed, want } = await run(ASHEBORO);
  assert.equal(kept.length, 143);
  assert.deepEqual(byType(kept), { FLOWS_TO: 66, DRAWS_FROM: 10, BUYS_FROM: 67 });
  assert.equal(changed, 143);
  console.log(`# Asheboro: ${kept.length} of ${total} in ${ms} ms (${runs} list runs, ${cands.length} candidates)`);
  const o = oracle(ASHEBORO);
  assert.equal(o.want, want);
  assert.deepEqual(kept.map((c) => c.key), o.kept.map((c) => c.key));
  assert.equal(o.critical, 143);
});

// About 2 minutes, so npm test skips it: HOLDS_SAMPLE=1 node --test tests/web/holds.test.mjs
test("20 outfalls: Relate's minimal set is the plain walk's, and taking any one away changes the list", { skip: !process.env.HOLDS_SAMPLE && "HOLDS_SAMPLE=1 runs it" }, async () => {
  assert.equal(new Set(SAMPLE).size, 20);
  let slowest = { ms: 0 };
  for (const id of SAMPLE) {
    const r = await run(id);
    if (r.ms > slowest.ms) slowest = { id, ...r };
    const o = oracle(id);
    assert.equal(o.want, r.want, id);
    assert.deepEqual(r.kept.map((c) => c.key), o.kept.map((c) => c.key), id);
    assert.equal(r.changed, r.kept.length, id);
    assert.equal(o.critical, r.kept.length, id);
  }
  console.log(`# slowest of the 20: ${slowest.id}, ${slowest.kept.length} held, ${slowest.ms} ms (${slowest.runs} list runs)`);
});

// W7 step 5: with a sale record struck, Supporting records runs the list on screen (call_list_cut), not the full one.
test("listFor follows a struck sale: call_list_cut gives Asheboro's 61, and with no cut call_list_one gives 77", async () => {
  const { listFor } = await import("../../web/holds.js");
  const ctx = { kind: "outfall", start: ASHEBORO, includeEmergency: false, maxSales: 3 };
  const cut = "NC0351070>NC0343045"; // Johnston Co-West buys from Harnett Regional Water (app.js STAGE_CUT)
  const full = listFor(ctx), struck = listFor({ ...ctx, cut });
  assert.equal(full.name, "call_list_one");
  assert.deepEqual(struck, { name: "call_list_cut", params: { start_id: ASHEBORO, include_emergency: false, max_sales: 3, cut: [cut] } });
  assert.equal((await listRows(db, full)).length, 77);
  assert.equal((await listRows(db, struck)).length, 61);
  const seg = "s1", comid = 1; // a pin's shape only: one reach, one comid
  const pin = listFor({ ...ctx, kind: "pin", cut, start: { seg, comid }, segs: new Map([[seg, { comids: [comid], km: [0], hours: [0] }]]) });
  assert.equal(pin.name, "call_list_cut_seg");
  assert.deepEqual(pin.params.cut, [cut]);
});
