// First Call's domain-free tools on any graph, from a profile (web/profile.js). How it walks: docs/page.md ("The engine").
// The walk goes one hop per statement: one small MATCH per carried type per round, the frontier as a parameter.
// Nothing is deleted: a left-out relationship is named in a without-set and its rows are dropped as they come
// back (a Set lookup; a list parameter of 8,000 keys on every statement was the slow part), so the same text runs on relate-wasm 1.5.0 in the tab and on Neo4j over the Query API. No quantified paths, so no hop cap
// and no trap. Every statement passes keywordHit and an EXPLAIN write-operator check before its first run.
//
// What the rows mean (for the page):
// - depth counts target-to-target hops (sales, for water). Each target appears once, at its shallowest depth.
// - kind "named": when the profile has a notice, the targets a notice about the start names (reach's `named`,
//   which may be [], so no row is named); when the profile has no notice, `named` is null and the depth-0
//   targets are the named ones.
// - Rows sort by depth, then weight (largest first, none last), then key.
// - via is the path from the start, shallowest hop first. Each hop's a and b are in the stored direction, so
//   relKey is "<TYPE>:<a>><b>" whichever way the walk went.
// - In a carry's `where`, a is the node walked from and b the node walked to.
// - ms is wall time. statements counts the statements run (the EXPLAIN checks are not counted).
// - A db for the guard: db.query("EXPLAIN ...") returns { plan: { root: { operator, children } } }.
import { keywordHit, writeOperators } from "./db.js";

const checked = new WeakMap(); // db -> Set of statements that passed the guard

/** Run a read-only statement. db.query("EXPLAIN ...") must return { plan: { root } } (relate.plan/v1 operator names). */
async function run(db, cypher, params, st) {
  let ok = checked.get(db);
  if (!ok) checked.set(db, (ok = new Set()));
  if (!ok.has(cypher)) {
    const word = keywordHit(cypher);
    if (word) throw new Error(`Not run: ${word} would change the graph.`);
    let ex;
    try {
      ex = await db.query(`EXPLAIN ${cypher}`, params);
    } catch (err) {
      throw new Error(`Not run: the profile gave a statement the database could not plan. ${err.message.split("\n")[0]}`);
    }
    if (!ex?.plan?.root) throw new Error("Not run: EXPLAIN gave no plan, so the statement cannot be checked.");
    const writes = writeOperators(ex.plan);
    if (writes.length) throw new Error(`Not run: its plan has ${[...new Set(writes)].join(", ")}, which would change the graph.`);
    ok.add(cypher);
  }
  st.n++;
  return (await db.query(cypher, params)).rows;
}

const side = (c) => (c.along === "out" ? { src: c.from, dst: c.to } : { src: c.to, dst: c.from });
const keyOf = (p, label) => p.nodes[label].key;

// a is the node walked from, b the node walked to (so a carry's `where` reads the same either way along);
// the relationship key is in the stored direction, from-side first.
function expandStmt(p, c) {
  const { src, dst } = side(c);
  const [ak, bk] = [keyOf(p, src), keyOf(p, dst)];
  const arrow = c.along === "out" ? `-[r:${c.type}]->` : `<-[r:${c.type}]-`;
  return `UNWIND $ids AS id MATCH (a:${src} {${ak}: id})${arrow}(b:${dst})${c.where ? ` WHERE ${c.where}` : ""} `
    + `RETURN id AS a, b.${bk} AS b`;
}

const isDeep = (p, c) => c.from === p.target && c.to === p.target;

/**
 * Breadth-first from the start. Within one depth the other carries flood fully; then each target-to-target carry
 * takes one hop and the depth goes up by one. A node is kept the first time it is seen, so each appears once at
 * its shallowest depth and a cycle ends the walk. max caps the hops of one type along a node's path.
 * Returns the seen map: id -> { label, key, depth, hop, parent, n } (n counts hops by type along the path).
 */
