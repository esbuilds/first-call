// The parity table in docs/neo4j.md: the page's 29 statements for Asheboro, and the general engine's walk, on
// relate-wasm (the reference), Relate over Bolt, Neo4j as written and Neo4j with the barrier line (barrier.mjs).
// Each cell says same or what differs; no timings. Writes the table between the parity markers in docs/neo4j.md.
//
//   node tools/neo4j/parity.mjs <env file> [--timeout 60] [--relate-port 9011]
//
// The env file is push.sh's (NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE; NEO4J_BOLT_URI, default
// bolt://127.0.0.1:7687). Run push.sh first. Relate is served here, read-only, with a throwaway password.
import { readFileSync, writeFileSync } from "node:fs";
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { openDb } from "../../web/db.js";
import { openRemote } from "../../web/remote.js";
import { reach } from "../../web/engine.js";
import { loadProfile } from "../../web/profile.js";
import { addBarrier } from "./barrier.mjs";
import { parityCases, canon } from "./cases.mjs";

const root = new URL("../../", import.meta.url);
const read = (p) => readFileSync(new URL(p, root), "utf8");
const arg = (name, dflt) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : dflt; };
const env = Object.fromEntries(readFileSync(process.argv[2], "utf8").split("\n").filter((l) => /^\w+=/.test(l)).map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]));
const TIMEOUT_S = Number(arg("--timeout", 60)), PORT = Number(arg("--relate-port", 9011));
const neo4j = (await import(new URL("web/vendor/neo4j-driver/neo4j-web.esm.min.js", root).href)).default;

const queries = JSON.parse(read("agent/queries.json"));
const ids = JSON.parse(read("web/data/claims.json")).ids;
const nc = loadProfile(JSON.parse(read("web/data/examples/nc-water/profile.json")));
const wasm = await openDb({ wasm: readFileSync(new URL("web/vendor/relate-wasm/relate_bg.wasm", root)),
  graph: JSON.parse(read("web/data/graph.json")), queries });
const cases = await parityCases(wasm, queries, ids);

// Relate over Bolt, read-only, on this run's own port and password.
const pw = randomBytes(12).toString("hex");
const serve = spawn("relate", ["serve", "-d", new URL("store/first-call.rl", root).pathname, "--read-only", "--bolt", String(PORT)],
  { env: { ...process.env, RELATE_AUTH: `neo4j:${pw}` }, stdio: ["ignore", "pipe", "pipe"] });
await new Promise((ok, no) => {
  let seen = "";
  const look = (b) => { seen += b; if (seen.includes("Bolt enabled")) ok(); };
  serve.stdout.on("data", look); serve.stderr.on("data", look);
  serve.on("exit", (c) => no(new Error(`relate serve exited (${c}): ${seen}`)));
});

const targets = {
  relate: { uri: `bolt://127.0.0.1:${PORT}`, user: "neo4j", password: pw },
  neo4j: { uri: env.NEO4J_BOLT_URI ?? "bolt://127.0.0.1:7687", user: env.NEO4J_USERNAME, password: env.NEO4J_PASSWORD, database: env.NEO4J_DATABASE ?? "neo4j" },
};
const drivers = Object.fromEntries(Object.entries(targets).map(([k, t]) =>
  [k, neo4j.driver(t.uri, neo4j.auth.basic(t.user, t.password), { disableLosslessIntegers: true })]));
const server = await drivers.neo4j.getServerInfo();
const heap = (await drivers.neo4j.executeQuery("SHOW SETTINGS YIELD name, value WHERE name = 'server.memory.heap.max_size' RETURN value",
  {}, { database: targets.neo4j.database })).records[0]?.get("value");

const deepSort = (v) => Array.isArray(v) ? v.map(deepSort).sort((a, b) => JSON.stringify(a) < JSON.stringify(b) ? -1 : 1)
  : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, deepSort(x)])) : v;

/** "same", or what differs between rows a (target) and the reference rows b. */
function verdict(a, b) {
  if (canon(a) === canon(b)) return "same";
  const A = JSON.parse(canon(a)), B = JSON.parse(canon(b));
  if (A.length !== B.length) return `differs: ${A.length} rows`;
  const s = (rows) => JSON.stringify(rows.map((r) => JSON.stringify(r)).sort());
  if (s(A) === s(B)) return "differs: row order";
  const inner = new Set(), rowsHit = new Set();
  A.forEach((r, i) => Object.keys(r).forEach((k) => {
    if (JSON.stringify(r[k]) !== JSON.stringify(B[i][k]) && JSON.stringify(deepSort(r[k])) === JSON.stringify(deepSort(B[i][k]))) { inner.add(k); rowsHit.add(i); }
  }));
  if (JSON.stringify(deepSort(A)) === JSON.stringify(deepSort(B)) && inner.size)
    return `differs: list order inside \`${[...inner].join("`, `")}\` in ${rowsHit.size} rows`;
  if ("score" in (A[0] ?? {})) {
    const ids = (rows) => JSON.stringify(rows.map((r) => r.id).sort());
    if (ids(A) === ids(B)) return "differs: fulltext scores, and the order they give";
  }
  const cols = new Set();
  A.forEach((r, i) => Object.keys(r).forEach((k) => { if (JSON.stringify(r[k]) !== JSON.stringify(B[i][k])) cols.add(k); }));
  return `differs: values in \`${[...cols].join("`, `")}\``;
}

