import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { loadProfile } from "../../web/profile.js";
import { reach, removeOne, supportingRecords, noticeChain, sourceCheck } from "../../web/engine.js";

const ASHEBORO = "NC0026123001";
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const graph = JSON.parse(read("web/data/graph.json"));
const queries = JSON.parse(read("agent/queries.json"));
const nc = loadProfile(JSON.parse(read("web/data/examples/nc-water/profile.json")));
let db;

before(async () => {
  db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries });
});

const listOne = async (start) =>
  (await db.query(queries.call_list_one, { start_id: start, include_emergency: false, max_sales: 3 })).rows;

test("Asheboro from the NC profile: 77 systems, 10 named, same keys and depths as call_list_one", async () => {
  const r = await reach(db, nc, ASHEBORO);
  const page = await listOne(ASHEBORO);
  assert.equal(r.rows.length, 77);
  assert.equal(r.rows.filter((x) => x.kind === "named").length, 10);
  assert.equal(r.named.length, 10);
  assert.deepEqual(new Set(r.rows.map((x) => x.key)), new Set(page.map((x) => x.pwsid)));
  const deep = new Map(page.map((x) => [x.pwsid, x.sales_deep]));
  for (const row of r.rows) assert.equal(row.depth, deep.get(row.key), row.key);
  // Every row carries its name, weight and a path that starts at the outfall and ends on the row.
  for (const row of r.rows) {
    assert.equal(typeof row.name, "string");
    assert.equal(row.via[0].a, ASHEBORO);
    const last = row.via.at(-1);
    assert.ok(last.a === row.key || last.b === row.key, row.key);
    assert.equal(row.via.filter((h) => h.type === "BUYS_FROM").length, row.depth);
  }
  assert.ok(r.statements > 0);
});

test("20 outfalls sampled with a fixed seed: same keys as call_list_one", async () => {
  let seed = 20261203;
  const rand = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) / 2 ** 31);
  const all = graph.nodes.Outfall.map((o) => o.id);
  const sample = Array.from({ length: 20 }, () => all[Math.floor(rand() * all.length)]);
  let nonEmpty = 0;
  for (const id of sample) {
    const r = await reach(db, nc, id);
    const page = await listOne(id);
    assert.deepEqual(new Set(r.rows.map((x) => x.key)), new Set(page.map((x) => x.pwsid)), id);
    if (page.length) nonEmpty++;
    assert.ok(Array.isArray(r.named), "a profile with a notice gives a list, maybe empty");
  }
  assert.ok(nonEmpty > 0, "the sample reaches at least one system");
});

test("removeOne: Asheboro without one sale keeps 61", async () => {
  const r = await removeOne(db, nc, ASHEBORO, "BUYS_FROM:NC0351070>NC0343045");
  assert.equal(r.before.length, 77);
  assert.equal(r.after.length, 61);
  assert.equal(r.lost.length, 16);
  const after = new Set(r.after.map((x) => x.key));
  assert.ok(r.lost.every((x) => !after.has(x.key)));
});

test("supportingRecords: Asheboro rests on 143 records (66 reaches, 10 intakes, 67 sales), 106 alone", async () => {
  const seen = [];
  const s = await supportingRecords(db, nc, ASHEBORO, { onProgress: (x) => seen.push(x) });
  assert.equal(s.kept.length, 143);
  assert.deepEqual(s.byType, { FLOWS_TO: 66, DRAWS_FROM: 10, BUYS_FROM: 67 });
  assert.equal(s.alone, 106);
  assert.ok(s.walks > 143 && seen.length > 0 && seen.every((x) => x.done <= x.total));
  // The same 77 with every other removable record left out.
  const keep = new Set(s.kept);
  const without = new Set(nc.carries.filter((c) => c.removable)
    .flatMap((c) => graph.rels[c.type].map((r) => `${c.type}:${r.a}>${r.b}`)).filter((k) => !keep.has(k)));
  const r = await reach(db, nc, ASHEBORO, { without });
  assert.deepEqual(new Set(r.rows.map((x) => x.key)), new Set((await listOne(ASHEBORO)).map((x) => x.pwsid)));
});

test("noticeChain: Asheboro's 10 named systems are the roots and every row is in the tree once", async () => {
  const { rows } = await reach(db, nc, ASHEBORO);
  const { roots } = noticeChain(rows, nc);
  assert.equal(roots.length, 10);
  const keys = [];
  const visit = (n, depth) => {
    keys.push(n.key);
    assert.equal(rows.find((r) => r.key === n.key).depth, depth);
    n.children.forEach((c) => visit(c, depth + 1));
  };
  roots.forEach((n) => visit(n, 0));
  assert.equal(keys.length, 77);
  assert.equal(new Set(keys).size, 77);
});

test("a start key that does not exist is a plain message", async () => {
  await assert.rejects(reach(db, nc, "NOPE"), (e) => e.message.includes("NOPE") && e.message.includes("not found") && !e.message.includes("\n"));
});

// web/data/second-opinion.json's EPA answers in the contract's recorded.json shape (converted here; the file stays as it is).
const so = JSON.parse(read("web/data/second-opinion.json"));
const ncRecorded = { recorded: so.recorded, note: so.note,
  responses: Object.fromEntries(Object.entries(so.epa).map(([seller, rows]) => [nc.sourceCheck[0].url.replace("{a}", seller), rows])) };
const offline = () => Promise.reject(new Error("network off"));
const saleHops = (rows) => [...new Map(rows.flatMap((r) => r.via).filter((h) => h.type === "BUYS_FROM").map((h) => [h.relKey, h])).values()];

test("sourceCheck: Asheboro's 67 sale hops all on EPA's record, from recorded answers when the network is off", async () => {
  const hops = saleHops((await reach(db, nc, ASHEBORO)).rows);
  assert.equal(hops.length, 67);
  const s = await sourceCheck(nc, hops, { fetchJson: offline, recorded: ncRecorded });
  assert.equal(s.hops, 67);
  assert.equal(s.matched, 67);
  assert.deepEqual(s.differs, []);
  assert.equal(s.unanswered, 0);
  assert.equal(s.usedRecorded, true);
  assert.equal(s.recordedOn, "2026-12-02");
});

test("sourceCheck: a made-up sale (NC0326010 buys from NC0319050) is not on the record", async () => {
  const hops = saleHops((await reach(db, nc, ASHEBORO)).rows);
  const madeUp = { relKey: "BUYS_FROM:NC0326010>NC0319050", type: "BUYS_FROM", a: "NC0326010", b: "NC0319050" };
  // A live answer that works: the same recorded rows, served as if live.
  const live = async (url) => ncRecorded.responses[url] ?? Promise.reject(new Error("404"));
  const s = await sourceCheck(nc, [...hops, madeUp], { fetchJson: live, recorded: ncRecorded });
  assert.equal(s.matched, 67);
  assert.equal(s.usedRecorded, false);
  assert.equal(s.recordedOn, null);
  assert.deepEqual(s.differs.map((d) => d.relKey), [madeUp.relKey]);
  assert.match(s.differs[0].url, /SELLER_PWSID\/NC0319050\//);
  assert.match(s.differs[0].said, /^EPA SDWIS has no record with pwsid NC0326010, seller_pwsid NC0319050/);
  // No live answer and no recorded one: unanswered, not a difference.
  const none = await sourceCheck(nc, [madeUp], { fetchJson: offline, recorded: null });
  assert.equal(none.unanswered, 1);
  assert.deepEqual(none.differs, []);
});