async function walk(db, p, startKey, without, st, gone = new Set()) {
  const S = p.start.label;
  const found = await run(db, `MATCH (s:${S} {${keyOf(p, S)}: $k}) RETURN count(s) AS n`, { k: startKey }, st);
  if (!found[0]?.n) throw new Error(`Start ${JSON.stringify(startKey)} not found: no ${S} has ${keyOf(p, S)} ${JSON.stringify(startKey)}.`);
  const start = { label: S, key: startKey, depth: 0, hop: null, parent: null, n: {} };
  const seen = new Map([[`${S}|${startKey}`, start]]);
  const step = async (c, nodes, depth) => {
    const { src, dst } = side(c);
    const from = new Map(nodes.filter((n) => n.label === src && (n.n[c.i] ?? 0) < c.max).map((n) => [n.key, n]));
    if (!from.size) return [];
    const rows = await run(db, expandStmt(p, c), { ids: [...from.keys()] }, st);
    const fresh = [];
    for (const r of rows) {
      const id = `${dst}|${r.b}`;
      const [a, b] = c.along === "out" ? [r.a, r.b] : [r.b, r.a];
      const relKey = `${c.type}:${a}>${b}`;
      if (without.has(relKey) || gone.has(r.b)) continue;
      const parent = from.get(r.a);
      const counts = { ...parent.n, [c.i]: (parent.n[c.i] ?? 0) + 1 };
      const old = seen.get(id);
      if (old) {
        // max by best path: a second path at the same depth that leaves a capped carry usable where the first used
        // it up takes over, and the node walks again (s-A->m, s-B->m, m-A->t with A max 1 reaches t whichever
        // carry is listed first). Each takeover frees a capped carry, so it ends.
        // ponytail: same depth only; a deeper path with hops left is not tried (it would need a node per hop count).
        if (old.depth !== depth || !carries.some((k) => (old.n[k.i] ?? 0) >= k.max && (counts[k.i] ?? 0) < k.max)
          || carries.some((k) => (counts[k.i] ?? 0) > (old.n[k.i] ?? 0) && (counts[k.i] ?? 0) >= k.max)) continue;
        Object.assign(old, { parent, hop: { relKey, type: c.type, a, b }, n: counts });
        fresh.push(old);
        continue;
      }
      const n = { label: dst, key: r.b, depth, parent, hop: { relKey, type: c.type, a, b }, n: counts };
      seen.set(id, n);
      fresh.push(n);
    }
    return fresh;
  };
  const carries = p.carries.map((c, i) => ({ ...c, i })); // max counts by carry: two carries may share a type
  const free = carries.filter((c) => !isDeep(p, c));
  const deep = carries.filter((c) => isDeep(p, c));
  // Loops, not push(...rows): a node with 200,000 neighbours overflows the call stack as spread arguments.
  const add = (to, list) => {
    for (const x of list) to.push(x);
  };
  let level = [start];
  for (let depth = 0; level.length; depth++) {
    const all = [...level];
    for (let front = level; front.length; ) {
      const next = [];
      for (const c of free) add(next, await step(c, front, depth));
      add(all, next);
      front = next;
    }
    level = [];
    for (const c of deep) add(level, await step(c, all, depth + 1));
  }
  return seen;
}

/**
 * The first profile key that two nodes of a graph.json share, as one line, else null. A key that isn't unique joins
 * the two nodes in every lookup, so the walk would list a target no path reaches. Nodes with no key are skipped.
 */
export function sharedKey(graph, profile) {
  for (const [label, { key }] of Object.entries(profile.nodes)) {
    const count = new Map();
    for (const row of graph?.nodes?.[label] ?? []) {
      const v = row?.[key];
      if (v == null) continue;
      const id = JSON.stringify(v), n = (count.get(id) ?? 0) + 1;
      count.set(id, n);
      if (n === 2) {
        const all = (graph.nodes[label] ?? []).filter((r) => r?.[key] != null && JSON.stringify(r[key]) === id).length;
        return `${label}.${key} isn't unique: ${all} nodes share '${v}'. The tools need one node per key.`;
      }
    }
  }
  return null;
}

