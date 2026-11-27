// Communication drill: a tracker for who has acknowledged the current message. Nothing is sent from here.
//
// Graph: (:Drill)-[:HAS]->(:Revision {n}), (:Revision)-[:SUPERSEDES]->(:Revision) for each new message,
// (:Attempt {status: 'called' | 'acknowledged'})-[:FOR_REVISION]->(:Revision) and -[:TO]->(:Utility).
// A system closes only on its own acknowledgment of the current revision: a seller's acknowledgment
// does not close its buyers, and a new revision reopens everyone.
//
// These statements are not in agent/queries.json, so the agent's tools never run them, and no agent
// template matches these labels (tests/web/drill.test.mjs runs every agent tool before and after drill writes).
// One drill at a time, id 'drill'. The drill stores the call-list statement and params it was started on,
// so "open now" is that call list, recomputed inside one statement, minus this revision's acknowledgments.

export const DRILL_ID = "drill";
export const STATUSES = ["called", "acknowledged"];
export const FORMAT = "first-call.drill/v1";
// The call-list statements a drill may wrap (the page's three starts).
const LIST_QUERIES = new Set(["call_list_one", "call_list_one_seg", "call_list_many"]);

const CURRENT = `MATCH (d:Drill {id: $drill})-[:HAS]->(cur:Revision)
WHERE NOT (cur)<-[:SUPERSEDES]-()`;

export const Q = {
  drill_info: `MATCH (d:Drill {id: $drill})-[:HAS]->(cur:Revision)
WHERE NOT (cur)<-[:SUPERSEDES]-()
RETURN d.label AS label, d.query AS query, d.params AS params, d.started AS started, cur.n AS revision`,
  drill_start: `CREATE (d:Drill {id: $drill, label: $label, query: $query, params: $params, started: $at})
CREATE (d)-[:HAS]->(:Revision {key: $drill + ':1', n: 1, at: $at})
RETURN d.id AS id`,
  drill_revise: `${CURRENT}
CREATE (d)-[:HAS]->(next:Revision {key: $drill + ':' + toString(cur.n + 1), n: cur.n + 1, at: $at})
CREATE (next)-[:SUPERSEDES]->(cur)
RETURN next.n AS revision`,
  // MERGE on one key per drill, revision, system and status: a second click changes nothing.
  drill_attempt: `${CURRENT}
MATCH (u:Utility {pwsid: $pwsid})
MERGE (a:Attempt {key: $drill + ':' + toString(cur.n) + ':' + $pwsid + ':' + $status})
ON CREATE SET a.status = $status, a.at = $at
MERGE (a)-[:FOR_REVISION]->(cur)
MERGE (a)-[:TO]->(u)
RETURN a.key AS key`,
  drill_unmark: `${CURRENT}
MATCH (a:Attempt {status: $status})-[:FOR_REVISION]->(cur), (a)-[:TO]->(:Utility {pwsid: $pwsid})
DETACH DELETE a`,
  drill_statuses: `${CURRENT}
MATCH (a:Attempt)-[:FOR_REVISION]->(cur), (a)-[:TO]->(u:Utility)
RETURN u.pwsid AS pwsid, collect(a.status) AS statuses`,
  drill_export: `MATCH (d:Drill {id: $drill})-[:HAS]->(r:Revision)
OPTIONAL MATCH (r)-[:SUPERSEDES]->(old:Revision)
OPTIONAL MATCH (a:Attempt)-[:FOR_REVISION]->(r)
OPTIONAL MATCH (a)-[:TO]->(u:Utility)
RETURN d.label AS label, d.query AS query, d.params AS params, d.started AS started,
       r.n AS n, r.at AS at, old.n AS supersedes,
       collect(CASE WHEN a IS NULL THEN null ELSE {pwsid: u.pwsid, status: a.status, at: a.at} END) AS attempts
ORDER BY n`,
  drill_end: `MATCH (d:Drill {id: $drill})
OPTIONAL MATCH (d)-[:HAS]->(r:Revision)
OPTIONAL MATCH (a:Attempt)-[:FOR_REVISION]->(r)
DETACH DELETE a, r, d`,
  drill_import_drill: `CREATE (:Drill {id: $drill, label: $label, query: $query, params: $params, started: $started})`,
  drill_import_revisions: `MATCH (d:Drill {id: $drill})
UNWIND $rows AS x
CREATE (d)-[:HAS]->(:Revision {key: $drill + ':' + toString(x.n), n: x.n, at: x.at})`,
  drill_import_supersedes: `UNWIND $rows AS x
MATCH (:Drill {id: $drill})-[:HAS]->(next:Revision {n: x.n}), (:Drill {id: $drill})-[:HAS]->(old:Revision {n: x.supersedes})
CREATE (next)-[:SUPERSEDES]->(old)`,
  drill_import_attempts: `UNWIND $rows AS x
MATCH (:Drill {id: $drill})-[:HAS]->(r:Revision {n: x.n}), (u:Utility {pwsid: x.pwsid})
CREATE (a:Attempt {key: $drill + ':' + toString(x.n) + ':' + x.pwsid + ':' + x.status, status: x.status, at: x.at})
CREATE (a)-[:FOR_REVISION]->(r), (a)-[:TO]->(u)`,
};

