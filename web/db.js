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
// Not after a dot (a property, n.set) and not before a colon (a map key, {set: 1}): those are names, not clauses.
const WRITE_WORD = /(?<!\.\s*)\b(CREATE|MERGE|SET|DELETE|REMOVE|DROP|LOAD|CALL|FOREACH)\b(?!\s*:)/i;

/** Cypher with string literals, backtick names and comments blanked, so a keyword inside them does not count. keepNames: backtick names stay as written. */
export function scrubLiterals(cypher, keepNames = false) {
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
      out += keepNames && c === "`" ? cypher.slice(i, j + 1) : " ";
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

// A procedure name after CALL: dot-separated parts, each a bare word or a backtick name (`` inside is a backtick).
const NAME_PART = "(?:\\w+|`(?:[^`]|``)*`)";
const PROC_CALL = new RegExp(`\\bCALL\\s+(${NAME_PART}(?:\\s*\\.\\s*${NAME_PART})*)`, "gi");

/** The procedures a statement CALLs, backticks stripped ("CALL `db`.`labels`()" gives "db.labels"). Strings and comments don't count. */
export function procedureNames(cypher) {
  return [...scrubLiterals(cypher, true).matchAll(PROC_CALL)].map((m) =>
    m[1].match(new RegExp(NAME_PART, "g")).map((p) => (p[0] === "`" ? p.slice(1, -1).replace(/``/g, "`") : p)).join("."));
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

// ---- Edit stop (wave 6 A). Edit runs go to a worker (edit-worker.js); the page ends it at EDIT_STOP_MS.
// A path query with no bound on its paths runs 60 to 90 s on relate-wasm 1.1.0 and 1.5.0 and then traps
// ("unreachable"), and a trapped instance answers nothing again, so the worker is replaced either way. A chain
// of 20,000 "+ 1" traps both versions in milliseconds, which the checks use for the early-trap path.
export const EDIT_STOP_MS = 5000;
export const EDIT_STOP = "Stopped after 5 s. If it's a path pattern, add ALL SHORTEST or anchor both ends.";
export const EDIT_TRAP = "Relate gave up on that query (the engine trapped). The next run gets a fresh engine.";

// The Edit view's one-click examples (judge.md J3): each fills the box, clears the params and runs in the
// worker. All three return rows well under 30 ms on 1.1.0 and 1.5.0 (sales about 5 to 10 ms, the others under 2). Rows come in name or label order, never ranked.
export const EDIT_EXAMPLES = {
  sales: "// Sales one deep: systems with their own intake, and each system that buys straight from one\n"
    + "MATCH (:Intake)<-[:OPERATES]-(u:Utility)<-[s:BUYS_FROM]-(b:Utility)\n"
    + "RETURN DISTINCT u.name AS seller, b.name AS buyer, s.availability AS availability\nORDER BY seller, buyer",
  brunswick: "MATCH (b:Utility)-[s:BUYS_FROM]->(u:Utility {name: 'BRUNSWICK COUNTY WATER SYSTEM'})\n"
    + "RETURN b.name AS buyer, b.pwsid AS pwsid, s.availability AS availability\nORDER BY buyer",
  // ponytail: labels(n), not labels(n)[0]: the whole list keeps the count fast path on 1.5.0 (0.1 ms against 12 to 23).
  labels: "MATCH (n)\nRETURN labels(n) AS labels, count(*) AS nodes\nORDER BY labels",
};

/** Whether an error from relate-wasm means its instance is dead. A copy of isWasmTrap in relate-wasm 1.5.0's trap.js, so 1.1.0 gets it too. */
export function isTrap(err) {
  if (err instanceof WebAssembly.RuntimeError) return true;
  if (!(err instanceof Error)) return false;
  return /unreachable|memory access out of bounds|call stack exhausted|maximum call stack size|too much recursion|recursive use of an object/i.test(err.message);
}

/** "Relate couldn't parse that: <engine message>" for an engine syntax error, else null. The echo drops the guard's EXPLAIN prefix and moves its caret to match. */
export function parseError(message) {
  const m = /^relate: syntax error: ([\s\S]*)$/.exec(message);
  if (!m) return null;
  return `Relate couldn't parse that: ${m[1].replace(/^( *)EXPLAIN /m, "$1").replace(/^ {8}( *\^)$/m, "$1")}`;
}

// The engine's parse / plan / execute split from a run's envelope (relate-wasm 1.5.0 returns all three on every run).
const phases = (r) => ({ parse_ms: r.parse_ms, plan_ms: r.plan_ms, execute_ms: r.execute_ms });

/** Load graph.json into an open engine with its own load statements (indexes, then node and relationship batches). */
export function loadGraph(exec, graph) {
  for (const stmt of graph.load.indexes) exec(stmt);
  const loadBatches = (stmts, data) => {
    for (const [name, stmt] of Object.entries(stmts)) {
      const rows = data[name] ?? [];
      for (let i = 0; i < rows.length; i += BATCH) exec(stmt, { rows: rows.slice(i, i + BATCH) });
    }
  };
  loadBatches(graph.load.nodes, graph.nodes);
  loadBatches(graph.load.rels, graph.rels);
}

// The engine's words when a read-only store refuses a write (relate-wasm 1.5.0).
const READ_ONLY_REFUSAL = /WriteOnReadOnlyAccessDatabase/;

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
  // The compiled module is kept so the Edit view's worker (edit-worker.js) gets its own instance without a
  // second fetch or compile. opts.wasm is bytes in Node, the page's compiled module in that worker.
  let wasmModule = opts.wasm;
  if (opts.wasm) initSync({ module: opts.wasm });
  else {
    const wasm = await fetchOk(new URL("./vendor/relate-wasm/relate_bg.wasm", import.meta.url), "vendor/relate-wasm/relate_bg.wasm");
    wasmModule = await WebAssembly.compileStreaming(wasm);
    await init({ module_or_path: wasmModule });
  }
  const graph = opts.graph ?? (await graphP);
  const queries = opts.queries ?? (await queriesP);

  // opts.raw: an engine already holding this graph (the Edit worker's saved store, edit-store.js), so nothing loads.
  // opts.readOnly: that engine was opened read-only, so the engine itself refuses every write (see editRun).
  const raw = opts.raw ?? new RelateDb();
  const engineReadOnly = Boolean(opts.raw && opts.readOnly);
  let readProcs = null; // lower-cased names SHOW PROCEDURES lists with mode READ, read on the first edited run that gets this far
  const exec = (cypher, params) => {
    const r = JSON.parse(raw.execute(cypher, params == null ? null : JSON.stringify(params)));
    if (r.error) throw new Error(`relate: ${typeof r.error === "string" ? r.error : JSON.stringify(r.error)}`);
    return r;
  };

  const t0 = Date.now();
  if (!opts.raw) loadGraph(exec, graph);
  const loadMs = Date.now() - t0;

  return {
    queries,
    loadMs,
    counts: graph.counts, // the page footer reads these, so a cold load fetches graph.json once
    // ponytail: the parsed graph stays in memory (a few tens of MB) so the Edit worker builds from it
    // with no second graph.json request. Drop it after the worker is built if memory ever matters.
    graph,
    wasmModule,
    engineReadOnly,
    /** The engine's own version, as CALL dbms.components() names it ("1.6.0"), or "" (wave 13: the first screen's proof). */
    version() {
      try {
        return exec("CALL dbms.components()").rows.find((r) => r.name === "Relate")?.versions?.[0] ?? "";
      } catch {
        return "";
      }
    },
    // relate-wasm 1.6.0 transactions (#1246, fixed by #1251): holds.js undoes a take with rollback().
    begin: () => raw.begin(),
    commit: () => raw.commit(),
    rollback: () => raw.rollback(),
    /** opts.profile: run it as PROFILE (the statement still executes) and return the engine's plan tree too. */
    async query(cypher, params, { profile = false } = {}) {
      if (!profile) {
        const r = exec(cypher, params);
        return { rows: r.rows, ms: r.elapsed_ms, ...(r.plan && { plan: r.plan }) }; // EXPLAIN plans for web/engine.js guard
      }
      const r = exec(`PROFILE ${cypher}`, params);
      return { rows: r.rows, ms: r.elapsed_ms, plan: r.plan, times: phases(r) };
    },
    /**
     * The Edit view's run. Never throws. Returns {ok: true, columns, rows, ms, plan?} when it ran, or
     * {ok: false, refused, error}: refused is true when the guard stopped it before it ran, false when
     * the engine failed while running a statement the guard let through.
     * profile: run it as PROFILE and return the plan tree (the statement still runs, so the guard applies).
     * The keyword scan is on for every write word but CALL, which the plan judges (wave 11: typed text too, not only the
     * committed recordings of eval.html's Rerun all, which call the read-only full-text index and use CALL { }). In the
     * plan a ProcedureCall passes only when every CALL in it is a procedure SHOW PROCEDURES lists with mode READ, a Catalog
     * passes when the statement starts with SHOW, and a CallSubquery passes because the keyword scan found no write inside
     * it (a SET inside CALL { } plans as the CallSubquery alone). Any other write operator is refused. recorded is kept for
     * callers and no longer changes anything.
     */
    async editRun(cypher, params, { profile = false, recorded = false } = {}) {
      const text = String(cypher ?? "").trim();
      if (!text) return { ok: false, refused: true, error: "Nothing to run." };
      // On a store the engine opened read-only, the engine is the guard: every statement goes to it, read-only CALLs run,
      // and a write comes back as the engine's own refusal. The two checks below are for the in-memory copy, which can write.
      if (engineReadOnly) {
        try {
          const r = exec(profile ? `PROFILE ${text}` : text, params);
          return { ok: true, columns: r.columns ?? [], rows: r.rows, ms: r.elapsed_ms, plan: profile ? r.plan : undefined, times: profile ? phases(r) : undefined };
        } catch (err) {
          if (isTrap(err)) return { ok: false, refused: false, trap: true, error: EDIT_TRAP };
          const msg = err.message.replace(/^relate: /, "");
          if (READ_ONLY_REFUSAL.test(msg)) return { ok: false, refused: true, byEngine: true, error: `Relate refused it: ${msg}` };
          return { ok: false, refused: false, error: parseError(err.message) ?? err.message };
        }
      }
      const word = keywordHit(text.replace(/\bCALL\b/gi, " "));
      if (word) return { ok: false, refused: true, error: `Not run: ${word} would change the graph. Edits run read-only in this tab.` };
      let ex;
      try {
        ex = exec(`EXPLAIN ${text}`, params);
      } catch (err) {
        if (isTrap(err)) return { ok: false, refused: false, trap: true, error: EDIT_TRAP };
        return { ok: false, refused: true, error: parseError(err.message) ?? `Not run: the engine could not plan it, so it cannot be checked. ${err.message}` };
      }
      if (!ex.plan?.root) return { ok: false, refused: true, error: "Not run: EXPLAIN gave no plan, so it cannot be checked." };
      // A procedure passes when the engine's own SHOW PROCEDURES lists it with mode READ (db.labels, the full-text index, ...).
      // A SHOW statement plans as Catalog, as CREATE CONSTRAINT does, but only reads; the keyword scan above already refused
      // any CREATE or DROP, so Catalog passes when the statement starts with SHOW (wave 13, cold judge 7).
      readProcs ??= new Set(exec("SHOW PROCEDURES").rows.filter((p) => p.mode === "READ").map((p) => p.name.toLowerCase()));
      const procs = procedureNames(text);
      const notRead = procs.filter((p) => !readProcs.has(p.toLowerCase()));
      // Refused by name, not by plan: relate-wasm 1.6.0 plans its compatibility write procedures (apoc.create.addLabels,
      // db.create.setNodeVectorProperty) as a bare CallSubquery with no write operator under it.
      if (notRead.length) return { ok: false, refused: true, error: `Not run: SHOW PROCEDURES doesn't list ${[...new Set(notRead)].join(", ")} as a read procedure, so this tab won't run it. Edits run read-only in this tab.` };
      const ops = writeOperators(ex.plan);
      // Backstop: a ProcedureCall in the plan with no procedure name read from the text means the name wasn't parsed.
      if (ops.includes("ProcedureCall") && !procs.length) return { ok: false, refused: true, error: "Not run: its plan calls a procedure this tab couldn't name, so it can't check it as read-only. Edits run read-only in this tab." };
      const show = /^\s*SHOW\b/i.test(scrubLiterals(text));
      const writes = ops.filter((op) => op !== "ProcedureCall" && !(op === "Catalog" && show) && op !== "CallSubquery");
      if (writes.length) return { ok: false, refused: true, error: `Not run: its plan has ${[...new Set(writes)].join(", ")}, which would change the graph. Edits run read-only in this tab.` };
      try {
        const r = exec(profile ? `PROFILE ${text}` : text, params);
        return { ok: true, columns: r.columns ?? [], rows: r.rows, ms: r.elapsed_ms, plan: profile ? r.plan : undefined, times: profile ? phases(r) : undefined };
      } catch (err) {
        if (isTrap(err)) return { ok: false, refused: false, trap: true, error: EDIT_TRAP };
        return { ok: false, refused: false, error: err.message };
      }
    },
  };
}
