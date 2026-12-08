// W7 step 9: "Since the seal" on watch.html. The words for each state, the row, and (when C7's web/sinceseal.js is in
// the tree) the whole path on a provisional Nov 8 seal with the committed Nov 28 copy standing in for the live read,
// so nothing here asks DEQ's feed. The page itself reads the feed only when data-seal-date carries a date.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { sinceText, sinceRow, shortHash, PROOF, routeReport, checkSides } from "../../web/watch.js";

const ROOT = new URL("../../", import.meta.url);
const read = (p) => readFileSync(new URL(p, ROOT));
const SEAL = "2026-11-08", READ = Date.parse("2026-11-28T15:44:00Z");
const H = (c) => c.repeat(64);
const row = { record: "202601886", started: "2026-11-22T20:18:00.000Z", stream: "Thorntons Creek - 18-19", county: "Harnett",
  volume: 900, volume_waterbody: 500, lat: 35.406621, lon: -78.680628, seg: "s8845551", systems: 33, intake_systems: 7, buyers: 26,
  reach_systems: 33, reach_sha256: H("b"), sealed_sha256: H("b"), match: true, outfalls: [] };

test("watch.html carries data-seal-date exactly once, on #since, empty or a date", () => {
  const html = read("web/watch.html").toString();
  const all = [...html.matchAll(/data-seal-date="([^"]*)"/g)];
  assert.equal(all.length, 1);
  assert.match(all[0][1], /^(\d{4}-\d{2}-\d{2})?$/);
  assert.match(html, /<section id="since" data-seal-date="[^"]*" hidden>/);
});

test("the section's words: feed down, an input off the seal, nothing since, one, several", () => {
  assert.deepEqual(sinceText({ seal: SEAL, failed: true }), { head: null, link: false,
    lines: ["The graph was sealed Nov 8, 2026. DEQ's feed didn't answer just now, so reports since then aren't listed; Refresh from DEQ to try again."] });
  const off = { ok: false, reports: [], inputs: [{ name: "graph_sha256", sealed: H("a"), now: H("a"), match: true },
    { name: "relate_wasm", sealed: "1.6.0", now: "1.6.1", match: false }] };
  assert.deepEqual(sinceText({ seal: SEAL, readMs: READ, result: off }), { head: null, link: true,
    lines: ["This page's relate_wasm doesn't match the seal (sealed 1.6.0, here 1.6.1), so no list here is checked against it."] });
  assert.deepEqual(sinceText({ seal: SEAL, readMs: READ, result: { ok: true, inputs: [], reports: [] } }).lines,
    ["No report that started after Nov 8, 2026 has been upstream of a drinking water intake, in DEQ's feed as read Nov 28, 2026, 10:44 AM ET."]);
  const one = sinceText({ seal: SEAL, readMs: READ, result: { ok: true, inputs: [], reports: [row] } });
  assert.equal(one.head, "One reported overflow that started after Nov 8, 2026 was upstream of a drinking water intake");
  assert.deepEqual(one.lines, ["From DEQ's feed as read Nov 28, 2026, 10:44 AM ET. Each call list below comes from a graph sealed on Nov 8, 2026, before the report was filed. How the seal works:"]);
  assert.equal(sinceText({ seal: SEAL, readMs: READ, result: { ok: true, inputs: [], reports: [row, row, row] } }).head,
    "Three reported overflows that started after Nov 8, 2026 were upstream of a drinking water intake");
  assert.equal(PROOF, "https://github.com/esbuilds/first-call/blob/main/docs/proof.md");
});

test("a row: the call list from the point, both hashes in 12 digits, the extra line only when the counts differ", () => {
  const v = sinceRow(row);
  assert.deepEqual(v.cells, ["202601886", "Nov 22, 2026", "Thorntons Creek - 18-19, Harnett", "900 gal total, 500 gal reaching surface water",
    "33 systems: 7 with an intake downstream, 26 that buy water from them", "its reach's list bbbbbbbbbbbb, sealed bbbbbbbbbbbb: matched"]);
  assert.equal(v.extra, null);
  const w = sinceRow({ ...row, reach_systems: 34, sealed_sha256: null, match: false });
  assert.equal(w.cells[5], "its reach's list bbbbbbbbbbbb, sealed none: not matched");
  assert.equal(w.extra, "Call list from the report's point: 33 systems; sealed list for its reach: 34.");
  assert.equal(shortHash("1.6.0"), "1.6.0");
});

const C7 = existsSync(new URL("web/sinceseal.js", ROOT));
test("on a provisional Nov 8 seal and the Nov 28 copy: every input matches, each reach list matches, and the words follow", { skip: !C7 && "web/sinceseal.js (C7) is not in this tree yet" }, async () => {
  const m = await import(new URL("web/sinceseal.js", ROOT));
  const { openDb } = await import(new URL("web/db.js", ROOT));
  const { riverSegments } = await import(new URL("web/calllist.js", ROOT));
  const { buildSegIndex } = await import(new URL("web/snap.js", ROOT));
  const graphBytes = read("web/data/graph.json"), queries = JSON.parse(read("web/data/queries.json"));
  const geo = JSON.parse(read("web/data/rivers.geojson")), rivers = riverSegments(geo), segIndex = buildSegIndex(geo);
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(graphBytes), queries });
  const wasmVersion = JSON.parse(read("web/vendor/relate-wasm/package.json")).version;
  const sha = (x) => createHash("sha256").update(x).digest("hex");
  const routes = await checkSides(db, JSON.parse(read("web/data/reports.json")).reports.map((report) => ({ report, ...routeReport(report, segIndex) })));
  const after = m.afterSeal(routes, SEAL);
  assert.ok(after.length > 0);
  const reaches = {};
  for (const { snap } of after) reaches[snap.segId] = await m.listSha256((await m.reachList(db, rivers, snap.segId)).rows);
  const seal = { date: SEAL, graph_sha256: sha(graphBytes), call_list_one_sha256: sha(queries.call_list_one),
    call_list_one_seg_sha256: sha(queries.call_list_one_seg), relate_wasm: wasmVersion, outfalls: {}, reaches };
  const result = await m.sinceSeal({ db, seal, routes, rivers, graphBytes, wasmVersion });
  assert.ok(result.ok && result.reports.length > 0 && result.reports.every((r) => r.match));
  assert.equal(result.reports.find((r) => r.record === "202601886")?.systems, 33);
  assert.match(sinceText({ seal: SEAL, readMs: READ, result }).head, /^\w+ reported overflows? that started after Nov 8, 2026 (was|were) upstream of a drinking water intake$/);
  const off = await m.sinceSeal({ db, seal: { ...seal, relate_wasm: "1.5.0" }, routes, rivers, graphBytes, wasmVersion });
  assert.equal(off.ok, false);
  assert.deepEqual(sinceText({ seal: SEAL, readMs: READ, result: off }).lines,
    [`This page's relate_wasm doesn't match the seal (sealed 1.5.0, here ${wasmVersion}), so no list here is checked against it.`]);
});
