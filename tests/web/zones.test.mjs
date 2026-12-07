import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callListOne } from "../../web/calllist.js";

const ASHEBORO = "NC0026123001";
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");
let db, zones, graph;
before(async () => {
  db = await openDb({
    wasm: readFileSync(new URL("../../web/vendor/relate-wasm/relate_bg.wasm", import.meta.url)),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
  zones = JSON.parse(read("web/data/zones.json")).zones;
  graph = JSON.parse(read("web/data/graph.json"));
});

test("zones.json: 21 call lists covering 4,045 reaches, each with its systems and reaches", () => {
  assert.equal(zones.length, 21); // 20 before Harris Lake snapped (wave 6)
  assert.equal(zones.reduce((n, z) => n + z.reaches.length, 0), 4045);
  for (const z of zones) {
    assert.equal(z.systems.length, z.n_systems);
    assert.equal(z.reaches.length, z.n_reaches);
  }
});

test("Asheboro's zone has the 77 systems of callListOne, pwsid for pwsid, and 757 reaches", async () => {
  const seg = graph.rels.DISCHARGES_TO.find((d) => d.a === ASHEBORO).b;
  const zone = zones.find((z) => z.reaches.includes(seg));
  assert.ok(zone);
  const cl = await callListOne(db, ASHEBORO);
  assert.equal(cl.rows.length, 77);
  assert.deepEqual([...zone.systems].sort(), cl.rows.map((r) => r.pwsid).sort());
  assert.equal(zone.reaches.length, 757);
  assert.equal(zone.n_systems, 77);
  assert.equal(zone.people, 1_322_885);
});

test("the call_zones statement in relate-wasm gives the same 21 lists as zones.json", async () => {
  const t0 = performance.now();
  const rows = (await db.query(db.queries.call_zones, {})).rows;
  console.log(`# call_zones in relate-wasm: ${Math.round(performance.now() - t0)} ms`);
  assert.equal(rows.length, 21);
  const key = (sys, reaches) => `${[...sys].sort().join(",")}|${[...reaches].sort().join(",")}`;
  const want = new Set(zones.map((z) => key(z.systems, z.reaches)));
  const got = new Set(rows.map((r) => key(r.systems, r.reaches)));
  assert.deepEqual(got, want);
});

test("zones.json is not fetched before the first call list: loadZones runs only from the sweep's load, after the call list is interactive", () => {
  const app = read("web/app.js");
  const fetchAt = app.indexOf('getJson("data/zones.json")');
  assert.ok(fetchAt > 0, "app.js fetches zones.json");
  assert.equal(app.split('"data/zones.json"').length - 1, 1, "one place fetches zones.json");
  assert.ok(fetchAt > app.indexOf("function loadSweep()"), "the fetch lives in loadZones, below loadSweep");
  const calls = [...app.matchAll(/loadZones\(\)/g)].map((m) => m.index);
  assert.ok(calls.length >= 1);
  const sweepFn = app.indexOf("function loadSweep()");
  assert.ok(calls.every((i) => i > sweepFn && i < app.indexOf("function renderSweep")), "loadZones is called only from loadSweep");
  const firstCallLoad = app.indexOf("loadSweep(); // once");
  const interactive = app.indexOf("window.__firstCall.interactiveMs = ");
  assert.ok(firstCallLoad > interactive && interactive > 0, "loadSweep is called after the first call list is interactive");
});

test("the zone toggle is wired to a button that loads nothing by itself", () => {
  const app = read("web/app.js");
  assert.ok(app.includes('data-zone-map aria-pressed="false">Color the river by call list'));
  assert.ok(app.includes("const z = e.target.closest(\"[data-zone-map]\")"));
});
