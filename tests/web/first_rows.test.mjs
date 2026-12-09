import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { firstRows } from "../../tools/first_rows.mjs";

// web/data/first-rows.json is what the page draws before relate-wasm answers. It must be the rows a live
// call_list_one run returns for the default start, so a changed graph or statement fails here.
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");
const shipped = JSON.parse(read("web/data/first-rows.json"));
let live;

before(async () => {
  live = await firstRows();
});

test("first-rows.json: the default start, 77 systems, the same totals as the saved answer", () => {
  assert.equal(shipped.start, "NC0026123001");
  assert.equal(shipped.includeEmergency, false);
  assert.equal(shipped.maxSales, 3);
  assert.equal(shipped.systems, 77);
  assert.equal(shipped.rows.length, 77);
  assert.equal(shipped.people, 1_322_885);
});

test("first-rows.json matches a live call_list_one run row for row", () => {
  assert.equal(live.systems, shipped.systems);
  assert.equal(live.people, shipped.people);
  assert.deepEqual(JSON.parse(JSON.stringify(live.rows)), shipped.rows);
});

test("first-rows.json is the text tools/first_rows.mjs writes (one row per line)", () => {
  const lines = read("web/data/first-rows.json").trimEnd().split("\n");
  assert.equal(lines.length, shipped.rows.length + 2);
});
