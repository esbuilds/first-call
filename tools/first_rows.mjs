// Writes web/data/first-rows.json: the rows Asheboro's call list returns from callListOne (the page's own
// statement, its row objects after finishList), so the default start can draw its list before relate-wasm answers.
// Run: node tools/first_rows.mjs. tests/web/first_rows.test.mjs fails when the file drifts from a live run.
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { openDb } from "../web/db.js";
import { callListOne } from "../web/calllist.js";

export const ASHEBORO = "NC0026123001";
const root = new URL("../", import.meta.url);
const read = (p) => readFileSync(new URL(p, root));
const OUT = new URL("web/data/first-rows.json", root);

export async function firstRows() {
  const db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("web/data/queries.json")),
  });
  const cl = await callListOne(db, ASHEBORO, { includeEmergency: false, maxSales: 3 });
  // The notice's named set (the same PWSIDs claims.json pins for "named"): the page tags those rows when its river set is that set.
  const named = JSON.parse(read("web/data/claims.json")).expect.named;
  return { start: ASHEBORO, includeEmergency: false, maxSales: 3, systems: cl.systems, people: cl.people, named, rows: cl.rows };
}

// One row per line, so a change to one system is a one-line diff.
export function firstRowsText(doc) {
  const head = JSON.stringify({ ...doc, rows: undefined }).slice(0, -1);
  return `${head}, "rows": [\n${doc.rows.map((r) => JSON.stringify(r)).join(",\n")}\n]}\n`;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const doc = await firstRows();
  writeFileSync(OUT, firstRowsText(doc));
  console.log(`wrote ${doc.systems} rows to ${OUT.pathname}`);
}
