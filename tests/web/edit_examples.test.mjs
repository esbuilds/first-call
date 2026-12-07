// Wave 6 A, judge.md J3: the Edit view's three one-click examples. Each returns rows through the guard in
// under 30 ms, and each button names an example that exists. tools/check_edit.py clicks them in Chrome.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EDIT_EXAMPLES, openDb } from "../../web/db.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));

test("each example returns rows in under 30 ms (best of three runs)", async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")), queries: {} });
  const rows = {};
  for (const [key, cypher] of Object.entries(EDIT_EXAMPLES)) {
    const ms = [];
    for (let i = 0; i < 3; i++) {
      const r = await db.editRun(cypher, null);
      assert.equal(r.ok, true, `${key}: ${r.error}`);
      ms.push(r.ms);
      rows[key] = r.rows;
    }
    assert.ok(rows[key].length > 0, `${key} returns no rows`);
    assert.ok(Math.min(...ms) < 30, `${key} took ${Math.min(...ms).toFixed(1)} ms`);
  }
  assert.ok(rows.brunswick.some((r) => r.buyer === "OAK ISLAND, TOWN OF"), "Oak Island buys from Brunswick County");
  assert.ok(rows.labels.some((r) => r.labels[0] === "Utility") && rows.labels.some((r) => r.labels[0] === "Outfall"));
  assert.deepEqual(Object.keys(rows.sales[0]).sort(), ["availability", "buyer", "seller"]);
});

test("the three buttons sit under the statement box and match the examples", () => {
  const html = read("web/index.html").toString();
  const keys = [...html.matchAll(/data-example="([a-z]+)"/g)].map((m) => m[1]);
  assert.deepEqual(keys, Object.keys(EDIT_EXAMPLES));
  assert.ok(html.indexOf('data-example="sales"') > html.indexOf('<textarea id="qedit-text"'));
  assert.ok(html.indexOf('data-example="labels"') < html.indexOf('<textarea id="qedit-params"'));
});