/** "Open now": the drill's call list, recomputed in a CALL subquery, minus this revision's acknowledgments. */
export function openStatement(listCypher) {
  return `CALL {
${listCypher}
}
WITH collect(pwsid) AS members
${CURRENT}
OPTIONAL MATCH (cur)<-[:FOR_REVISION]-(:Attempt {status: 'acknowledged'})-[:TO]->(u:Utility)
WITH members, cur, collect(u.pwsid) AS acked
RETURN cur.n AS revision, size(members) AS listed, [p IN members WHERE NOT p IN acked] AS open_set`;
}

// A drill saved or exported before $max_sales existed ran the full list: three sales deep.
const withSales = (params) => ({ ...params, max_sales: params.max_sales ?? 3 }); // last, as the page passes it: drills compare params as JSON
const run = async (db, cypher, params = {}) => db.query(cypher, { drill: DRILL_ID, ...params });

/** The drill's label, call-list statement, params (parsed) and current revision, or null when none. */
export async function drillInfo(db) {
  const [d] = (await run(db, Q.drill_info)).rows;
  return d ? { ...d, params: withSales(JSON.parse(d.params)) } : null;
}

/** Starts a drill on a call list. query: one of the call-list statement names; params: the ones it ran with. */
export async function startDrill(db, { label, query, params, at = new Date().toISOString() }) {
  if (!LIST_QUERIES.has(query)) throw new Error(`a drill runs on a call list, not ${query}`);
  if (await drillInfo(db)) throw new Error("a drill is already open; end it first");
  await run(db, Q.drill_start, { label, query, params: JSON.stringify(params), at });
}

export async function newRevision(db, at = new Date().toISOString()) {
  return (await run(db, Q.drill_revise, { at })).rows[0]?.revision ?? null;
}

/** Records (on = true) or removes one status for one system, on the current revision. */
export async function mark(db, pwsid, status, on = true, at = new Date().toISOString()) {
  if (!STATUSES.includes(status)) throw new Error(`unknown status ${status}`);
  await run(db, on ? Q.drill_attempt : Q.drill_unmark, on ? { pwsid, status, at } : { pwsid, status });
}

/** Map pwsid -> Set of statuses on the current revision. */
export async function statuses(db) {
  return new Map((await run(db, Q.drill_statuses)).rows.map((r) => [r.pwsid, new Set(r.statuses)]));
}

/** {revision, listed, open, openSet, cypher, params, ms}, or null when no drill is open. One statement. */
export async function openNow(db, info = null) {
  info ??= await drillInfo(db);
  if (!info) return null;
  const cypher = openStatement(db.queries[info.query]);
  const params = { ...info.params, drill: DRILL_ID };
  const r = await db.query(cypher, params);
  const [row] = r.rows;
  return { revision: row.revision, listed: row.listed, open: row.open_set.length, openSet: row.open_set, cypher, params, ms: r.ms, label: info.label };
}

export async function endDrill(db) {
  await run(db, Q.drill_end);
}

