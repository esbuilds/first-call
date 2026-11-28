// The overflow watch (wave 5 D, P1, step 1): watch_starts returns a report for a system if and only if
// call_list_one_seg from that report lists the system, at the same river km, for every utility in the store and
// both settings of the emergency flag. Reports are the Nov 28 pull of DEQ's feed (tests/web/watch_feed.json, since
// Oct 1) and the page's own snapshot (web/data/reports.json, the last 90 days), one row per incident number.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { openDb } from "../../web/db.js";
import { callListOne, riverSegments } from "../../web/calllist.js";
import { buildSegIndex } from "../../web/snap.js";
import { routeReport, streamIndex, watchStarts, watchStartsParam } from "../../web/watch.js";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const read = (p) => readFileSync(join(ROOT, p));
const geo = JSON.parse(read("web/data/rivers.geojson"));
const rivers = riverSegments(geo);
const segIndex = buildSegIndex(geo);
const db = await openDb({
  wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
  graph: JSON.parse(read("web/data/graph.json")),
  queries: JSON.parse(read("agent/queries.json")),
});
const reports = [...new Map([...JSON.parse(read("tests/web/watch_feed.json")).reports, ...JSON.parse(read("web/data/reports.json")).reports]
  .map((r) => [r.incident_number, r])).values()];
const routes = reports.map((report) => ({ report, ...routeReport(report, segIndex) }));
const routed = routes.filter((r) => r.status === "routed");

test("streamIndex reads DEQ's index after the stream name", () => {
  assert.equal(streamIndex("Ellerbe Creek - 27-5-(0.3)"), "27-5-(0.3)");
  assert.equal(streamIndex("Hominy Swamp - 27-86-8"), "27-86-8");
  assert.equal(streamIndex("Haw River - 16-(1)"), "16-(1)");
  assert.equal(streamIndex(null), null);
  assert.equal(streamIndex("Unnamed tributary"), null);
});

test("only a Cape Fear index (16-, 17-, 18-) is routed; a 27- (Neuse) or 12- (Yadkin) report never is", () => {
  const other = routes.filter((r) => /^(27|12)-/.test(streamIndex(r.report.waterbody) ?? ""));
  assert.ok(other.length >= 10, `only ${other.length} Neuse or Yadkin reports in the fixture`);
  for (const r of other) assert.equal(r.status, "other basin", r.report.incident_number);
  for (const r of routed) assert.match(streamIndex(r.report.waterbody), /^1[678]-/);
  assert.ok(routed.length >= 5, `only ${routed.length} routed reports`);
});

for (const includeEmergency of [false, true]) {
  test(`watch_starts agrees with call_list_one_seg for all 700 utilities and every routed report (emergency ${includeEmergency})`, async () => {
    const starts = watchStartsParam(routed, rivers);
    const want = new Map(); // pwsid -> Map(report -> river km)
    for (const { report, snap } of routed) {
      const cl = await callListOne(db, { seg: snap.segId, comid: snap.comid }, { rivers, includeEmergency });
      for (const row of cl.rows) {
        if (!want.has(row.pwsid)) want.set(row.pwsid, new Map());
        want.get(row.pwsid).set(report.incident_number, row.riverKm);
      }
    }
    const utilities = JSON.parse(read("web/data/utilities.json"));
    assert.equal(utilities.length, 700);
    let pairs = 0;
    for (const u of utilities) {
      const got = new Map((await watchStarts(db, u.pwsid, starts, includeEmergency)).map((r) => [r.report, r.river_km]));
      const exp = want.get(u.pwsid) ?? new Map();
      assert.deepEqual([...got.keys()].sort(), [...exp.keys()].sort(), `${u.pwsid} ${u.name}`);
      for (const [n, km] of exp) assert.ok(Math.abs(got.get(n) - km) < 1e-6, `${u.pwsid} report ${n}: ${got.get(n)} km, list ${km} km`);
      pairs += got.size;
    }
    assert.ok(pairs > 0);
  });
}
