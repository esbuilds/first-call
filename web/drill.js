// The call log (was "Communication drill"; renamed wave 13, U-C4): a tracker for who has acknowledged the current message. Nothing is sent from here.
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
// The scripted sample (web/drill-play.js) carries this label; the page never saves it in the browser.
export const SAMPLE_LABEL = "Sample handoff (an exercise)";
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

/** Each seller that has acknowledged, with how many systems on the list buy water from it and have not. */
export function sellersStatement(listCypher) {
  return `CALL {
${listCypher}
}
WITH collect(pwsid) AS members
${CURRENT}
MATCH (cur)<-[:FOR_REVISION]-(:Attempt {status: 'acknowledged'})-[:TO]->(s:Utility)<-[l:BUYS_FROM]-(b:Utility)
WHERE b.pwsid IN members AND (l.availability = 'P' OR $include_emergency) AND NOT (b.pwsid + '>' + s.pwsid) IN $cut
  AND NOT EXISTS { (cur)<-[:FOR_REVISION]-(:Attempt {status: 'acknowledged'})-[:TO]->(b) }
RETURN s.pwsid AS pwsid, s.name AS seller, count(DISTINCT b) AS buyers_open
ORDER BY buyers_open DESC, seller`;
}

/** The handoff: the list the drill was started on and the list now (each in a CALL subquery), and this revision's
 * replies. pending keeps the list's own order (river order first), so pending[0] is who is next. */
export function handoffStatement(startedCypher, nowCypher) {
  return `CALL {
${startedCypher}
}
WITH collect(pwsid) AS started
CALL {
${nowCypher}
}
WITH started, collect(pwsid) AS now
${CURRENT}
OPTIONAL MATCH (cur)<-[:FOR_REVISION]-(:Attempt {status: 'acknowledged'})-[:TO]->(u:Utility)
WITH started, now, cur, collect(u.pwsid) AS acked
RETURN cur.n AS revision, size(now) AS listed, [p IN now WHERE p IN acked] AS retained,
       [p IN now WHERE NOT p IN acked] AS pending, [p IN started WHERE NOT p IN now] AS removed,
       [p IN acked WHERE NOT p IN now] AS kept_off_list`;
}

// With a sale struck on the page, the drill's list is the same start's list without it (storm mode has no cut).
const CUT_OF = { call_list_one: "call_list_cut", call_list_one_seg: "call_list_cut_seg" };
const listOf = (info, cut) => (cut?.length && CUT_OF[info.query]
  ? { name: CUT_OF[info.query], params: { ...info.params, cut, drill: DRILL_ID } }
  : { name: info.query, params: { ...info.params, drill: DRILL_ID } });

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
  if (!LIST_QUERIES.has(query)) throw new Error(`a call log runs on a call list, not ${query}`);
  if (await drillInfo(db)) throw new Error("a call log is already open; end it first");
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

/** {revision, listed, open, openSet, cypher, params, ms}, or null when no drill is open. One statement.
 * cut: sales struck on the page ("buyer>seller"). The list is recomputed without them; every acknowledgment stays. */
export async function openNow(db, info = null, { cut = null } = {}) {
  info ??= await drillInfo(db);
  if (!info) return null;
  const { name, params } = listOf(info, cut);
  const cypher = openStatement(db.queries[name]);
  const r = await db.query(cypher, params);
  const [row] = r.rows;
  return { revision: row.revision, listed: row.listed, open: row.open_set.length, openSet: row.open_set, cypher, params, ms: r.ms, label: info.label, query: name };
}

/** {rows: [{pwsid, seller, buyers_open}], cypher, params, ms}: sellers that have acknowledged, most open buyers first. */
export async function sellersOpen(db, info = null, { cut = null } = {}) {
  info ??= await drillInfo(db);
  if (!info) return null;
  const { name, params } = listOf(info, cut);
  const cypher = sellersStatement(db.queries[name]);
  const r = await db.query(cypher, { include_emergency: false, cut: [], ...params });
  return { rows: r.rows, cypher, params, ms: r.ms };
}

/** {revision, listed, retained, pending, removed, kept_off_list, cypher, params, ms}: what changed since the drill
 * started (the sales struck now) and where the replies stand. One statement. */
export async function handoff(db, info = null, { cut = null } = {}) {
  info ??= await drillInfo(db);
  if (!info) return null;
  const now = listOf(info, cut);
  const cypher = handoffStatement(db.queries[info.query], db.queries[now.name]);
  const params = { cut: [], ...now.params };
  const r = await db.query(cypher, params);
  return { ...r.rows[0], cypher, params, ms: r.ms };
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
    note: "A call log from First Call. Nothing was sent from the page.",
    drill: { label, query, params: JSON.parse(params), started },
    revisions: rows.map((r) => ({ n: r.n, at: r.at, supersedes: r.supersedes })),
    attempts: rows.flatMap((r) => r.attempts.filter(Boolean).map((a) => ({ n: r.n, ...a })))
      .sort((a, b) => a.n - b.n || a.pwsid.localeCompare(b.pwsid) || a.status.localeCompare(b.status)),
  };
}

