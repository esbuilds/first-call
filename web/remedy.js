// "The plan's own remedy" (wave 12 D3). PROFILE on call_list_one flags one Estimation miss: the intake match is estimated at
// 700 rows and keeps 31, after 6,552 node reads from a `cheapest` start at the Seg end (#2). The notification's remedy text,
// the same for every Estimation miss, lists two fixes: "add the selective predicate at the scan, or reorder the join". This
// example takes the reorder (our choice of join): call_list_one with that one match started from Intake, profiled beside the
// original in the Edit worker, so a judge sees the effect in the engine's own counts. call_list_one itself is unchanged: its 16 operators are pinned in the story, the tests and the video.
import { esc } from "./esc.js";

const FROM = "MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)\n";
const TO = "MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)\nMATCH (u:Utility)-[:OPERATES]->(i)\n";
export const REMEDY_PARAMS = { start_id: "NC0026123001", include_emergency: false, max_sales: 3 }; // Asheboro WWTP, the first screen's start

/** call_list_one with its intake match reordered, or null if the statement no longer has that match (then the button hides). */
export function remedyText(callListOne) {
  if (typeof callListOne !== "string" || callListOne.split(FROM).length !== 2) return null;
  return "// The plan's own remedy: call_list_one with the intake match started from Intake (a reorder, one of the two fixes the engine's Estimation miss text lists)\n"
    + callListOne.replace(FROM, TO);
}

/** The two Edit-worker messages, the original then the remedy, both as PROFILE. The worker's guard checks each (db.js editRun). */
export const remedyRuns = (callListOne, text) => [callListOne, text].map((cypher) => ({ cypher, params: REMEDY_PARAMS, profile: true }));

const INTAKE_MATCH = /OPERATES|DRAWS_FROM/;
/** Operators, total db hits, warnings ({title, remedy}) and the intake match's operators ({reads, estimated, rows}) in a PROFILE tree. */
export function planTotals(plan) {
  let operators = 0, dbHits = 0;
  const warnings = [], intake = [];
  const walk = (n) => {
    operators++;
    dbHits += n.actual?.db_hits ?? 0;
    if (n.actual && INTAKE_MATCH.test(n.details ?? "")) intake.push({ reads: n.actual.node_reads, estimated: n.estimated_rows, rows: n.actual.rows });
    for (const w of n.warnings ?? []) warnings.push(typeof w === "string" ? { title: w } : w);
    (n.children ?? []).forEach(walk);
  };
  walk(plan.root);
  return { operators, dbHits, warnings, intake };
}

const int = (n) => Number(n).toLocaleString("en-US");
const reads = (t) => {
  const r = t.intake.map((x) => x.reads).sort((x, y) => y - x);
  return `intake match ${int(r.reduce((a, b) => a + b, 0))} node reads${r.length > 1 ? ` (${r.map(int).join(" + ")})` : ""}`;
};
const line = (label, r, t) => `<p class="ope"><b>${label}</b>: ${t.operators} operators · ${int(r.rows.length)} rows · ${int(t.dbHits)} db hits · ${reads(t)} · `
  + `${t.warnings.length ? esc(t.warnings.map((w) => w.title).join(", ")) : "no warning"}</p>`;

/** The two-line comparison for two PROFILE runs ({rows, plan}) from the Edit worker: the original, then the remedy. */
export function remedyHtml(orig, rem) {
  const a = planTotals(orig.plan), b = planTotals(rem.plan);
  const same = orig.rows.length === rem.rows.length && JSON.stringify(orig.rows) === JSON.stringify(rem.rows);
  const said = a.warnings.find((w) => w.remedy)?.remedy;
  const est = b.intake.find((x) => x.estimated != null && x.estimated < 10 * x.rows);
  return `<p class="phead">The plan's own remedy, both profiled in this tab from Asheboro WWTP</p>`
    + line("call_list_one", orig, a)
    + (said ? `<p class="ope">The engine's remedy text for an Estimation miss: "${esc(said)}"</p>` : "")
    + line("Intake match started from Intake", rem, b)
    + (est ? `<p class="ope">Its intake match is estimated at ${int(est.estimated)} rows and gets ${int(est.rows)}, under the 10x line that raises an Estimation miss. The reorder is one of the two fixes that text lists; this join is our choice.</p>` : "")
    + `<p class="ope">${same ? `Same ${int(rem.rows.length)} rows, row for row.` : "The rows differ from call_list_one's."} Its plan:</p>`;
}
