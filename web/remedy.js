// "The plan's own remedy" (wave 12 D3; before and after since 2026-12-08). call_list_one as it shipped until Dec 8
// (call_list_one_before in data/queries.json) makes PROFILE flag one Estimation miss: the intake match is estimated at
// 700 rows and keeps 31, from a `cheapest` start at the Seg end. The notification's remedy text, the same for every
// Estimation miss, lists two fixes: "add the selective predicate at the scan, or reorder the join". call_list_one now
// takes the reorder (the intake match starts from Intake) and also moves the sale filter into the pattern as an inline
// relationship predicate. This example profiles the before and the statement the page runs, side by side in the Edit
// worker, so a judge sees the effect in the engine's own counts. app.js passes call_list_one; the before is rebuilt
// from it by undoing the two edits, and tests/web/remedy.test.mjs holds that equal to call_list_one_before.
import { esc } from "./esc.js";

const EDITS = [
  ["MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)\nMATCH (u:Utility)-[:OPERATES]->(i)\n",
   "MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)\n"],
  ["MATCH chain = (u)<-[l:BUYS_FROM WHERE l.availability = 'P' OR $include_emergency]-{0,3}(b:Utility)\nWHERE ",
   "MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)\nWHERE all(l IN relationships(chain) WHERE l.availability = 'P' OR $include_emergency)\n  AND "],
  ["AS conservative,\n       b.own_source AS own_source\n", "AS conservative\n"], // a column added after Dec 8; the before has none
];
export const REMEDY_PARAMS = { start_id: "NC0026123001", include_emergency: false, max_sales: 3 }; // Asheboro WWTP, the first screen's start

/** call_list_one as it shipped until 2026-12-08, rebuilt from call_list_one, or null if call_list_one no longer has both edits. */
export function beforeOf(callListOne) {
  if (typeof callListOne !== "string" || EDITS.some(([now]) => callListOne.split(now).length !== 2)) return null;
  return EDITS.reduce((q, [now, was]) => q.replace(now, was), callListOne);
}

/** The text the editor shows: call_list_one as the page runs it, with a comment line; null (the button says so) if there is no before. */
export function remedyText(callListOne) {
  if (!beforeOf(callListOne)) return null;
  return "// call_list_one as the page runs it: the intake match starts from Intake (one of the two fixes the engine's Estimation miss text lists), and the sale filter is checked during the walk\n"
    + callListOne;
}

/** The two Edit-worker messages, the before then call_list_one, both as PROFILE. The worker's guard checks each (db.js editRun). */
export const remedyRuns = (callListOne, text) => [beforeOf(callListOne), text].map((cypher) => ({ cypher, params: REMEDY_PARAMS, profile: true }));

const INTAKE_MATCH = /OPERATES|DRAWS_FROM/;
const SALES = /BUYS_FROM\*/;
/** Operators, total db hits, warnings ({title, remedy}), the intake match's operators ({reads, estimated, rows}) and the sales walk's db hits in a PROFILE tree. */
export function planTotals(plan) {
  let operators = 0, dbHits = 0, salesHits = 0;
  const warnings = [], intake = [];
  const walk = (n) => {
    operators++;
    dbHits += n.actual?.db_hits ?? 0;
    if (n.actual && INTAKE_MATCH.test(n.details ?? "")) intake.push({ reads: n.actual.node_reads, estimated: n.estimated_rows, rows: n.actual.rows });
    if (n.actual && SALES.test(n.details ?? "")) salesHits += n.actual.db_hits;
    for (const w of n.warnings ?? []) warnings.push(typeof w === "string" ? { title: w } : w);
    (n.children ?? []).forEach(walk);
  };
  walk(plan.root);
  return { operators, dbHits, warnings, intake, salesHits };
}

const int = (n) => Number(n).toLocaleString("en-US");
const reads = (t) => {
  const r = t.intake.map((x) => x.reads).sort((x, y) => y - x);
  return `intake match ${int(r.reduce((a, b) => a + b, 0))} node reads${r.length > 1 ? ` (${r.map(int).join(" + ")})` : ""}`;
};
const line = (label, r, t) => `<p class="ope"><b>${label}</b>: ${t.operators} operators · ${int(r.rows.length)} rows · ${int(t.dbHits)} db hits · ${reads(t)} · `
  + `sales walk ${int(t.salesHits)} db hits · ${t.warnings.length ? esc(t.warnings.map((w) => w.title).join(", ")) : "no warning"}</p>`;

/** The comparison for two PROFILE runs ({rows, plan}) from the Edit worker: the before, then call_list_one. */
export function remedyHtml(orig, rem) {
  const a = planTotals(orig.plan), b = planTotals(rem.plan);
  // row for row on the before's columns; call_list_one also returns own_source, added after Dec 8
  const cols = Object.keys(orig.rows[0] ?? {}), pick = (r) => cols.map((c) => r[c]);
  const same = orig.rows.length === rem.rows.length && JSON.stringify(orig.rows.map(pick)) === JSON.stringify(rem.rows.map(pick));
  const said = a.warnings.find((w) => w.remedy)?.remedy;
  const est = b.intake.find((x) => x.estimated != null && x.estimated < 10 * x.rows);
  return `<p class="phead">The plan's own remedy, both profiled in this tab from Asheboro WWTP</p>`
    + line("Before (call_list_one until Dec 8)", orig, a)
    + (said ? `<p class="ope">The engine's remedy text for an Estimation miss: "${esc(said)}"</p>` : "")
    + line("call_list_one now", rem, b)
    + (est ? `<p class="ope">Its intake match starts from Intake, estimated at ${int(est.estimated)} rows and gets ${int(est.rows)}, under the 10x line that raises an Estimation miss. The reorder is one of the two fixes that text lists; this join is our choice. The sale filter is now part of the pattern, so the walk checks it as it goes.</p>` : "")
    + `<p class="ope">${same ? `Same ${int(rem.rows.length)} rows, row for row.` : "The rows differ from the before's."} Its plan:</p>`;
}
