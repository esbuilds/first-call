// "Relate ran this" (wave 9 R1): an example's own one-statement version of the walk, run in the tab beside it.
// The engine (engine.js) walks one hop per statement so it runs on any profile; an example can also carry one
// quantified-path statement that gives the same list, so a reader sees Relate do the path work in one MATCH.
//
// about.json:
//   statement: { cypher, key?, depth? }          Cypher with $k (the start key); key and depth name its columns
//              (default "key" and "depth"; no depth column means the line compares keys only)
//           or { query, params, key, depth? }    a saved statement from data/queries.json (NC: call_list_one),
//              params with "$k" standing for the start key
//   cutStatement: "Cypher with $k and $cut"       Remove one as one statement: $cut holds relKeys
//              ("TYPE:a>b"), refused inside the quantifier, so the path search skips them
//   cutNote: "one sentence"                       said instead, where the cut form doesn't finish on this engine
// Every statement passes the same guard the engine uses (keywordHit, then EXPLAIN with no write operator).
import { keywordHit, writeOperators } from "./db.js";

const checked = new WeakMap();
async function guarded(db, cypher, params) {
  let ok = checked.get(db);
  if (!ok) checked.set(db, (ok = new Set()));
  if (!ok.has(cypher)) {
    const word = keywordHit(cypher);
    if (word) throw new Error(`Not run: ${word} would change the graph.`);
    const ex = await db.query(`EXPLAIN ${cypher}`, params);
    const writes = ex?.plan?.root ? writeOperators(ex.plan) : ["no plan"];
    if (writes.length) throw new Error(`Not run: its plan has ${[...new Set(writes)].join(", ")}.`);
    ok.add(cypher);
  }
  const t = performance.now();
  const r = await db.query(cypher, params);
  return { rows: r.rows, ms: performance.now() - t };
}

/** The statement's text and parameters for a start: about.statement, with a saved query read from queries. */
export function statementFor(about, startKey, queries = {}) {
  const s = about?.statement;
  if (!s) return null;
  const cypher = s.cypher ?? queries[s.query];
  if (!cypher) return null;
  const params = s.query ? Object.fromEntries(Object.entries(s.params ?? {}).map(([k, v]) => [k, v === "$k" ? startKey : v])) : { k: startKey };
  return { cypher, params, key: s.key ?? "key", depth: s.depth === undefined ? "depth" : s.depth };
}

/** Runs the statement: { cypher, rows: [{ key, depth }], ms }, one row per key at its smallest depth. */
export async function runStatement(db, about, startKey, queries) {
  const s = statementFor(about, startKey, queries);
  if (!s) return null;
  const { rows, ms } = await guarded(db, s.cypher, s.params);
  const best = new Map();
  for (const r of rows) {
    const key = r[s.key], depth = s.depth && r[s.depth] != null ? Number(r[s.depth]) : null;
    if (key == null) continue;
    const was = best.get(String(key));
    if (!was || (depth != null && (was.depth == null || depth < was.depth))) best.set(String(key), { key, depth });
  }
  return { cypher: s.cypher, params: s.params, rows: [...best.values()], ms, depths: !!s.depth };
}

/** The statement's rows against the walk's: { same, missing, extra, depthOff } (depth only where both have one). */
export function compare(rows, walkRows) {
  const want = new Map(walkRows.map((r) => [String(r.key), r.depth]));
  const got = new Map(rows.map((r) => [String(r.key), r.depth]));
  const missing = [...want.keys()].filter((k) => !got.has(k));
  const extra = [...got.keys()].filter((k) => !want.has(k));
  const depthOff = [...got].filter(([k, d]) => d != null && want.has(k) && want.get(k) !== d).map(([k]) => k);
  return { same: !missing.length && !extra.length && !depthOff.length, missing, extra, depthOff };
}

/**
 * graph.json with each named type's relationships keyed by their relKey (x.k = "TYPE:a>b") as the tab loads them, so a
 * cut form can refuse one by its own property inside the quantifier: the only form relate-wasm 1.5.1's path search
 * applies during the search (a startNode() there is a type error on 1.5.1, and on 1.5.0 any filter there runs past
 * 20 s on NC's river). Only the tab's copy changes: graph.json on disk, and every other statement, are as they were.
 */
export function withRelKeys(graph, types = []) {
  if (!types.length) return graph;
  const rels = Object.fromEntries(Object.entries(graph.load.rels).map(([group, st]) => {
    const type = group.split(/[>:]/)[0];
    if (!types.includes(type) || /\bx\.k\b/.test(st)) return [group, st];
    if (!/CREATE \(a\)-\[x:\w+\]->\(b\)/.test(st)) throw new Error(`Can't key ${group}: its load statement does not name the relationship x.`);
    return [group, /SET x = r\.p\s*$/.test(st) ? `${st}, x.k = '${type}:' + r.a + '>' + r.b` : `${st} SET x.k = '${type}:' + r.a + '>' + r.b`];
  }));
  return { ...graph, load: { ...graph.load, rels } };
}

/** "1.5.1" >= "1.5.0": whether this relate-wasm version is at least the one a cut form needs. */
export const atLeast = (have, need) => {
  const [a, b] = [have, need].map((v) => String(v).split(".").map(Number));
  for (let i = 0; i < 3; i++) if ((a[i] ?? 0) !== (b[i] ?? 0)) return (a[i] ?? 0) > (b[i] ?? 0);
  return true;
};

/** Remove one as one statement: the keys left with relKey cut, or null where the example has no cut form. */
export async function runCut(db, about, startKey, relKey) {
  if (!about?.cutStatement) return null;
  const { rows, ms } = await guarded(db, about.cutStatement, { k: startKey, cut: [relKey] });
  return { keys: [...new Set(rows.map((r) => String(r.key)))], ms };
}