async function run(target, cypher, params) {
  try {
    const res = await drivers[target].executeQuery(cypher, params,
      { database: targets[target].database, routing: neo4j.routing.READ, transactionConfig: { timeout: TIMEOUT_S * 1000 } });
    return { rows: res.records.map((r) => r.toObject()) };
  } catch (e) {
    if (/Timed?Out|timeout|terminated/i.test(`${e.code} ${e.message}`)) return { timeout: true };
    return { error: `${e.code ?? ""} ${String(e.message).split("\n")[0]}`.trim() };
  }
}
const cell = (r, ref) => r.timeout ? `timeout at ${TIMEOUT_S} s` : r.error ? `error: ${r.error.slice(0, 120)}` : verdict(r.rows, ref);

const table = [];
for (const [name, q, p] of cases) {
  const ref = (await wasm.query(q, p)).rows;
  const barred = addBarrier(q);
  const row = { name, n: ref.length };
  row.relate = cell(await run("relate", q, p), ref);
  row.written = cell(await run("neo4j", q, p), ref);
  row.barrier = barred === q ? "no shortest-path line" : cell(await run("neo4j", barred, p), ref);
  console.log(`${name}: ${row.n} | ${row.relate} | ${row.written} | ${row.barrier}`);
  table.push(row);
}

// The general engine's walk: one hop per statement, no shortest-path step, through the same db adapter.
const keyed = (rows) => rows.map(({ key, depth, kind }) => ({ key, depth, kind }));
const refWalk = keyed((await reach(wasm, nc, ids.asheboro)).rows);
const walk = { name: "`reach` (the general engine, NC profile)", n: refWalk.length, barrier: "no shortest-path line" };
for (const [col, t] of [["relate", "relate"], ["written", "neo4j"]]) {
  const db = await openRemote({ ...targets[t], timeoutMs: TIMEOUT_S * 1000 });
  try { walk[col] = verdict(keyed((await reach(db, nc, ids.asheboro)).rows), refWalk); }
  catch (e) { walk[col] = `error: ${String(e.message).split("\n")[0].slice(0, 120)}`; }
  await db.close();
}
console.log(`${walk.name}: ${walk.n} | ${walk.relate} | ${walk.written}`);

const same = (col) => table.filter((r) => (col === "barrier" && r.barrier.startsWith("no ") ? r.written : r[col]) === "same").length;
const date = new Date().toISOString().slice(0, 10);
const lines = [
  `Run on ${date} by \`tools/neo4j/parity.mjs\`: ${server.agent} (heap ${heap}), Relate CLI over Bolt with \`--read-only\`, relate-wasm 1.5.0 in Node as the reference. Statement timeout ${TIMEOUT_S} s on both Bolt targets. Rows are compared after rounding floats to 9 digits.`,
  "",
  "| Statement | relate-wasm rows | Relate over Bolt | Neo4j as written | Neo4j with the barrier line |",
  "|---|---|---|---|---|",
  ...table.map((r) => `| \`${r.name}\` | ${r.n} | ${r.relate} | ${r.written} | ${r.barrier} |`),
  `| ${walk.name} | ${walk.n} | ${walk.relate} | ${walk.written} | ${walk.barrier} |`,
  "",
  `Same rows as relate-wasm, of the ${table.length} statements: Relate over Bolt ${same("relate")}, Neo4j as written ${same("written")}, Neo4j with the barrier line ${same("barrier")} (a statement with no shortest-path line counts as written). The engine's walk: ${walk.n} rows, ${walk.written} on Neo4j.`,
];
const docPath = new URL("docs/neo4j.md", root);
const doc = readFileSync(docPath, "utf8");
const [head, rest] = doc.split("<!-- parity:start -->");
writeFileSync(docPath, `${head}<!-- parity:start -->\n${lines.join("\n")}\n<!-- parity:end -->${rest.split("<!-- parity:end -->")[1]}`);
console.log(`\nwrote the table to docs/neo4j.md (${same("relate")} / ${same("written")} / ${same("barrier")} of ${table.length})`);

for (const d of Object.values(drivers)) await d.close();
serve.kill();
process.exit(0);
