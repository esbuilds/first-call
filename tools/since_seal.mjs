// Since the seal, from Node: what web/sinceseal.js shows on watch.html, plus the store's hash, which the page
// can't check (it loads graph.json, not the .rl file). Routes DEQ's reports as watch.html does (web/watch.js
// routeReport, then checkSides) and prints {seal_date, seal_sha256, inputs, reports} as JSON. Writes nothing.
//   node tools/since_seal.mjs                     the sealed web/data/seal.json; one keyless read of DEQ's feed
//   node tools/since_seal.mjs --copy              DEQ's reports from web/data/reports.json instead: no request
//   node tools/since_seal.mjs --seal=PATH         a seal.json other than web/data/seal.json (a dry run's)
//   node tools/since_seal.mjs --provisional=DATE  seal = the inputs on disk now, dated DATE, with the seal.json's
//                                                 lists if there is one (none before the seal)
// Exits 1 when any sealed input differs. DEQ's feed is asked only for watch.js OUT_FIELDS: never reporter names.
import { readFileSync, existsSync } from "node:fs";
import { openDb } from "../web/db.js";
import { riverSegments } from "../web/calllist.js";
import { buildSegIndex } from "../web/snap.js";
import { queryUrl, routeReport, checkSides } from "../web/watch.js";
import { sinceSeal } from "../web/sinceseal.js";
import { ROOT, WASM, read, sha256, sealValues } from "./seal.mjs";

const arg = (name) => process.argv.find((a) => a.startsWith(`--${name}`));
const provisional = arg("provisional")?.split("=")[1];
const now = sealValues();
const sealPath = arg("seal")?.split("=")[1] ?? new URL("web/data/seal.json", ROOT);
const sealed = existsSync(sealPath) ? JSON.parse(readFileSync(sealPath)) : null;
const seal = provisional ? { date: provisional, ...now, outfalls: sealed?.outfalls ?? {}, reaches: sealed?.reaches ?? {} } : sealed;
if (!seal) throw new Error(`no seal at ${sealPath}`);

let reports;
if (arg("copy")) {
  reports = JSON.parse(read("web/data/reports.json")).reports;
} else {
  const res = await fetch(queryUrl(), { headers: { "User-Agent": "first-call-since-seal" }, signal: AbortSignal.timeout(60000) });
  const body = await res.json();
  if (!res.ok || body.error || !body.features || body.exceededTransferLimit) {
    console.error(`FAILED: DEQ's feed answered ${res.status} ${JSON.stringify(body).slice(0, 300)}`);
    process.exit(1);
  }
  reports = body.features.map((f) => f.attributes);
}

const graphBytes = read("web/data/graph.json");
const geo = JSON.parse(read("web/data/rivers.geojson"));
const rivers = riverSegments(geo), segIndex = buildSegIndex(geo);
const db = await openDb({ wasm: readFileSync(WASM), graph: JSON.parse(graphBytes), queries: JSON.parse(read("web/data/queries.json")) });
const routes = await checkSides(db, reports.map((report) => ({ report, ...routeReport(report, segIndex) })));
const out = await sinceSeal({ db, seal, routes, rivers, graphBytes, wasmVersion: now.relate_wasm });
out.inputs.unshift({ name: "store_sha256", sealed: seal.store_sha256, now: now.store_sha256, match: seal.store_sha256 === now.store_sha256 });

console.log(JSON.stringify({ seal_date: seal.date, seal_sha256: provisional ? "provisional" : sha256(readFileSync(sealPath)),
  inputs: out.inputs, reports: out.reports }, null, 1));
const bad = out.inputs.filter((i) => !i.match).map((i) => i.name);
console.error(`${reports.length} reports read; ${routes.filter((r) => r.status === "routed").length} routed; ` +
  `${out.reports.length} started after ${seal.date} ET and are upstream of an intake.`);
if (bad.length) {
  console.error(`FAILED: not the sealed ${bad.join(", ")}`);
  process.exit(1);
}