/** The drill as JSON, read from the graph. */
export async function exportDrill(db) {
  const rows = (await run(db, Q.drill_export)).rows;
  if (!rows.length) return null;
  const { label, query, params, started } = rows[0];
  return {
    format: FORMAT,
    note: "A communication drill tracker from First Call. Nothing was sent from the page.",
    drill: { label, query, params: JSON.parse(params), started },
    revisions: rows.map((r) => ({ n: r.n, at: r.at, supersedes: r.supersedes })),
    attempts: rows.flatMap((r) => r.attempts.filter(Boolean).map((a) => ({ n: r.n, ...a })))
      .sort((a, b) => a.n - b.n || a.pwsid.localeCompare(b.pwsid) || a.status.localeCompare(b.status)),
  };
}

const isStr = (x) => typeof x === "string";
const isN = (x) => Number.isInteger(x) && x > 0;
/** Why a parsed file is not a drill export, or null. A file is untrusted input: check every field. */
export function drillFileProblem(x) {
  if (!x || typeof x !== "object") return "not a JSON object";
  if (x.format !== FORMAT) return `format is not ${FORMAT}`;
  const d = x.drill;
  if (!d || !isStr(d.label) || !LIST_QUERIES.has(d.query) || !d.params || typeof d.params !== "object" || Array.isArray(d.params)) return "drill needs label, query and params";
  if (!Array.isArray(x.revisions) || !x.revisions.length) return "no revisions";
  // The page only ever writes revisions 1, 2, ..., k, each superseding the one before, so a file must too.
  const revs = [...x.revisions].sort((a, b) => (a?.n ?? 0) - (b?.n ?? 0));
  for (const [i, r] of revs.entries()) {
    if (r?.n !== i + 1 || !isStr(r.at)) return "revisions must be numbered 1, 2, 3, ... with a time each";
    if ((r.supersedes ?? null) !== (i === 0 ? null : i)) return "the revisions must form one chain, each superseding the one before";
  }
  const ns = new Set(revs.map((r) => r.n));
  if (!Array.isArray(x.attempts)) return "attempts must be a list";
  for (const a of x.attempts) {
    if (!ns.has(a?.n) || !isStr(a.pwsid) || !STATUSES.includes(a.status) || !isStr(a.at)) return "each attempt needs n, pwsid, status and at";
  }
  return null;
}

/** Replaces any open drill with the one in the file. Throws with the reason when the file is not a drill export. */
export async function importDrill(db, x) {
  const why = drillFileProblem(x);
  if (why) throw new Error(`Not a drill file: ${why}.`);
  const known = new Set((await db.query("UNWIND $p AS p MATCH (u:Utility {pwsid: p}) RETURN u.pwsid AS pwsid", { p: [...new Set(x.attempts.map((a) => a.pwsid))] })).rows.map((r) => r.pwsid));
  const missing = x.attempts.filter((a) => !known.has(a.pwsid)).map((a) => a.pwsid);
  if (missing.length) throw new Error(`Not a drill file for this graph: no system ${missing[0]}.`);
  // The file's params must run the call-list statement it names, or open now would fail on every load.
  try {
    await db.query(db.queries[x.drill.query], withSales(x.drill.params));
  } catch (err) {
    throw new Error(`Not a drill file for this page: its call list does not run (${err.message}).`);
  }
  const prev = await exportDrill(db);
  try {
    await writeDrill(db, x);
  } catch (err) {
    await endDrill(db); // no half-written drill: put back the one that was open, if any
    if (prev) await writeDrill(db, prev);
    throw err;
  }
}

async function writeDrill(db, x) {
  await endDrill(db);
  const { label, query, params, started } = x.drill;
  await run(db, Q.drill_import_drill, { label, query, params: JSON.stringify(params), started: isStr(started) ? started : null });
  await run(db, Q.drill_import_revisions, { rows: x.revisions.map(({ n, at }) => ({ n, at })) });
  await run(db, Q.drill_import_supersedes, { rows: x.revisions.filter((r) => r.supersedes != null).map(({ n, supersedes }) => ({ n, supersedes })) });
  const seen = new Set();
  const atts = x.attempts.filter((a) => { const k = `${a.n}:${a.pwsid}:${a.status}`; return !seen.has(k) && seen.add(k); });
  await run(db, Q.drill_import_attempts, { rows: atts.map(({ n, pwsid, status, at }) => ({ n, pwsid, status, at })) });
}
