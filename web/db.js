// The in-browser (or Node) database: relate-wasm loaded from graph.json's own load statements.
// Db interface: db.query(cypher, params?, {profile?}) -> Promise<{rows, ms, plan?}>, plus db.queries (agent/queries.json).
import init, { initSync, RelateDb } from "./vendor/relate-wasm/relate.js";

const BATCH = 5000; // same batch size as pipeline/build_store.py

// ---- Edit guard (the drawer's Edit view). Two layers; both run before anything executes.
//
// Layer 1, the engine. Kill test, relate-wasm 1.1.0 (scratch script, not in the repo): EXPLAIN returns
// the plan and does not execute. Counts of nodes and relationships were unchanged after EXPLAIN of
// CREATE, MERGE, SET, REMOVE, DELETE, DETACH DELETE, DDL and LOAD CSV. The write operators it names:
//   Create, Merge, SetProperty, RemoveProperty, Delete, DetachDelete, CreateIndex, DropIndex, Catalog
//   (CREATE CONSTRAINT), LoadCSV, ProcedureCall (CALL db.labels()).
// Two shapes hide their write one level down, so the plan shows only the wrapper: CallSubquery (CALL {...}
// IN TRANSACTIONS, whose CREATE is not listed) and Foreach (FOREACH body not listed). The name is enough
// to refuse them. A statement EXPLAIN rejects (syntax error, two statements, PROFILE prefix, planning
// error) cannot be classified, so it is refused too.
// Layer 2, keywords. CREATE, MERGE, SET, DELETE, REMOVE, DROP, LOAD, CALL and FOREACH as whole words,
// outside string literals, backtick names and comments. A property named `set` is refused too; that is
// the price of a plain scan.
const WRITE_OP = /^(Create|Merge|Set|Remove|Delete|Detach|Drop|Load|Foreach|Call|Catalog|Procedure)/;
const WRITE_WORD = /\b(CREATE|MERGE|SET|DELETE|REMOVE|DROP|LOAD|CALL|FOREACH)\b/i;

/** Cypher with string literals, backtick names and comments blanked, so a keyword inside them does not count. */
export function scrubLiterals(cypher) {
  let out = "";
  let i = 0;
  while (i < cypher.length) {
    const c = cypher[i];
    if (c === "'" || c === '"' || c === "`") {
      let j = i + 1;
      while (j < cypher.length) {
        if (cypher[j] === "\\" && c !== "`") j += 2;
        else if (cypher[j] === c && cypher[j + 1] === c) j += 2; // doubled quote is an escaped quote
        else if (cypher[j] === c) break;
        else j++;
      }
      out += " ";
      i = j + 1;
    } else if (c === "/" && cypher[i + 1] === "/") {
      const end = cypher.indexOf("\n", i);
      i = end < 0 ? cypher.length : end;
    } else if (c === "/" && cypher[i + 1] === "*") {
      const end = cypher.indexOf("*/", i + 2);
      out += " ";
      i = end < 0 ? cypher.length : end + 2;
    } else {
      out += c;
      i++;
    }
  }
  return out;
}

/** The keyword that would write, or null. Layer 2. */
export function keywordHit(cypher) {
  const m = scrubLiterals(cypher).match(WRITE_WORD);
  return m ? m[1].toUpperCase() : null;
}

/** The write operators in an EXPLAIN plan tree (relate.plan/v1), in plan order. Layer 1. */
export function writeOperators(plan) {
  const found = [];
  const walk = (n) => {
    if (!n) return;
    if (WRITE_OP.test(n.operator)) found.push(n.operator);
    (n.children ?? []).forEach(walk);
  };
  walk(plan?.root);
  return found;
}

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
  // The two data files start downloading while the 7 MB wasm does, not after it (about 0.5 s on a slow link).
  // The no-op catch only stops an early failure being reported as unhandled; the await below still throws it.
  const json = (path) => fetchOk(new URL(`./${path}`, import.meta.url), path).then((r) => r.json());
  const graphP = opts.graph ? null : json("data/graph.json");
  const queriesP = opts.queries ? null : json("data/queries.json");
  graphP?.catch(() => {});
  queriesP?.catch(() => {});
  if (opts.wasm) initSync({ module: opts.wasm });
  else {
    const wasm = await fetchOk(new URL("./vendor/relate-wasm/relate_bg.wasm", import.meta.url), "vendor/relate-wasm/relate_bg.wasm");
    await init({ module_or_path: wasm });
  }
  const graph = opts.graph ?? (await graphP);
  const queries = opts.queries ?? (await queriesP);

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
    counts: graph.counts, // the page footer reads these, so a cold load fetches graph.json once
    /** opts.profile: run it as PROFILE (the statement still executes) and return the engine's plan tree too. */
    async query(cypher, params, { profile = false } = {}) {
      if (!profile) {
        const r = exec(cypher, params);
        return { rows: r.rows, ms: r.elapsed_ms };
      }
      const r = exec(`PROFILE ${cypher}`, params);
      return { rows: r.rows, ms: r.elapsed_ms, plan: r.plan };
    },
    /**
     * The Edit view's run. Never throws. Returns {ok: true, columns, rows, ms, plan?} when it ran, or
     * {ok: false, refused, error}: refused is true when the guard stopped it before it ran, false when
     * the engine failed while running a statement the guard let through.
     * profile: run it as PROFILE and return the plan tree (the statement still runs, so the guard applies).
     */
    async editRun(cypher, params, { profile = false } = {}) {
      const text = String(cypher ?? "").trim();
      if (!text) return { ok: false, refused: true, error: "Nothing to run." };
      const word = keywordHit(text);
      if (word) return { ok: false, refused: true, error: `Not run: ${word} would change the graph. Edits run read-only in this tab.` };
      let ex;
      try {
        ex = exec(`EXPLAIN ${text}`, params);
      } catch (err) {
        return { ok: false, refused: true, error: `Not run: the engine could not plan it, so it cannot be checked. ${err.message}` };
      }
      if (!ex.plan?.root) return { ok: false, refused: true, error: "Not run: EXPLAIN gave no plan, so it cannot be checked." };
      const writes = writeOperators(ex.plan);
      if (writes.length) return { ok: false, refused: true, error: `Not run: its plan has ${[...new Set(writes)].join(", ")}, which would change the graph. Edits run read-only in this tab.` };
      try {
        const r = exec(profile ? `PROFILE ${text}` : text, params);
        return { ok: true, columns: r.columns ?? [], rows: r.rows, ms: r.elapsed_ms, plan: profile ? r.plan : undefined };
      } catch (err) {
        return { ok: false, refused: false, error: err.message };
      }
    },
  };
}
