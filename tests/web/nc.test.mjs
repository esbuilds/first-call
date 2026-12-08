// web/nc.html's list (web/nc-list.js) on the statewide graph (tools/nc_build.py, web/data/nc/). The Cape Fear answers
// must be the main page's, row for row, paths included; the rest is checked against a Python walk in
// tests/pipeline/test_nc.py.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callListOne, riverSegments } from "../../web/calllist.js";
import { buildSegIndex, snapPin } from "../../web/snap.js";
import { inRiverOrder, ncList, PLACED, sourcesByBasin, sourceText, stateLineText } from "../../web/nc-list.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const wasm = read("web/vendor/relate-wasm/relate_bg.wasm");
const queries = JSON.parse(read("web/data/queries.json"));
const ncGraph = JSON.parse(read("web/data/nc/graph.json"));
const ncGeo = JSON.parse(read("web/data/nc/rivers.geojson"));
const capeGeo = JSON.parse(read("web/data/rivers.geojson"));
const nc = await openDb({ wasm, graph: ncGraph, queries });
const cape = await openDb({ wasm, graph: JSON.parse(read("web/data/graph.json")), queries });
const ncRivers = riverSegments(ncGeo);
const capeRivers = riverSegments(capeGeo);
const pin = (lat, lon, geo) => {
  const hit = snapPin(lat, lon, buildSegIndex(geo));
  assert.equal(hit.error, undefined);
  return { seg: hit.segId, comid: hit.comid };
};

// The statewide graph (tools/nc_build.py) carries no SDWIS source tags, so its rows' ownSource is null; every other
// field must match the main page's. Rebuilding it with pipeline/sdwa.py source_tags would make ownSource match too.
const untagged = (cl) => ({ ...cl, rows: cl.rows.map(({ ownSource, ...r }) => r) });
test("Cape Fear starts give the main page's rows on the statewide graph, paths included", async () => {
  for (const id of ["NC0026123001", "NC0003573002", "NC0047384001"]) {
    const a = await callListOne(cape, id), b = await callListOne(nc, id);
    assert.ok(a.rows.length > 0, `${id} has no list on the main page`);
    assert.ok(b.rows.every((r) => r.ownSource === null), `${id}: the statewide graph has no own_source`);
    assert.deepEqual(untagged(b), untagged(a), id);
  }
  const lillington = [35.405, -78.81];
  const a = await callListOne(cape, pin(...lillington, capeGeo), { rivers: capeRivers });
  const b = await callListOne(nc, pin(...lillington, ncGeo), { rivers: ncRivers });
  assert.deepEqual([b.systems, b.people], [33, 804_864]);
  assert.deepEqual(untagged(b).rows, untagged(a).rows);
});

test("Asheboro reads 77 water systems and 1,322,885 people on nc.html, rows in river-km order", async () => {
  const r = await ncList(nc, ncGraph.queries, "NC0026123001", ncRivers);
  assert.deepEqual([r.systems, r.people], [77, 1_322_885]);
  assert.equal(r.stateLine, null, "the Cape Fear stays in North Carolina");
  for (let i = 1; i < r.rows.length; i++) assert.ok(r.rows[i].riverKm >= r.rows[i - 1].riverKm);
});

test("a pin on the Yadkin at Wilkesboro ends with the state-line row, after every system on the list", async () => {
  const r = await ncList(nc, ncGraph.queries, pin(36.1622, -81.1339, ncGeo), ncRivers);
  assert.deepEqual([r.systems, r.people], [61, 1_000_789]); // 45 / 929,493 before the lake snaps (Lake Tillery), 58 before Richmond County
  assert.equal(r.stateLine.state, "South Carolina");
  assert.equal(r.stateLine.river, "Pee Dee River");
  assert.ok(r.rows.every((x) => x.riverKm < r.stateLine.river_km));
  assert.match(stateLineText(r.stateLine, "345"), /^Pee Dee River leaves North Carolina for South Carolina at about river km 345\./);
});

test("Raleigh's Neuse River plant, placed from its permit's outfall coordinates, reaches the sound with no state line", async () => {
  const o = ncGraph.nodes.Outfall.find((x) => x.id === "NC0029033001");
  assert.equal(o.placed, "feature");
  const r = await ncList(nc, ncGraph.queries, "NC0029033001", ncRivers);
  assert.deepEqual([r.systems, r.people], [38, 409_005]);
  assert.equal(r.stateLine, null);
});

test("every outfall's placed value has a line, and the Cape Fear's are NLDI's", () => {
  const capeIds = new Set(JSON.parse(read("web/data/graph.json")).nodes.Outfall.map((o) => o.id));
  for (const o of ncGraph.nodes.Outfall) {
    assert.ok(o.placed in PLACED, `${o.id}: placed ${o.placed}`);
    assert.equal(o.placed === "nldi", capeIds.has(o.id), o.id);
  }
});

test("inRiverOrder sorts by river km, then sales depth, and keeps the statement's order for ties", () => {
  const rows = [{ riverKm: 5, salesDeep: 1, n: "b" }, { riverKm: 5, salesDeep: 0, n: "a" }, { riverKm: 2, salesDeep: 2, n: "c" }, { riverKm: 5, salesDeep: 1, n: "d" }];
  assert.deepEqual(inRiverOrder(rows).map((r) => r.n), ["c", "a", "b", "d"]);
});

test("two rivers: one statement finds 36 systems and 408,268 people, with each source's basin and seller", async () => {
  const r = await nc.query(ncGraph.queries.two_rivers);
  assert.deepEqual([r.rows.length, r.rows.reduce((n, x) => n + (x.people ?? 0), 0)], [36, 408_268]);
  const names = r.rows.map((x) => x.name);
  assert.deepEqual(names, [...names].sort(), "name order, not a ranking");
  const jcw = r.rows.find((x) => x.pwsid === "NC0351070");
  assert.deepEqual(sourcesByBasin(jcw.feeds).map(sourceText), [
    "Cape Fear basin: buys water from HARNETT REGIONAL WATER",
    "Neuse basin: draws from it; buys water from SMITHFIELD, TOWN OF and RALEIGH, CITY OF",
  ]);
  const franklin = r.rows.find((x) => x.pwsid === "NC0235030");
  assert.ok(sourcesByBasin(franklin.feeds).map(sourceText)
    .includes("Roanoke basin, which leaves for Virginia: buys water from HENDERSON-KERR LAKE REG WTR"));
  assert.ok(!r.rows.some((x) => x.pwsid === "NC0377015"), "Rockingham's sources are all Yadkin-PeeDee");
});

test("sourceText says draws from it or buys water from, and nothing else", () => {
  assert.equal(sourceText({ basin: "Neuse", leaves: null, own: true, sellers: [] }), "Neuse basin: draws from it");
  assert.equal(sourceText({ basin: "Catawba", leaves: "South Carolina", own: false, sellers: ["A", "B", "C"] }),
    "Catawba basin, which leaves for South Carolina: buys water from A, B and C");
});
