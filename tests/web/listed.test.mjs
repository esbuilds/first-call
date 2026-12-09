// Seller packets and By number (wave 13, J7 step 5), from relate-wasm on the shipped graph: Asheboro's list, the listed numbers
// that reach it, own_source on its buyers, and each seller's direct buyers. The page words these; the numbers are Relate's.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
let db, rows;
before(async () => {
  db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("web/data/queries.json")) });
  rows = (await db.query(db.queries.call_list_one, { start_id: "NC0026123001", include_emergency: false, max_sales: 3 })).rows;
});

test("listed_numbers: 45 numbers reach all 77 of Asheboro's systems, and claims.json pins 45", async () => {
  const { rows: nums } = await db.query(db.queries.listed_numbers, { pwsids: rows.map((r) => r.pwsid) });
  assert.equal(rows.length, 77);
  assert.equal(nums.length, 45);
  assert.ok(nums.every((g) => g.phone), "a system on the list has no number on file");
  assert.equal(nums.reduce((s, g) => s + g.n, 0), 77);
  assert.deepEqual(nums.slice(0, 3).map((g) => [g.phone, g.n]), [["(919) 653-6999", 13], ["(800) 525-7990", 7], ["(910) 947-4300", 6]]);
  assert.equal(JSON.parse(read("web/data/claims.json")).expect.listed_numbers, 45);
  assert.equal(JSON.parse(read("agent/queries.json")).listed_numbers, db.queries.listed_numbers, "agent and page copies differ");
});

test("the buyer line's counts: 67 buy water from these systems, 61 of them buy all their water", () => {
  const buyers = rows.filter((r) => r.via);
  assert.equal(buyers.length, 67);
  assert.ok(buyers.every((r) => typeof r.own_source === "boolean"));
  assert.equal(buyers.filter((r) => r.own_source === false).length, 61);
  assert.ok(rows.filter((r) => !r.via).every((r) => r.own_source == null || typeof r.own_source === "boolean"));
});

test("seller packets hold direct buyers: 18 sellers, Harnett 16, Johnston Co-West 14, Fayetteville PWC 8", () => {
  const by = new Map();
  for (const r of rows) if (r.via) by.set(r.via, (by.get(r.via) ?? 0) + 1);
  assert.equal(by.size, 18);
  assert.deepEqual([by.get("NC0343045"), by.get("NC0351070"), by.get("NC0326010")], [16, 14, 8]);
  assert.equal([...by.values()].reduce((s, n) => s + n, 0), 67);
});