const viaOf = (n) => {
  const via = [];
  for (let x = n; x.hop; x = x.parent) via.push(x.hop);
  return via.reverse();
};

/** Every target the start reaches. Rows sort by depth, then weight (largest first), then key. gone: node keys left out. */
export async function reach(db, profile, startKey, { without = new Set(), gone = new Set() } = {}) {
  const t0 = performance.now();
  const p = profile, T = p.target, st = { n: 0 };
  const seen = await walk(db, p, startKey, without, st, gone);
  const targets = [...seen.values()].filter((n) => n.label === T);
  const { name, weight } = p.nodes[T];
  const props = new Map();
  if (targets.length) {
    const rows = await run(db, `UNWIND $keys AS k MATCH (n:${T} {${keyOf(p, T)}: k}) RETURN k AS key, `
      + `${name ? `n.${name}` : "null"} AS name, ${weight ? `n.${weight}` : "null"} AS weight`, { keys: targets.map((n) => n.key) }, st);
    for (const r of rows) props.set(r.key, r);
  }
  let named = null;
  if (p.notice) {
    const { label, about, named: nm } = p.notice, S = p.start.label;
    const rows = await run(db, `MATCH (x:${label})-[:${about}]->(:${S} {${keyOf(p, S)}: $k}) MATCH (x)-[:${nm}]->(u:${T}) `
      + `RETURN DISTINCT u.${keyOf(p, T)} AS k`, { k: startKey }, st);
    named = rows.map((r) => r.k);
  }
  // A profile with no notice: the targets at depth 0 are the ones the rule names.
  const isNamed = named ? ((s) => (n) => s.has(n.key))(new Set(named)) : (n) => n.depth === 0;
  const rows = targets.map((n) => ({
    key: n.key, name: props.get(n.key)?.name ?? null, weight: props.get(n.key)?.weight ?? null,
    depth: n.depth, kind: isNamed(n) ? "named" : "reached", via: viaOf(n),
  }));
  rows.sort((x, y) => x.depth - y.depth || (y.weight ?? -Infinity) - (x.weight ?? -Infinity) || String(x.key).localeCompare(String(y.key)));
  return { rows, named, statements: st.n, ms: performance.now() - t0 };
}

/** The list with and without one relationship (a relKey, "<TYPE>:<a key>><b key>"), and the rows it lost. */
export async function removeOne(db, profile, startKey, relKey) {
  if (typeof relKey !== "string" || !/^[A-Za-z_]\w*:.+>.+$/.test(relKey)) throw new Error(`${JSON.stringify(relKey)} is not a relationship key like "TYPE:a>b".`);
  const before = (await reach(db, profile, startKey)).rows;
  const after = (await reach(db, profile, startKey, { without: new Set([relKey]) })).rows;
  const kept = new Set(after.map((r) => r.key));
  return { before, after, lost: before.filter((r) => !kept.has(r.key)) };
}

// The answer rollback deletion keeps (which targets, and which of them at depth 0) and the relKeys their paths use.
function answerOf(seen, p) {
  const targets = [...seen.values()].filter((n) => n.label === p.target);
  const used = new Set();
  for (const n of targets) for (let x = n; x.hop; x = x.parent) used.add(x.hop.relKey);
  return { answer: JSON.stringify(targets.map((n) => [String(n.key), n.depth === 0]).sort()), used };
}

/**
 * The records the list rests on: rollback deletion over the removable carries, by the without-set (nothing is
 * deleted). Candidates go in carry order, each type in graph.json order when the db has one (openDb keeps
 * db.graph; the order web/holds.js uses), else in the order the database returns them. A candidate no target's path uses is left out without a walk:
 * every target keeps its path. What stays is one minimal set; "alone" counts the kept records that change the
 * list on their own, from the full graph. walks counts every walk, the alone checks included.
 * onProgress({ phase: "kept" | "alone", done, total }) after each walk.
 */
