// Terminated permits on the page: terminated_permits in relate-wasm tags 150 of the picker's 759 outfalls, read on
// first use only, with the words "permit terminated <year>" and nothing more.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")),
  queries: JSON.parse(read("web/data/queries.json")) });

test("terminated_permits in relate-wasm: 150 of the picker's 759 outfalls, Cape Fear Manufacturing in 2018", async () => {
  const trm = new Map((await db.query(db.queries.terminated_permits)).rows.map((r) => [r.npdes_id, r.terminated]));
  const picker = (await db.query(db.queries.outfall_picker)).rows;
  assert.deepEqual([picker.length, picker.filter((o) => trm.has(o.npdes_id)).length], [759, 150]);
  assert.equal(trm.get("NC0000663"), 2018);
});

test("the page reads terminated_permits on first use, never on load, and tags with the year only", () => {
  const app = read("web/app.js").toString();
  assert.equal(app.split("db.queries.terminated_permits").length - 1, 1, "one place runs it");
  assert.ok(app.includes("terminatedLoad ??="), "it runs once");
  assert.equal(app.split("loadTerminated()").length - 1, 2, "from the picker's focus and the upstream click only");
  assert.ok(app.includes("`, permit terminated ${terminated.get(npdes)}`"));
});
