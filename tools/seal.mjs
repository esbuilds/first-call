// The seal: what determines every call list the page can draw, hashed, plus every list itself.
//   node tools/seal.mjs [--out DIR] [--date YYYY-MM-DD]
// writes DIR/web/data/seal.json (DIR defaults to the repo): the hashes of the store, graph.json, the
// call_list_one and call_list_one_seg statements, the relate-wasm version, and one list_sha256 (web/sinceseal.js
// listSha256) for each of the 759 outfalls sweep.json counts (call_list_one) and for each of the 6,521 reaches
// (reachList: call_list_one_seg from the reach's upstream end). Each outfall list's size is checked against
// sweep.json's counts first. Then DIR/eval/lists/SEAL.md: those values, seal.json's SHA-256 and sweep.json's
// counts. Writing into the repo (no --out), it also sets watch.html's data-seal-date, which tells the page when to
// fetch seal.json; it stops before computing anything if that attribute isn't there exactly once.
// Stamp SEAL.md with `.venv/bin/ots stamp eval/lists/SEAL.md` (docs/proof.md).
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

export const ROOT = new URL("../", import.meta.url);
export const read = (p) => readFileSync(new URL(p, ROOT));
export const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");
const require = createRequire(import.meta.url);
export const WASM = require.resolve("@relate/relate-wasm/relate_bg.wasm");

/** The sealed inputs as they are on disk now. */
export function sealValues() {
  const queries = JSON.parse(read("web/data/queries.json"));
  return {
    store_sha256: sha256(read("store/first-call.rl")),
    graph_sha256: sha256(read("web/data/graph.json")),
    call_list_one_sha256: sha256(queries.call_list_one),
    call_list_one_seg_sha256: sha256(queries.call_list_one_seg),
    relate_wasm: JSON.parse(readFileSync(new URL("package.json", `file://${WASM}`))).version,
  };
}

async function main() {
  const arg = (name) => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : undefined; };
  const out = arg("out") ? pathToFileURL(arg("out").replace(/\/?$/, "/")) : ROOT;
  const date = arg("date") ?? new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });
  const { openDb } = await import("../web/db.js");
  const { callListOne, riverSegments } = await import("../web/calllist.js");
  const { listSha256, reachList } = await import("../web/sinceseal.js");

  const WATCH = new URL("web/watch.html", ROOT), SEAL_DATE = /data-seal-date="[^"]*"/g;
  const watch = out === ROOT ? readFileSync(WATCH, "utf8") : null;
  if (watch !== null && watch.match(SEAL_DATE)?.length !== 1) throw new Error("web/watch.html needs exactly one data-seal-date attribute");

  const values = sealValues();
  const graphBytes = read("web/data/graph.json");
  const sweep = JSON.parse(read("web/data/sweep.json"));
  if (sweep.graph_sha256 !== values.graph_sha256) throw new Error("sweep.json is not from this graph.json; run make store");
  const geo = JSON.parse(read("web/data/rivers.geojson"));
  const rivers = riverSegments(geo);
  const db = await openDb({ wasm: readFileSync(WASM), graph: JSON.parse(graphBytes), queries: JSON.parse(read("web/data/queries.json")) });

  const t0 = performance.now();
  const outfalls = {}, bad = [];
  for (const o of sweep.outfalls) {
    const { rows } = await callListOne(db, o.id);
    const river = rows.filter((r) => r.kind === "intake").length;
    if (river !== o.river || rows.length - river !== o.buyers) bad.push(`${o.id}: ${river}+${rows.length - river}, sweep ${o.river}+${o.buyers}`);
    outfalls[o.id] = await listSha256(rows);
  }
  if (bad.length) throw new Error(`${bad.length} outfall lists differ from sweep.json:\n${bad.slice(0, 10).join("\n")}`);
  const t1 = performance.now();
  const reaches = {};
  for (const id of [...rivers.keys()].sort()) reaches[id] = await listSha256((await reachList(db, rivers, id)).rows);
  const t2 = performance.now();

  const seal = { date, ...values, outfalls, reaches };
  const json = JSON.stringify(seal) + "\n";
  mkdirSync(new URL("web/data/", out), { recursive: true });
  mkdirSync(new URL("eval/lists/", out), { recursive: true });
  writeFileSync(new URL("web/data/seal.json", out), json);
  if (watch !== null) writeFileSync(WATCH, watch.replace(SEAL_DATE, `data-seal-date="${date}"`));

  const keys = { date, sealed_at: new Date().toISOString().slice(0, 19) + "Z", ...values,
    seal_json_sha256: sha256(json), outfall_lists: Object.keys(outfalls).length, reach_lists: Object.keys(reaches).length };
  const md = `# The seal: every call list the graph gives

Sealed ${date}. A call list is a deterministic function of the graph, the statement and the start, so these
hashes fix every list the page can draw. \`web/data/seal.json\` (its SHA-256 is below) holds one \`list_sha256\`
for each of the ${keys.outfall_lists} outfalls and each of the ${keys.reach_lists.toLocaleString("en-US")} reaches: SHA-256 of the list's
PWSIDs, sorted, one per line, with a trailing newline. This file is stamped with OpenTimestamps
(\`SEAL.md.ots\`). How to check it: [docs/proof.md](../../docs/proof.md).

\`\`\`text
${Object.entries(keys).map(([k, v]) => `${k}: ${v}`).join("\n")}
\`\`\`

## The ${sweep.outfalls.length} outfall lists, counted (web/data/sweep.json)

River systems draw from the river below the outfall; buyers buy water from them, up to three sales deep.

| Outfall | River systems | Their people served | Buyers | Their people served |
|---|---:|---:|---:|---:|
${sweep.outfalls.map((o) => `| ${o.id} | ${o.river} | ${o.river_people} | ${o.buyers} | ${o.buyer_people} |`).join("\n")}
`;
  writeFileSync(new URL("eval/lists/SEAL.md", out), md);
  console.log(`sealed ${keys.outfall_lists} outfall lists (${((t1 - t0) / 1000).toFixed(0)} s) and ${keys.reach_lists} reach lists ` +
    `(${((t2 - t1) / 1000).toFixed(0)} s); seal.json ${json.length.toLocaleString("en-US")} bytes, sha256 ${keys.seal_json_sha256}`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main();