export async function supportingRecords(db, profile, startKey, { onProgress } = {}) {
  const t0 = performance.now(), p = profile, st = { n: 0 };
  let walks = 0;
  const go = async (without) => {
    walks++;
    return answerOf(await walk(db, p, startKey, without, st), p);
  };
  // A Set: a type walked both ways (two carries) or parallel relationships give one key once, so the kept count
  // can't pass the relationships the graph holds.
  const cands = new Set();
  for (const c of p.carries.filter((x) => x.removable)) {
    // ponytail: a store's own order (db.graph, which openDb keeps) when there is one; a remote db gives its own.
    const group = Object.entries(db.graph?.schema?.rels ?? {}).find(([g, [f, t]]) => g.split(">")[0] === c.type && f === c.from && t === c.to)?.[0];
    const rows = db.graph?.rels?.[group]
      ?? await run(db, `MATCH (a:${c.from})-[:${c.type}]->(b:${c.to}) RETURN a.${keyOf(p, c.from)} AS a, b.${keyOf(p, c.to)} AS b`, {}, st);
    for (const r of rows) cands.add(`${c.type}:${r.a}>${r.b}`);
  }
  const base = await go(new Set());
  let used = base.used;
  const without = new Set(), kept = [];
  for (const [i, k] of [...cands].entries()) {
    without.add(k);
    if (!used.has(k)) continue;
    const now = await go(without);
    if (now.answer === base.answer) used = now.used;
    else {
      without.delete(k);
      kept.push(k);
    }
    onProgress?.({ phase: "kept", done: i + 1, total: cands.size });
  }
  let alone = 0;
  for (const [i, k] of kept.entries()) {
    if ((await go(new Set([k]))).answer !== base.answer) alone++;
    onProgress?.({ phase: "alone", done: i + 1, total: kept.length });
  }
  const byType = {};
  for (const k of kept) byType[k.slice(0, k.indexOf(":"))] = (byType[k.slice(0, k.indexOf(":"))] ?? 0) + 1;
  return { kept, byType, alone, walks, ms: performance.now() - t0 };
}

/**
 * The notice chain: the depth-0 rows are the roots and every other row hangs under the target one hop shallower
 * on its path. Children keep the rows' order.
 */
export function noticeChain(rows, profile) {
  const nodes = new Map(rows.map((r) => [r.key, { key: r.key, name: r.name, children: [] }]));
  const depth = new Map(rows.map((r) => [r.key, r.depth]));
  const roots = [];
  for (const r of rows) {
    // The nearest row one depth up on the path (two carries may share a type, so the type alone cannot say).
    const up = (h) => [h.a, h.b].find((k) => k !== r.key && depth.get(k) === r.depth - 1);
    const hop = r.depth ? r.via.findLast(up) : null;
    const parent = hop && nodes.get(up(hop));
    (parent ? parent.children : roots).push(nodes.get(r.key));
  }
  return { roots };
}

// ---------------------------------------------------------------- source check

const ANSWER_MS = 15000;
const IN_FLIGHT = 4; // the contract's cap on requests to one host; one pool for all hosts is under it

/** "a.'b.c'.d" -> ["a", "b.c", "d"]: a TOML dotted name, quotes kept whole. */
const dotted = (s) => {
  const out = [""];
  let q = null;
  for (const ch of s) {
    if (q) ch === q ? (q = null) : (out[out.length - 1] += ch);
    else if (ch === '"' || ch === "'") q = ch;
    else if (ch === ".") out.push("");
    else out[out.length - 1] += ch;
  }
  return out.map((x) => x.trim());
};

/**
 * The table headers of a TOML file and the keys under them, as nested objects ({dependencies: {serde: true}}).
 * Enough for Cargo.toml: [table], [a.'quoted.part'.b], [dependencies.name] (name becomes a key of dependencies),
 * dotted keys (serde.workspace = true is the key serde). Values are not read. [[array]] tables are skipped.
 * ponytail: line by line; a key-like line inside a multi-line string would count. A real TOML parser if that bites.
 */
