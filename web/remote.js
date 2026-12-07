// A Neo4j (or relate serve) over Bolt as a db the engine can walk: query(cypher, params) -> { rows, ms },
// and for an EXPLAIN also { plan: { root: { operator, children } } } in relate.plan/v1 names, so the engine's
// write-operator check reads Neo4j's plan the same way it reads relate-wasm's. copyIn reads a profile's labels
// and carried types into the tab in graph.json's shape, so openDb({graph}) loads it and every tool runs there.
// Read-only twice over: a statement with a write keyword is refused here, before it is sent, and every
// statement runs in a READ transaction. Credentials live in this closure only: never stored, logged or put in a URL.
// The driver loads on the first call, not with the page: neo4j-driver 6.3.2 (Apache-2.0, vendor/neo4j-driver/LICENSE),
// lib/browser/neo4j-web.esm.min.js from npm, sha256 97de062d8ed83fb9b29040b8b31b0aeee5da6a89126e6e7a106389d2d3c69f81.
import { keywordHit } from "./db.js";

const DRIVER = new URL("./vendor/neo4j-driver/neo4j-web.esm.min.js", import.meta.url).href;
const LOCAL = new Set(["localhost", "127.0.0.1", "[::1]"]);
export const HTTPS_ONLY = "This page is served over https, so it can only reach encrypted Neo4j addresses (neo4j+s:// or bolt+s://).";
export const UNREACHABLE = "Couldn't reach that address. Check that it's right and the database is running.";
// A page on the web reaching a server on this machine: relate serve turns a WebSocket from an Origin it wasn't
// told about away, and the driver sees that the same way as a closed port, so the line names both causes.
export const notLetIn = (origin) => `Couldn't reach that address from this page. If it's relate serve on this machine, check that it's running and was started with --ws-allow-origin ${origin} (tools/neo4j/serve.sh adds the hosted page's).`;
const LOOPBACK_PAGE = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/i;
/** The line for an address nothing answered at: the Origin flag only for this machine's server from a page on the web. */
export const unreachable = (host, pageOrigin) => (LOCAL.has(host) && pageOrigin && !LOOPBACK_PAGE.test(pageOrigin) ? notLetIn(pageOrigin) : UNREACHABLE);
export const COPY_CAP = 50 * 1024 * 1024;
const PAGE = 10000;

/** Refuses an address the page can't use; when it can, returns { host, encrypted }. pageProtocol is location.protocol. */
export function checkUri(uri, pageProtocol = globalThis.location?.protocol) {
  const m = /^(neo4j|bolt)(\+s)?:\/\/(\[[^\]]+\]|[^/:?#]+)/i.exec(String(uri).trim());
  if (!m) throw new Error("Give a Neo4j address that starts neo4j+s://, bolt+s://, neo4j:// or bolt://.");
  if (!m[2] && pageProtocol === "https:" && !LOCAL.has(m[3].toLowerCase())) throw new Error(HTTPS_ONLY);
  return { host: m[3].toLowerCase(), encrypted: !!m[2] };
}

/**
 * The driver's settings for an address. A plain address (no +s) is told encrypted: false: on an https page the
 * driver would otherwise try wss://, and relate serve has no TLS ("TLS ClientHello received but TLS is not
 * configured"). Chrome lets an https page open plain ws:// to this machine; checkUri keeps plain to localhost there.
 */
export function driverConfig(uri, pageProtocol = globalThis.location?.protocol) {
  return { disableLosslessIntegers: true, ...(checkUri(uri, pageProtocol).encrypted ? {} : { encrypted: false }) };
}

/** Neo4j's plan node -> relate.plan/v1's: operatorType "Create@neo4j" -> operator "Create", children likewise. */
export function planTree(p) {
  return { operator: String(p.operatorType).replace(/@.*$/, ""), children: (p.children ?? []).map(planTree) };
}

export async function openRemote({ uri, user, password, database = "neo4j", timeoutMs = 60000, pageOrigin = globalThis.location?.origin }) {
  const { host } = checkUri(uri);
  const neo4j = (await import(DRIVER)).default;
  const driver = neo4j.driver(uri.trim(), neo4j.auth.basic(user, password), driverConfig(uri));
  try {
    await driver.verifyConnectivity({ database });
  } catch (err) {
    await driver.close();
    // Nothing answered (closed port, wrong host, a database that is down): one plain line, not the driver's
    // WebSocket paragraph. A wrong password keeps the driver's own message.
    if (err?.code === "ServiceUnavailable") throw new Error(unreachable(host, pageOrigin));
    throw err;
  }
  return {
    async query(cypher, params = {}) {
      const word = keywordHit(cypher.replace(/^\s*EXPLAIN\b/i, ""));
      if (word) throw new Error(`Not sent: the statement has ${word}, and this connection only reads.`);
      const t = performance.now();
      const res = await driver.executeQuery(cypher, params,
        { database, routing: neo4j.routing.READ, transactionConfig: { timeout: timeoutMs } });
      const out = { rows: res.records.map((r) => r.toObject()), ms: performance.now() - t };
      if (res.summary.plan) out.plan = { root: planTree(res.summary.plan) };
      return out;
    },
    close: () => driver.close(),
  };
}

const tick = (name) => "`" + String(name).replace(/`/g, "``") + "`";
// Dates, times and points come back as driver objects; the tab's store keeps them as their Cypher text.
const plain = (v) => v === null || typeof v !== "object" ? v : Array.isArray(v) ? v.map(plain)
  : Object.getPrototypeOf(v) === Object.prototype ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, plain(x)])) : String(v);