// A drill as a link (?drill=): the export, packed so a 77-row drill fits a URL. Per revision: its time, the
// system IDs run together (a PWSID is always 9 characters) and one digit each for its statuses (1 called,
// 2 acknowledged, 3 both). An attempt takes its revision's time, the one thing a link drops.
const b64url = (s) => btoa(String.fromCharCode(...new TextEncoder().encode(s))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const unb64url = (s) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)));
const BIT = { called: 1, acknowledged: 2 };
export function packDrill(x) {
  const r = x.revisions.map((v) => {
    const code = new Map();
    for (const a of x.attempts) if (a.n === v.n) code.set(a.pwsid, (code.get(a.pwsid) ?? 0) | BIT[a.status]);
    return { at: v.at, i: [...code.keys()].join(""), s: [...code.values()].join("") };
  });
  return b64url(JSON.stringify({ v: 2, ...x.drill, r }));
}
/** The export a link holds. Throws on a link that is not one; importDrill then checks it like any file. */
export function unpackDrill(s) {
  let p;
  try {
    p = JSON.parse(unb64url(String(s)));
  } catch {
    throw new Error("Not a call log link: it does not decode.");
  }
  const ok = (v) => typeof v?.i === "string" && typeof v.s === "string" && v.i.length === 9 * v.s.length && /^[1-3]*$/.test(v.s);
  if (p?.v !== 2 || !Array.isArray(p.r) || !p.r.every(ok)) throw new Error("Not a call log link.");
  const { label, query, params, started } = p;
  return {
    format: FORMAT,
    drill: { label, query, params, started },
    revisions: p.r.map((v, i) => ({ n: i + 1, at: v.at, supersedes: i ? i : null })),
    attempts: p.r.flatMap((v, i) => [...v.s].flatMap((c, k) => STATUSES.filter((st) => c & BIT[st])
      .map((status) => ({ n: i + 1, pwsid: v.i.slice(9 * k, 9 * k + 9), status, at: v.at })))),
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
  if (why) throw new Error(`Not a call log file: ${why}.`);
  const known = new Set((await db.query("UNWIND $p AS p MATCH (u:Utility {pwsid: p}) RETURN u.pwsid AS pwsid", { p: [...new Set(x.attempts.map((a) => a.pwsid))] })).rows.map((r) => r.pwsid));
  const missing = x.attempts.filter((a) => !known.has(a.pwsid)).map((a) => a.pwsid);
  if (missing.length) throw new Error(`Not a call log file for this graph: no system ${missing[0]}.`);
  // The file's params must run the call-list statement it names, or open now would fail on every load.
  try {
    await db.query(db.queries[x.drill.query], withSales(x.drill.params));
  } catch (err) {
    throw new Error(`Not a call log file for this page: its call list does not run (${err.message}).`);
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

// ---------------------------------------------------------------- the log as CSV and as a shift handoff (wave 13, U-C4)
// Both read the export (the graph's own record) and the list in its on-screen order. Neither sends anything.
// rows: [{no: "3" or "3.10", pwsid, name, phone}]. A status counts on the current revision only, as "open now" does.
function logged(file, rows) {
  const rev = Math.max(...file.revisions.map((r) => r.n)), at = new Map();
  for (const a of file.attempts) if (a.n === rev) at.set(`${a.pwsid}:${a.status}`, a.at);
  return { rev, rows: rows.map((r) => ({ ...r, called: at.get(`${r.pwsid}:called`) ?? null, acknowledged: at.get(`${r.pwsid}:acknowledged`) ?? null })) };
}
const stateOf = (r) => (r.acknowledged ? "reached" : r.called ? "called, not reached" : "not called");
// A file's times are untrusted: a cell a spreadsheet would run as a formula is kept as text.
const cell = (v) => {
  let s = v == null ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};
// "3.10" as two whole numbers, so a spreadsheet can't read it as 3.1 (Copy list does the same).
export const LOG_COLUMNS = ["Revision", "No.", "Buyer no.", "System", "PWSID", "Phone (SDWIS contact)", "Called at", "Acknowledged at", "Status"];
/** The log as CSV (RFC 4180, CRLF), one line per system on the list. */
export function logCsv(file, rows) {
  const { rev, rows: rs } = logged(file, rows);
  const lines = rs.map((r) => [rev, ...`${r.no}`.split(".").concat("").slice(0, 2), r.name, r.pwsid, r.phone, r.called, r.acknowledged, stateOf(r)]);
  return [LOG_COLUMNS, ...lines].map((l) => l.map(cell).join(",")).join("\r\n") + "\r\n";
}
/** The handoff to the next shift, in plain words: who was reached, who was called and not reached, who is left. */
export function handoffText(file, rows, { now = new Date(), timeZone } = {}) {
  const { rev, rows: rs } = logged(file, rows);
  const t = (v) => {
    const d = new Date(v);
    return isNaN(d) ? String(v) : d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone });
  };
  const line = (r, when = "") => `  ${r.no}  ${r.name}  ${r.phone || "no number on file"}${when && `  ${when}`}`;
  const group = (head, list, when) => [`${head} (${list.length}):`, ...(list.length ? list.map((r) => line(r, when?.(r))) : ["  none"]), ""];
  const reached = rs.filter((r) => r.acknowledged), left = rs.filter((r) => !r.acknowledged);
  return [
    `Call log handoff, ${t(now)}: ${file.drill.label}, message revision ${rev}.`,
    `${left.length} of ${rs.length} systems have not acknowledged it.`,
    "",
    ...group("Reached, acknowledged", reached, (r) => `acknowledged ${t(r.acknowledged)}`),
    ...group("Called, not reached", left.filter((r) => r.called), (r) => `called ${t(r.called)}`),
    ...group("Not called yet", left.filter((r) => !r.called)),
    left.length ? `First open system on the list: ${left[0].no} ${left[0].name}.` : "Every system on the list has acknowledged.",
    "Numbers are SDWIS administrative contacts, not duty lines. Nothing was sent from First Call; this log holds what the caller marked.",
  ].join("\n") + "\n";
}