export function readToml(text) {
  const root = {};
  let cur = root;
  const at = (path) => path.reduce((o, k) => (typeof o[k] === "object" ? o[k] : (o[k] = {})), root);
  for (const line of String(text).split(/\r?\n/)) {
    const t = line.trim();
    if (!t || t.startsWith("#")) continue;
    if (t.startsWith("[[")) {
      cur = {};
      continue;
    }
    const head = /^\[(.+)\]\s*(?:#.*)?$/.exec(t);
    if (head) {
      cur = at(dotted(head[1]));
      continue;
    }
    const key = /^("([^"]*)"|'([^']*)'|[A-Za-z0-9_-]+)\s*[.=]/.exec(t);
    if (key) {
      const k = key[2] ?? key[3] ?? key[1];
      if (typeof cur[k] !== "object") cur[k] = true;
    }
  }
  return root;
}

/** Values at a dotted path, "*" standing for every key at that level. */
const dig = (x, segs) => (!segs.length ? [x]
  : segs[0] === "*" ? Object.values(x && typeof x === "object" ? x : {}).flatMap((v) => dig(v, segs.slice(1)))
    : x && typeof x === "object" && segs[0] in x ? dig(x[segs[0]], segs.slice(1)) : []);

/**
 * The records an answer holds: JSON rows at check.rows (the body itself when it is a list), or a TOML table's keys
 * as {key}. A plain object at a rows path is a table too ({debug: "^4"} in a package.json): its entries become
 * {key, value} rows, so a match on {key} reads JSON and TOML the same way.
 */
function recordsOf(check, body) {
  const paths = check.rows == null ? [] : [].concat(check.rows).map((r) => r.split("."));
  if (check.format === "toml") {
    const t = readToml(body);
    return paths.flatMap((p) => dig(t, p)).flatMap((tab) => (tab && typeof tab === "object" ? Object.keys(tab).map((key) => ({ key })) : []));
  }
  const found = paths.length ? paths.flatMap((p) => dig(body, p)) : [body];
  return found.flatMap((x) => (Array.isArray(x) ? x : x == null ? []
    : paths.length && typeof x === "object" ? Object.entries(x).map(([key, value]) => ({ key, value })) : [x]));
}

const getJson = (url) => fetch(url, { signal: AbortSignal.timeout(ANSWER_MS) }).then((r) => {
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
});
const getText = (url) => fetch(url, { signal: AbortSignal.timeout(ANSWER_MS) }).then((r) => {
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.text();
});

/**
 * Ask the authority once per hop (one request per distinct URL, at most 4 in flight) whether its record has the
 * relationship. A hop is checked when the profile has a sourceCheck for its type. In a url or match template,
 * {a} and {b} are the keys of the hop's ends in walk order (a nearer the start, as in a carry's where), and
 * {a.prop} / {b.prop} their properties (read from opts.db). A live answer that fails falls back to
 * recorded.responses[url]. -> { hops, matched, differs: [{relKey, type, a, b, authority, url, said}], unanswered,
 * usedRecorded, recordedOn }
 * opts: { fetchJson, fetchText (format "toml"), recorded (a recorded.json), db (only for {a.prop} templates) }.
 */
