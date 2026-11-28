// The overflow watch's requests (wave 5 D, P1, step 2). DEQ's feed holds the names of the people who submitted
// and reported each record, so the snapshot script, the page module and the snapshot itself never name those
// fields, every request names its outFields, and the three lists of fields are one list.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { OUT_FIELDS, queryUrl, LAYER } from "../../web/watch.js";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const read = (p) => readFileSync(join(ROOT, p), "utf8");
const PERSONAL = /creator|editor|submitter|reporter|address|latest_comments/i;
const FILES = ["tools/watch_snapshot.py", "web/watch.js", "web/watch.html", "web/data/reports.json"];

test("no personal field name in the script, the page or the snapshot", () => {
  for (const f of FILES) assert.equal(read(f).match(PERSONAL), null, f);
});

test("every request names its outFields: the script's list, the page's list and the snapshot's are one list", () => {
  const py = read("tools/watch_snapshot.py");
  const pyFields = JSON.parse(py.match(/^OUT_FIELDS = (\[[\s\S]*?\])$/m)[1].replaceAll("\n", " "));
  assert.deepEqual(pyFields, OUT_FIELDS);
  assert.ok(py.includes('"outFields": ",".join(OUT_FIELDS)'), "the script's query does not use OUT_FIELDS");
  assert.ok(!/outFields[^\n]*\*/.test(py + read("web/watch.js")), "an outFields of *");
  const url = new URL(queryUrl(new Date("2026-11-28T12:00:00Z")));
  assert.equal(url.origin + url.pathname, LAYER);
  assert.deepEqual(url.searchParams.get("outFields").split(","), OUT_FIELDS);
  assert.equal(url.searchParams.get("where"), "start_date >= DATE '2026-08-30'");
  const snap = JSON.parse(read("web/data/reports.json"));
  assert.deepEqual(snap.out_fields, OUT_FIELDS);
  assert.ok(snap.reports.length > 0);
  for (const r of snap.reports) assert.deepEqual(Object.keys(r), OUT_FIELDS, r.incident_number);
});

test("the service worker keeps the watch for offline use", () => {
  const sw = read("web/sw.js");
  for (const f of ["watch.html", "watch.js", "data/reports.json"]) assert.ok(sw.includes(`"${f}"`), f);
});