/**
 * The profile's part of a remote graph, in web/data/graph.json's shape: the profile's labels (and the notice's),
 * each carried type between its two labels (and the notice's ABOUT and NAMED), nothing else. Read in pages of
 * 10,000 rows; past capBytes (50 MB) it stops with a plain message instead of filling the tab.
 */
export async function copyIn(remote, profile, { capBytes = COPY_CAP, onProgress } = {}) {
  const keys = Object.fromEntries(Object.entries(profile.nodes).map(([l, n]) => [l, n.key]));
  const pairs = profile.carries.map((c) => [c.type, c.from, c.to]);
  if (profile.notice) {
    const { label, about, named } = profile.notice;
    keys[label] ??= "id";
    pairs.push([about, label, profile.start.label], [named, label, profile.target]);
  }
  let bytes = 0;
  // ponytail: SKIP/LIMIT pages ordered by key; parallel relationships between the same two nodes could swap
  // across a page edge. Use a single cursor if that ever shows up.
  const pages = async (cypher, what) => {
    const out = [];
    for (let skip = 0; ; skip += PAGE) {
      const { rows } = await remote.query(`${cypher} SKIP ${skip} LIMIT ${PAGE}`);
      bytes += JSON.stringify(rows).length;
      if (bytes > capBytes) throw new Error(`This graph's ${what} and the rest of the profile's part come to more than ${Math.round(capBytes / 1048576)} MB, more than the tab will hold. Narrow the profile to fewer labels or types.`);
      for (const r of rows) out.push(r); // not push(...rows): no spread of a page into call arguments
      onProgress?.({ what, rows: out.length, bytes });
      if (rows.length < PAGE) return out;
    }
  };

  const graph = { version: 1, schema: { nodes: keys, rels: {} }, counts: { nodes: 0, relationships: 0 },
    load: { indexes: [], nodes: {}, rels: {} }, nodes: {}, rels: {} };
  for (const [label, key] of Object.entries(keys)) {
    const rows = await pages(`MATCH (n:${tick(label)}) WHERE n.${tick(key)} IS NOT NULL RETURN properties(n) AS p ORDER BY n.${tick(key)}`, label);
    graph.nodes[label] = rows.map((r) => plain(r.p));
    graph.load.indexes.push(`CREATE INDEX ${tick(`${label}_${key}`.toLowerCase())} IF NOT EXISTS FOR (n:${tick(label)}) ON (n.${tick(key)})`);
    graph.load.nodes[label] = `UNWIND $rows AS r CREATE (n:${tick(label)}) SET n = r`;
    graph.counts.nodes += rows.length;
  }
  const seen = new Set();
  for (const [type, from, to] of pairs) {
    if (seen.has(`${type}|${from}|${to}`)) continue;
    seen.add(`${type}|${from}|${to}`);
    // The engine finds a group by the part before ">" and its two labels, so a second label pair gets a suffix.
    const group = !(type in graph.schema.rels) ? type : !(`${type}>${to}` in graph.schema.rels) ? `${type}>${to}` : `${type}>${from}>${to}`;
    const a = `a.${tick(keys[from])}`, b = `b.${tick(keys[to])}`;
    const rows = await pages(`MATCH (a:${tick(from)})-[r:${tick(type)}]->(b:${tick(to)}) WHERE ${a} IS NOT NULL AND ${b} IS NOT NULL RETURN ${a} AS a, ${b} AS b, properties(r) AS p ORDER BY a, b`, type);
    graph.schema.rels[group] = [from, to];
    graph.rels[group] = rows.map((r) => ({ a: plain(r.a), b: plain(r.b), p: plain(r.p) }));
    graph.load.rels[group] = `UNWIND $rows AS r MATCH (a:${tick(from)} {${tick(keys[from])}: r.a}) MATCH (b:${tick(to)} {${tick(keys[to])}: r.b}) CREATE (a)-[x:${tick(type)}]->(b) SET x = r.p`;
    graph.counts.relationships += rows.length;
  }
  return graph;
}