export async function sourceCheck(profile, hops, { fetchJson = getJson, fetchText = getText, recorded = null, db = null } = {}) {
  const p = profile;
  const checks = new Map((p.sourceCheck ?? []).map((s) => [s.carry, s]));
  const todo = [...new Map(hops.filter((h) => checks.has(h.type)).map((h) => [h.relKey, h])).values()];
  const usesProps = (p.sourceCheck ?? []).some((s) => /\{[ab]\./.test(JSON.stringify([s.url, s.match])));
  const props = new Map();
  if (usesProps && todo.length) {
    if (!db) throw new Error("This profile's source check reads node properties, so it needs the graph (opts.db).");
    const want = new Map();
    const add = (label, k) => (want.get(label) ?? want.set(label, new Set()).get(label)).add(k);
    for (const h of todo) for (const c of p.carries.filter((x) => x.type === h.type)) add(c.from, h.a), add(c.to, h.b);
    for (const [label, keys] of want) {
      const rows = await run(db, `UNWIND $keys AS k MATCH (n:${label} {${keyOf(p, label)}: k}) RETURN k AS k, properties(n) AS p`, { keys: [...keys] }, { n: 0 });
      for (const r of rows) if (!props.has(r.k)) props.set(r.k, r.p);
    }
  }
  // Walk order: a is the end nearer the start. The first carry of the type says which way the walk went.
  const ends = (h) => (p.carries.find((c) => c.type === h.type).along === "out" ? { a: h.a, b: h.b } : { a: h.b, b: h.a });
  const fill = (tpl, e) => {
    let missing = false;
    const s = String(tpl).replace(/\{([ab])(?:\.(\w+))?\}/g, (_, side, prop) => {
      const v = prop ? props.get(e[side])?.[prop] : e[side];
      if (v == null) missing = true;
      return String(v);
    });
    return missing ? null : s;
  };
  const plan = todo.map((h) => {
    const c = checks.get(h.type), e = ends(h);
    const match = Object.entries(c.match ?? {}).map(([k, v]) => [k, fill(v, e)]);
    return { h, c, url: fill(c.url, e), match: match.some(([, v]) => v == null) ? null : match };
  });
  const urls = [...new Set(plan.filter((x) => x.url && x.match).map((x) => x.url))];
  const toml = new Set(plan.filter((x) => x.c.format === "toml").map((x) => x.url));
  const answers = new Map();
  const live = globalThis.navigator?.onLine !== false;
  let next = 0;
  const worker = async () => {
    while (next < urls.length) {
      const u = urls[next++];
      try {
        if (!live) throw new Error("offline");
        answers.set(u, { body: await (toml.has(u) ? fetchText(u) : fetchJson(u)), from: "live" });
      } catch {
        const body = recorded?.responses?.[u];
        if (body !== undefined) answers.set(u, { body, from: "recorded" });
      }
    }
  };
  await Promise.all(Array.from({ length: Math.min(IN_FLIGHT, urls.length) }, worker));
  let matched = 0, unanswered = 0, usedRecorded = false;
  const differs = [];
  for (const { h, c, url, match } of plan) {
    const ans = url && match && answers.get(url);
    if (!ans) {
      unanswered++;
      continue;
    }
    if (ans.from === "recorded") usedRecorded = true;
    const recs = recordsOf(c, ans.body);
    // A field that holds a list (a recall's k_numbers) matches when one of its items does.
    const same = (x, v) => (Array.isArray(x) ? x.some((y) => String(y) === v) : String(x) === v);
    if (recs.some((r) => match.every(([k, v]) => r != null && same(r[k], v)))) matched++;
    else differs.push({ relKey: h.relKey, type: h.type, a: h.a, b: h.b, authority: c.authority, url,
      said: `${c.authority} has no record with ${match.map(([k, v]) => `${k} ${v}`).join(", ")}.` });
  }
  return { hops: plan.length, matched, differs, unanswered, usedRecorded, recordedOn: usedRecorded ? recorded?.recorded ?? null : null };
}

// ---------------------------------------------------------------- past records

/**
 * The list at each snapshot (a snapshots.json): a node or relationship listed there holds only at its listed date
 * indexes; one not listed holds at all of them. A start that does not hold gives an empty list. -> { dates, lists }
 */
export async function pastRecords(db, profile, startKey, snapshots) {
  const lists = [];
  const sets = (m) => Object.entries(m ?? {}).map(([k, at]) => [k, new Set(at)]);
  const nodes = sets(snapshots.nodes), rels = sets(snapshots.rels);
  for (let i = 0; i < snapshots.dates.length; i++) {
    const out = (list) => new Set(list.filter(([, at]) => !at.has(i)).map(([k]) => k));
    const gone = out(nodes);
    lists.push(gone.has(startKey) ? [] : (await reach(db, profile, startKey, { without: out(rels), gone })).rows);
  }
  return { dates: snapshots.dates, lists };
}
