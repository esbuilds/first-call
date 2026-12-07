import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { labLines, labRecord } from "../../web/lab.js";

// Lab record (wave 10 B): the statement in relate-wasm gives the rows relate-db wrote to the file
// (tests/pipeline/test_lab_record.py reruns them there), and the page's four lines read from them.
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const data = JSON.parse(read("web/data/lab-record.json"));
let db, res;
before(async () => {
  db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
  res = await labRecord(db, data);
});

const plain = (rows) => rows.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, typeof v === "bigint" ? Number(v) : v])));

test("relate-wasm returns relate-db's rows and upstream count", () => {
  assert.deepEqual(plain(res.rows), data.result);
  assert.deepEqual(res.up, data.jordan_upstream[0]);
});

test("the four lines", () => {
  assert.deepEqual(labLines(res), [
    "15 of the 77 systems on this list were tested. All 15 had a detection, in 61 of 109 samples.",
    "5 tested systems that no outfall in DEQ's 1,4-dioxane releases reaches: 0 detections in 28 samples.",
    "One buyer on this list has 19 sampling points. Where it takes water from a seller on this list: 4 of 4 samples. At the other 18: 0 of 37.",
    "3 tested systems off this list take water from Jordan Lake and had a detection. This outfall is not upstream of their intake; 221 other permitted outfalls are.",
  ]);
});
