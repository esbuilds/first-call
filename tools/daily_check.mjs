// The daily Source check: the page's own check (web/second.js check()) on Asheboro's call list, from Node.
// Sale hops go to EPA SDWIS live, one call per seller, IN_FLIGHT at a time, the page's limit.
// River hops are checked against USGS NLDI's answer recorded in web/data/second-opinion.json: robots.txt
// disallows automated clients under /nldi/linked-data/, so a scheduled job never calls it (the page does, on a press).
// Writes web/data/checked.json, and the same JSON into web/index.html's <script type="application/json"
// id="checked"> block (read at first paint), only when every hop matches and every EPA answer was live;
// otherwise exits 1 and writes nothing. Nothing else in index.html is touched; no block, no write.
//   node tools/daily_check.mjs           check, then write both
//   node tools/daily_check.mjs --dry     check and print the JSON, write nothing
import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { openDb } from "../web/db.js";
import { callListOne } from "../web/calllist.js";
import { check } from "../web/second.js";

const ROOT = new URL("../", import.meta.url);
const START = "NC0026123001";
const read = (p) => readFileSync(new URL(p, ROOT));
const require = createRequire(import.meta.url);
const wasmPkg = require.resolve("@relate/relate-wasm/relate_bg.wasm");
const dry = process.argv.includes("--dry");

// Checked before any request, so a page without the block costs EPA nothing.
const INDEX = new URL("web/index.html", ROOT);
const BLOCK = /(<script type="application\/json" id="checked">)([\s\S]*?)(<\/script>)/g;
const html = readFileSync(INDEX, "utf8");
const blocks = html.match(BLOCK)?.length ?? 0;
if (blocks !== 1 && !dry) {
  console.error(`FAILED: web/index.html has ${blocks} checked blocks, not 1. Nothing written.`);
  process.exit(1);
}

const db = await openDb({
  wasm: readFileSync(wasmPkg),
  graph: JSON.parse(read("web/data/graph.json")),
  queries: JSON.parse(read("web/data/queries.json")),
});
const { rows } = await callListOne(db, START);

const rec = JSON.parse(read("web/data/second-opinion.json"));
const nldi = { features: rec.nldi.comids.map((c) => ({ properties: { nhdplus_comid: String(c) } })) };
async function fetchImpl(url, opts) {
  if (url.includes("/nldi/")) {
    // Only the recorded walk: same start reach and at least as far as the check asks.
    const [, comid, km] = url.match(/comid\/(\d+)\/.*distance=(\d+)/);
    if (Number(comid) !== rec.nldi.comid || Number(km) > rec.nldi.km) throw new Error(`no recorded NLDI walk for ${url}`);
    return new Response(JSON.stringify(nldi));
  }
  return fetch(url, opts);
}

const res = await check({ rows, graph: db.graph, fetchImpl, live: true });
const sale = res.hops.filter((h) => h.kind === "sale").length;
const out = {
  date: new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" }), // the day in NC, as the agencies date it
  matched: res.matched,
  total: res.hops.length,
  store_sha256: createHash("sha256").update(read("store/first-call.rl")).digest("hex"),
  relate_wasm: JSON.parse(readFileSync(new URL("package.json", `file://${wasmPkg}`))).version,
  start: START,
  systems: rows.length,
  sale: { matched: sale - res.differs.filter((d) => d.hop.kind === "sale").length, total: sale, epa: "live" },
  river: { matched: res.river - res.differs.filter((d) => d.hop.kind === "river").length, total: res.river, usgs: `recorded ${rec.recorded}` },
};
const ok = res.matched === res.hops.length && !res.differs.length && !res.unanswered && !res.skipped
  && res.from.epa.live === res.sellers.length;
console.log(JSON.stringify(out, null, 2));
for (const d of res.differs) console.error(`differs: ${d.hop.key}: ${d.says}`);
if (!ok) {
  console.error(`FAILED: ${res.matched} of ${res.hops.length} matched; ${res.unanswered} unanswered; EPA live ${res.from.epa.live} of ${res.sellers.length}. Nothing written.`);
  process.exit(1);
}
if (dry) process.exit(0);
const text = JSON.stringify(out, null, 2) + "\n";
writeFileSync(new URL("web/data/checked.json", ROOT), text);
// "</" can't end the script early (pipeline/saved_answer.py does the same).
writeFileSync(INDEX, html.replace(BLOCK, (_, open, __, close) => open + "\n" + text.replaceAll("</", "<\\/") + close));
