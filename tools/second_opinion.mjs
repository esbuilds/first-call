// Second Opinion from Node: the Asheboro call list, every hop checked against EPA SDWIS and USGS NLDI with
// the page's own functions (web/second.js).
//   node tools/second_opinion.mjs            live EPA (one call per seller, 8 in flight), NLDI from the disk cache
//   node tools/second_opinion.mjs --cached   EPA from the disk cache too: no requests
//   node tools/second_opinion.mjs --record   --cached, then write web/data/second-opinion.json (the page's fallback)
// It also checks two other lists the page can show, for tools/check_second.py to compare with: Asheboro with the
// sale record most rows rest on struck (?cut=), and the tour's storm box (29 major outfalls; USGS is asked from
// the start most rows share, one NLDI request the first time, cached after).
// Every response is cached in data/raw/second/. NLDI is fetched only when its cache file is missing: robots.txt
// disallows crawlers under /nldi/linked-data/ and the wave allows 10 NLDI requests in all.
import { readFileSync, writeFileSync, mkdirSync, existsSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { openDb } from "../web/db.js";
import { check, madeUpSale, checkMadeUp, trimEpa } from "../web/second.js";
import { callListOne, callListMany, restsOn } from "../web/calllist.js";

const ROOT = new URL("../", import.meta.url);
const CACHE = new URL("data/raw/second/", ROOT);
mkdirSync(CACHE, { recursive: true });
const START = "NC0026123001";
const record = process.argv.includes("--record");
const cached = record || process.argv.includes("--cached");

const require = createRequire(import.meta.url);
const db = await openDb({
  wasm: readFileSync(require.resolve("@relate/relate-wasm/relate_bg.wasm")),
  graph: JSON.parse(readFileSync(new URL("web/data/graph.json", ROOT))),
  queries: JSON.parse(readFileSync(new URL("agent/queries.json", ROOT))),
});
const { rows } = await db.query(db.queries.call_list_one, { start_id: START, include_emergency: false, max_sales: 3 });
const startComid = db.graph.nodes.Outfall.find((o) => o.id === START).comid;

// fetch for check(): EPA through the disk cache (live unless --cached), NLDI from disk once fetched.
const lat = [];
const cacheFile = (url) => {
  const m = url.match(/SELLER_PWSID\/(\w+)\//) ?? [];
  const n = url.match(/comid\/(\d+)\/navigation\/DD\/flowlines\?distance=(\d+)/) ?? [];
  return new URL(m[1] ? `epa_${m[1]}.json` : `nldi_dd_${n[1]}_${n[2]}km.json`, CACHE);
};
async function fetchImpl(url, opts) {
  const file = cacheFile(url);
  const nldi = url.includes("/nldi/");
  if ((cached || nldi) && existsSync(file)) return new Response(readFileSync(file));
  if (cached) throw new Error(`not cached: ${url}`);
  const t = performance.now();
  const r = await fetch(url, { ...opts, headers: { origin: "http://127.0.0.1:8961" } });
  const body = await r.text();
  if (!nldi) lat.push(performance.now() - t);
  if (r.ok) writeFileSync(file, body);
  return new Response(body, { status: r.status });
}

const t0 = performance.now();
const res = await check({ rows, graph: db.graph, fetchImpl, live: true });
const wall = performance.now() - t0;
const fake = madeUpSale(rows, res.hops, db.graph);
const fakeRes = await checkMadeUp(fake, { fetchImpl, live: true });

const riverOk = res.hops.filter((h) => h.kind === "river").length - res.differs.filter((d) => d.hop.kind === "river").length;
console.log(`${rows.length} rows; ${res.river} river hops, ${res.sale} sale hops from ${res.sellers.length} sellers; NLDI walk ${res.km} km`);
console.log(`sale hops match EPA: ${res.sale - res.differs.filter((d) => d.hop.kind === "sale").length} of ${res.sale}`);
console.log(`river hops match USGS: ${riverOk} of ${res.river}`);
console.log(`all hops: ${res.matched} of ${res.hops.length}; not answered ${res.unanswered}`);
const pct = (q) => { const s = [...lat].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.ceil(q * s.length) - 1)].toFixed(0); };
if (lat.length) console.log(`EPA latency over ${lat.length} calls, ${8} in flight: p50 ${pct(0.5)} ms, p95 ${pct(0.95)} ms, wall ${wall.toFixed(0)} ms`);
console.log(`made-up sale ${fake.buyer} from ${fake.seller}: on EPA's record ${fakeRes.onRecord}`);
console.log(`differences (${res.differs.length}):`);
for (const d of res.differs) console.log(`  ${d.hop.key}: ${d.says}`);

// The other lists. Strike: the sale record most buyer rows rest on, ties to the lower "buyer>seller".
const full = await callListOne(db, START);
const rests = await restsOn(db, full);
const cut = [...rests.carried].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1))[0][0];
const BOX = [35.5, -80.3, 36.4, -78.8]; // s, w, n, e: tools/check_tour.py's storm stop
const ids = (await db.query(db.queries.outfall_picker)).rows
  .filter((o) => o.major && o.lat >= BOX[0] && o.lat <= BOX[2] && o.lon >= BOX[1] && o.lon <= BOX[3]).map((o) => o.id).sort();
const views = {};
for (const [name, list, extra] of [["cut", await callListOne(db, START, { cut: [cut] }), { cut }],
  ["storm", await callListMany(db, ids), { box: BOX.join(","), starts: ids.length }]]) {
  const r = await check({ rows: list.rows, graph: db.graph, fetchImpl, live: true });
  views[name] = { ...extra, rows: list.rows.length, hops: r.hops.length - r.skipped, matched: r.matched, skipped: r.skipped,
    sources: r.sources, source: r.source, sellers: r.sellers.length, differs: r.differs.length, unanswered: r.unanswered };
  console.log(`${name}: ${JSON.stringify(views[name])}`);
}

if (record) {
  const nldiFile = cacheFile(`comid/${startComid}/navigation/DD/flowlines?distance=${res.km}`);
  const nldi = JSON.parse(readFileSync(nldiFile));
  const out = {
    note: "EPA SDWIS and USGS NLDI responses for the Asheboro default, recorded once by tools/second_opinion.mjs --record. EPA rows trimmed to CC rows and the fields the check reads; NLDI to its comids.",
    recorded: statSync(nldiFile).mtime.toISOString().slice(0, 10),
    start: START,
    expect: { hops: res.hops.length, matched: res.matched, river: res.river, sale: res.sale, sellers: res.sellers.length, differs: res.differs.length,
      made_up: { buyer: fake.buyer, seller: fake.seller, on_record: fakeRes.onRecord }, views },
    nldi: { comid: startComid, km: res.km, comids: [...new Set(nldi.features.map((f) => Number(f.properties.nhdplus_comid)))].sort((a, b) => a - b) },
    epa: Object.fromEntries(res.sellers.map((s) => [s, trimEpa(res.epaRows.get(s))])),
  };
  writeFileSync(new URL("web/data/second-opinion.json", ROOT), JSON.stringify(out) + "\n");
  console.log(`wrote web/data/second-opinion.json, recorded ${out.recorded}`);
}
