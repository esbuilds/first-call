// Wave 7 C: the call list as EPA's records stood. The time statement at "now" gives call_list_one's rows, and at
// each archived file it gives the Python replay of the raw rows (tools/build_snapshots.py writes that fixture).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { diffLists, headline, prepTimeStore, timeStatement, timeStatements } from "../../web/time.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const graph = JSON.parse(read("web/data/graph.json"));
const snaps = JSON.parse(read("web/data/snapshots.json"));
const fixture = JSON.parse(read("tests/fixtures/time_asheboro.json"));

const open = () => openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries: JSON.parse(read("web/data/queries.json")) });

// Asheboro and every 60th outfall the sweep covers, so the sample spans the basin.
const swept = graph.nodes.Outfall.filter((o) => !o.stormwater).map((o) => o.id);
const sample = ["NC0026123001", ...swept.filter((_, i) => i % 60 === 0)];

test("at now, the time statement gives call_list_one's rows (permanent sales) for a sample of outfalls", async () => {
  const db = await open();
  const want = {};
  for (const id of sample) want[id] = (await db.query(db.queries.call_list_one, { start_id: id, include_emergency: false, max_sales: 3 })).rows;
  await prepTimeStore(db, snaps);
  const stmt = timeStatement(db.queries.call_list_one);
  let rows = 0;
  for (const id of sample) {
    const got = (await db.query(stmt, { start_id: id, max_sales: 3, t: "now" })).rows;
    assert.deepEqual(got, want[id], id);
    rows += got.length;
  }
  assert.ok(rows > 100, `the sample should carry real lists, got ${rows} rows`);
});

test("each archived file's Asheboro list equals the Python replay of its raw rows", async () => {
  const db = await open();
  await prepTimeStore(db, snaps);
  const stmt = timeStatement(db.queries.call_list_one);
  for (const t of snaps.tags) {
    const got = (await db.query(stmt, { start_id: fixture.outfall, max_sales: 3, t })).rows.map((r) => r.pwsid).sort();
    assert.deepEqual(got, fixture.lists[t], t);
  }
});

test("each change on Asheboro's list names the record that differs, and the headline is built from the runs", async () => {
  const db = await open();
  await prepTimeStore(db, snaps);
  const stmt = timeStatement(db.queries.call_list_one);
  const lists = {};
  for (const t of snaps.tags) lists[t] = (await db.query(stmt, { start_id: fixture.outfall, max_sales: 3, t })).rows;
  const d = diffLists(lists, snaps, graph);
  const now = new Set(fixture.lists.now);
  for (const { tag, date } of snaps.snapshots) {
    const then = new Set(fixture.lists[tag]);
    assert.deepEqual(d[tag].joined.map((r) => r.pwsid).sort(), [...now].filter((p) => !then.has(p)).sort(), `${tag} joined`);
    assert.deepEqual(d[tag].left.map((r) => r.pwsid).sort(), [...then].filter((p) => !now.has(p)).sort(), `${tag} left`);
    for (const r of [...d[tag].joined, ...d[tag].left]) {
      assert.ok(!/^No chain/.test(r.reason), `${tag} ${r.pwsid} has no record reason`);
      assert.ok(!/renumber|dropped|removed|error|wrong/i.test(r.reason), r.reason);
    }
    assert.equal(date.length, 10);
  }
  const why = (tag, pwsid) => [...d[tag].joined, ...d[tag].left].find((r) => r.pwsid === pwsid)?.reason;
  assert.equal(headline(d["2021"], "2021"), "77 systems as the records stood in 2021, and 77 now, but not the same 77: 6 joined and 6 left.");
  assert.equal(headline(d["2022"], "2022"), "75 systems as the records stood in 2022, 77 now: 6 joined and 4 left.");
  assert.equal(headline(d["2025"], "2025"), "76 systems as the records stood in 2025, 77 now: 1 joined.");
  assert.equal(why("2021", "NC0351035"), "EPA's records name JOHNSTON CO-WEST as the seller now; as they stood on Jul 23, 2021, JOHNSTON CO-EAST");
  assert.equal(why("2021", "NC0351177"), "For FLOWERS PLANTATION, EPA's records name JOHNSTON CO-WEST as the seller now; as they stood on Jul 23, 2021, JOHNSTON CO-EAST");
  assert.equal(why("2021", "NC0410010"), "Active in EPA's records as they stood on Jul 23, 2021, inactive now");
  assert.equal(why("2021", "NC0363117"), "Active in EPA's records as they stood on Jul 23, 2021, inactive now");
  assert.equal(why("2021", "NC0410070"), "The permanent purchase record from BRUNSWICK COUNTY WATER SYSTEM is in EPA's records as they stood on Jul 23, 2021, not now");
  assert.equal(why("2024", "NC5082022"), "Active in EPA's records now, inactive as they stood on Jun 10, 2024");
});

test("headline wording for an unchanged list and for a single system", () => {
  const same = { then: 12, now: 12, joined: [], left: [] };
  assert.equal(headline(same, "2024"), "The same 12 systems as the records stood in 2024 and now.");
  assert.equal(headline({ then: 1, now: 2, joined: [{}], left: [] }, "2021"), "1 system as the records stood in 2021, 2 now: 1 joined.");
});

test("a storm box: at now, the time statement gives call_list_many's rows for the tour's box", async () => {
  const db = await open();
  const [s, w, n, e] = [35.5, -80.3, 36.4, -78.8]; // the tour's storm box, picked as app.js startStorm picks
  const ids = graph.nodes.Outfall.filter((o) => o.major && !o.stormwater && o.lat >= s && o.lat <= n && o.lon >= w && o.lon <= e).map((o) => o.id).sort();
  assert.equal(ids.length, 29);
  const want = (await db.query(db.queries.call_list_many, { ids, include_emergency: false, max_sales: 3 })).rows;
  await prepTimeStore(db, snaps);
  const got = (await db.query(timeStatements(db.queries).storm, { ids, max_sales: 3, t: "now" })).rows;
  assert.deepEqual(got, want);
  assert.ok(got.length > 50, `the box should carry a real list, got ${got.length}`);
});

// Wave 12: the Outfall 002 card's Past records line (app.js CASE_002.past) is these runs.
test("Outfall 002's list as EPA's records stood: 17 (Jul 23, 2021), 16 (Apr 13, 2022), 15 (Jun 10, 2024), 14 (May 8, 2025), 14 now", async () => {
  const db = await open();
  await prepTimeStore(db, snaps);
  const stmt = timeStatement(db.queries.call_list_one);
  const n = {};
  for (const t of snaps.tags) n[t] = (await db.query(stmt, { start_id: "NC0003573002", max_sales: 3, t })).rows.length;
  assert.deepEqual(n, { 2021: 17, 2022: 16, 2024: 15, 2025: 14, now: 14 });
  assert.ok(read("web/app.js").toString().includes("Past records: 17 systems as EPA's records stood on Jul 23, 2021, 16 on Apr 13, 2022, 15 on Jun 10, 2024, and 14 now."));
});
