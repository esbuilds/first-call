// The in-browser (or Node) database: relate-wasm loaded from graph.json's own load statements.
// Db interface: db.query(cypher, params?) -> Promise<{rows, ms}>, plus db.queries (agent/queries.json).
import init, { initSync, RelateDb } from "./vendor/relate-wasm/relate.js";

const BATCH = 5000; // same batch size as pipeline/build_store.py

// A failed fetch names the file, whether the server answered with an error or never answered.
async function fetchOk(url, what) {
  let r;
  try {
    r = await fetch(url);
  } catch (err) {
    throw new Error(`Could not load ${what}: ${err.message}`);
  }
  if (!r.ok) throw new Error(`Could not load ${what}: ${r.status}`);
  return r;
}

/**
 * opts.wasm: wasm bytes (Node tests). Omitted in the browser: fetched from vendor/relate-wasm/.
 * opts.graph: parsed graph.json. Omitted in the browser: fetched from data/graph.json.
 * opts.queries: parsed agent/queries.json. Omitted in the browser: fetched from data/queries.json (a copy of agent/queries.json).
 */
export async function openDb(opts = {}) {
  if (opts.wasm) initSync({ module: opts.wasm });
  else {
    const wasm = await fetchOk(new URL("./vendor/relate-wasm/relate_bg.wasm", import.meta.url), "vendor/relate-wasm/relate_bg.wasm");
    await init({ module_or_path: wasm });
  }
  const graph = opts.graph ?? (await (await fetchOk(new URL("./data/graph.json", import.meta.url), "data/graph.json")).json());
  const queries = opts.queries ?? (await (await fetchOk(new URL("./data/queries.json", import.meta.url), "data/queries.json")).json());

  const raw = new RelateDb();
  const exec = (cypher, params) => {
    const r = JSON.parse(raw.execute(cypher, params == null ? null : JSON.stringify(params)));
    if (r.error) throw new Error(`relate: ${typeof r.error === "string" ? r.error : JSON.stringify(r.error)}`);
    return r;
  };

  const t0 = Date.now();
  for (const stmt of graph.load.indexes) exec(stmt);
  const loadBatches = (stmts, data) => {
    for (const [name, stmt] of Object.entries(stmts)) {
      const rows = data[name] ?? [];
      for (let i = 0; i < rows.length; i += BATCH) exec(stmt, { rows: rows.slice(i, i + BATCH) });
    }
  };
  loadBatches(graph.load.nodes, graph.nodes);
  loadBatches(graph.load.rels, graph.rels);
  const loadMs = Date.now() - t0;

  return {
    queries,
    loadMs,
    async query(cypher, params) {
      const r = exec(cypher, params);
      return { rows: r.rows, ms: r.elapsed_ms };
    },
  };
}
