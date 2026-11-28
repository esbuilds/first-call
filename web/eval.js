// The eval board (eval.html): the same question with and without the graph. Only the model's words
// come from the recording (data/eval.json, written by tools/export_eval.py). This tab builds the true
// call list for each outfall in relate-wasm with call_list_one and grades every answer again, with
// the rules eval/grade.py uses: the last JSON object holding "pwsids", ids trimmed, upper-cased and
// de-duplicated. tests/web/eval.test.mjs holds this grade to the harness's row for row.
import { openDb } from "./db.js";
import { callListOne } from "./calllist.js";
import { esc } from "./esc.js";

export const REPO = "https://github.com/esbuilds/first-call";
export const ARM_LABEL = { flat: "Without the graph", relate: "With the graph", "relate-schema-only": "With the graph, no query given" };
export const ARM_NOTE = {
  flat: "Seven public files as they were downloaded, and four file tools: list, grep, read lines, filter rows.",
  relate: "Relate's MCP server on the graph, with the agent prompt that holds the call-list query.",
  "relate-schema-only": "The same server with a short prompt and no query: it reads the schema and writes its own Cypher.",
};
// The same statement as eval/truth.py: the systems a state notice about the outfall names.
export const NOTICE_STMT = "MATCH (n:Notice)-[:ABOUT]->(o:Outfall {id: $id}) MATCH (n)-[:NAMED]->(u:Utility) RETURN DISTINCT u.pwsid AS pwsid ORDER BY pwsid";

/** End of the JSON value that starts with "{" at i (string-aware brace match), or -1. */
function objectEnd(text, i) {
  let depth = 0;
  let str = false;
  for (let j = i; j < text.length; j++) {
    const c = text[j];
    if (str) {
      if (c === "\\") j++;
      else if (c === '"') str = false;
    } else if (c === '"') str = true;
    else if (c === "{" || c === "[") depth++;
    else if (c === "}" || c === "]") {
      depth--;
      if (depth === 0) return j + 1;
      if (depth < 0) return -1;
    }
  }
  return -1;
}

/** The last JSON object in text that has a "pwsids" key, or null (eval/grade.py extract_answer). */
export function extractAnswer(text) {
  let found = null;
  let i = text.indexOf("{");
  while (i !== -1) {
    const end = objectEnd(text, i);
    let obj;
    try {
      if (end === -1) throw new Error("open");
      obj = JSON.parse(text.slice(i, end));
    } catch {
      i = text.indexOf("{", i + 1);
      continue;
    }
    if (obj && typeof obj === "object" && !Array.isArray(obj) && "pwsids" in obj) found = obj;
    i = text.indexOf("{", end);
  }
  return found;
}

const ids = (v) => new Set(Array.isArray(v) ? v.filter((x) => typeof x === "string" && x.trim()).map((x) => x.trim().toUpperCase()) : []);

/** truth: {rows: [{pwsid, name}], raleigh, notice: [pwsid]}. The fields eval/grade.py scores (its count of true systems the
 *  answer lacks is `absent` here), plus those systems' rows. */
export function grade(words, truth) {
  const want = new Set(truth.rows.map((r) => r.pwsid));
  const notice = new Set(truth.notice);
  const answer = extractAnswer(words ?? "");
  const got = answer ? ids(answer.pwsids) : new Set();
  const hit = [...got].filter((p) => want.has(p)).length;
  const first = answer?.first_system;
  const truthRaleigh = want.has(truth.raleigh);
  return {
    parsed: answer !== null,
    answered: got.size,
    truth: want.size,
    hit,
    absent: want.size - hit,
    extra: got.size - hit,
    raleigh_ok: !!answer && typeof answer.raleigh_reached === "boolean" && answer.raleigh_reached === truthRaleigh,
    first_ok: typeof first === "string" && first.trim().toUpperCase() === (truth.rows[0]?.pwsid ?? null),
    notice: notice.size,
    notice_hit: [...got].filter((p) => notice.has(p)).length,
    absentRows: truth.rows.filter((r) => !got.has(r.pwsid)),
  };
}

/** The truth for one outfall, built in this tab: call_list_one (permanent sales, three deep) and the notice rows. */
export async function truthFor(db, outfall, raleigh) {
  const list = await callListOne(db, outfall);
  const notice = (await db.query(NOTICE_STMT, { id: outfall })).rows.map((r) => r.pwsid);
  return { rows: list.rows.map((r) => ({ pwsid: r.pwsid, name: r.name })), raleigh, notice };
}

/** "Named 31 of 77. 46 on the call list are not in this answer." and what goes with it, as plain sentences. */
export function gradeLine(g) {
  if (!g.parsed) return `No answer block the grader could read, so it names 0 of ${g.truth}.`;
  const absent = g.absent === 1 ? "1 on the call list is not in this answer." : `${g.absent} on the call list are not in this answer.`;
  return `Named ${g.hit} of ${g.truth}.` + (g.absent ? ` ${absent}` : "") + (g.extra ? ` Also named ${g.extra} not on the call list.` : "");
}

// ------------------------------------------------------------------ the page
/** The footer's link to the pre-registration: the pushed commit, and the local one every row records. */
export function preregLink(c) {
  if (!c) return `<a href="${REPO}/blob/main/eval/PREREGISTRATION.md">eval/PREREGISTRATION.md</a> (dry run: no pre-registered commit)`;
  const when = `pushed to GitHub on ${date(c.pushed_at)}${c.pushed_before_rows ? ", before the first live row" : ""}`;
  return `<a href="${REPO}/blob/${esc(c.public)}/eval/PREREGISTRATION.md">eval/PREREGISTRATION.md at ${esc(c.public.slice(0, 7))}</a>, `
    + `${when}. Its tree is identical to ${esc(c.recorded.slice(0, 7))}, the commit every row records`;
}
const n = (x) => Number(x).toLocaleString("en-US");
const count = (x, one, many) => `${n(x)} ${x === 1 ? one : many}`;
const date = (iso) => new Date(iso).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" });

function column(data, event, arm) {
  const runs = data.rows.filter((r) => r.event === event.id && r.arm === arm);
  const med = runs.find((r) => r.run === data.median_run[`${event.id}/${arm}`]) ?? runs[0];
  if (!med) return "";
  const status = med.status === "ok" ? "" : ` It ended on its ${med.status === "budget" ? "budget" : "status"}: ${esc(med.reason ?? med.status)}.`;
  const links = runs.filter((r) => r.transcript).map((r) => `<a href="${REPO}/blob/main/${esc(r.transcript)}">run ${r.run}</a>`).join(", ");
  return `<article class="arm arm-${esc(arm)}">
  <h3>${esc(ARM_LABEL[arm] ?? arm)}</h3>
  <p class="note">${esc(ARM_NOTE[arm] ?? "")}</p>
  <p class="grade" data-key="${esc(event.id)}/${esc(arm)}/${med.run}">Grading in your browser.</p>
  <details class="absent" hidden><summary></summary><ol></ol></details>
  <p class="facts" data-key="${esc(event.id)}/${esc(arm)}/${med.run}"></p>
  <p class="meta">Median run, run ${med.run} of ${runs.length}: ${count(med.tool_calls, "tool call", "tool calls")}, ${n(med.input_tokens)} input tokens, ${n(med.output_tokens)} output tokens.${status}</p>
  <h4>The model's recorded words</h4>
  <pre class="words">${esc(med.words || "(no words: the run ended before an answer)")}</pre>
  <p class="runs">Every run, graded here: ${runs.map((r) => `<span data-run="${esc(event.id)}/${esc(arm)}/${r.run}">run ${r.run}: grading</span>`).join("; ")}.</p>
  ${links ? `<p class="links">Transcripts: ${links}.</p>` : ""}
</article>`;
}

export function render(data) {
  const banner = data.dry_run
    ? `<p class="dry" id="dry-run">Dry-run data. A scripted stub stands in for the model in every run below. These rows test this page and measure nothing. The recorded runs replace them.</p>`
    : "";
  const events = data.events.map((e) => `<section class="event" id="event-${esc(e.id)}">
  <h2>${esc(e.name)} <span class="mono">${esc(e.outfall)}</span></h2>
  <p class="lead">${esc(e.question.split("\n\n")[0])}</p>
  <details class="question"><summary>The whole question, the same in every arm</summary><pre>${esc(e.question)}</pre></details>
  <div class="arms">${data.arms.map((a) => column(data, e, a)).join("")}</div>
</section>`).join("");
  return banner + missingArms(data) + events;
}

/** Said once, above the outfalls, when a recorded arm has no rows (the schema-only arm in the full run). */
function missingArms(data) {
  if (data.dry_run || data.arms.includes("relate-schema-only")) return "";
  return `<p class="note" id="schema-only-note">The schema-only arm (the graph with no query given) ran once, in the pilot. Its first open-ended path query stopped Relate's MCP server, and every later call failed, so the full run left that arm out. It is optional and not in the pass line. <a href="${REPO}/blob/main/eval/results/pilot/transcripts/asheboro-relate-schema-only-1.json">The pilot transcript</a>.</p>`;
}

function fill(root, data, truths) {
  for (const r of data.rows) {
    const key = `${r.event}/${r.arm}/${r.run}`;
    const g = grade(r.words, truths[r.event]);
    const run = root.querySelector(`[data-run="${CSS.escape(key)}"]`);
    if (run) run.textContent = `run ${r.run}: ${g.parsed ? `${g.hit} of ${g.truth} named` + (g.extra ? `, ${g.extra} extra` : "") : "no answer"}`;
    const line = root.querySelector(`.grade[data-key="${CSS.escape(key)}"]`);
    if (!line) continue;
    line.textContent = gradeLine(g);
    const facts = root.querySelector(`.facts[data-key="${CSS.escape(key)}"]`);
    const yes = (ok) => (ok ? "answered right" : "answered wrong");
    facts.textContent = `Does it reach Raleigh: ${yes(g.raleigh_ok)}. First system on the river: ${yes(g.first_ok)}.`
      + (g.notice ? ` The state's notice named ${g.notice}; this answer has ${g.notice_hit} of them.` : "");
    const absent = line.parentElement.querySelector(".absent");
    if (g.absentRows.length) {
      absent.hidden = false;
      absent.querySelector("summary").textContent = `The ${g.absentRows.length} on the call list this answer does not name`;
      absent.querySelector("ol").innerHTML = g.absentRows.map((m) => `<li>${esc(m.name)} <span class="mono">${esc(m.pwsid)}</span></li>`).join("");
    }
  }
  root.querySelector("#graded").textContent = "graded in your browser just now";
}

// ------------------------------------------------------------------ the open-weights section
// The second section (data/eval-open.json, from tools/export_open.py): Qwen3.5-4B in a browser tab. A different
// model, runner and limits from the section above, so its numbers are never set beside that section's. The grade
// is the recorder's: eval/grade.py on the words, the same grader on the rows of the model's last downstream_call_list
// call, and right_call from that call's arguments (tools/record_open.py score()). tests/web/eval-open.test.mjs holds
// this grade to rows.jsonl line by line.

/** eval/grade.py's fields for one answer. `absent` is the count of systems the answer does not name, as grade.py counts them. */
export function gradeFull(words, truth) {
  const g = grade(words, truth);
  return {
    parsed: g.parsed, answered: g.answered, truth: g.truth, hit: g.hit, absent: g.absent, extra: g.extra,
    recall: g.truth ? g.hit / g.truth : 1,
    precision: g.answered ? g.hit / g.answered : null,
    raleigh_ok: g.raleigh_ok, first_ok: g.first_ok,
    notice: g.notice, notice_hit: g.notice_hit,
    notice_recall: g.notice ? g.notice_hit / g.notice : null,
  };
}

/** The text the recorder graded: the "final" object of the model's last reply, as a json fence, or null when the reply
 *  has no final object (record_open.py run_one and answer_text). */
export function answerText(reply) {
  let obj;
  try {
    obj = JSON.parse(reply);
  } catch {
    return null;
  }
  if (!obj || typeof obj !== "object" || Array.isArray(obj) || !("final" in obj)) return null;
  return "```json\n" + JSON.stringify(obj.final) + "\n```";
}

/** One recorded line graded in the tab: `words` (the model's last reply), `rows` (graph arm: the list its last
 *  downstream_call_list returned, graded as the recorder grades it) and `right_call` (graph arm: asked for this
 *  outfall, not the emergency list; false when no call returned rows). */
export function gradeOpenRow(row, truth, event, raleigh) {
  const words = gradeFull(answerText(row.words), truth);
  if (row.arm !== "graph") return { words, rows: null, right_call: null };
  if (!row.list) return { words, rows: null, right_call: false };
  const ids = row.list.pwsids;
  const obj = { pwsids: ids, raleigh_reached: ids.includes(raleigh), first_system: ids[0] ?? null };
  const a = row.list.args;
  return {
    words,
    rows: gradeFull("```json\n" + JSON.stringify(obj) + "\n```", truth),
    right_call: a.from === "outfall" && a.start_id === event.outfall && !a.include_emergency,
  };
}

/** The median run of a cell by recall over the runs that finished (ties go to the lower run number), as export_eval.median_run. */
export function medianRun(runs) {
  const done = runs.slice().sort((a, b) => a.recall - b.recall || a.run - b.run);
  return done.length ? done[(done.length - 1) >> 1] : null;
}

export function openPreregLink(p) {
  return `<a href="${REPO}/blob/${esc(p.public)}/eval/open/PREREGISTRATION.md">eval/open/PREREGISTRATION.md at ${esc(p.public.slice(0, 7))}</a>, `
    + `pushed to GitHub before the first live row. Its tree is identical to ${esc(p.recorded.slice(0, 7))}, the commit every row records`;
}

const slot = (event, role) => `data-open-event="${esc(event)}" data-open-role="${esc(role)}"`;
const NO_WORDS = "(no words: the run ended before an answer)";

export function renderOpen(open) {
  const sections = open.events.map((e) => `<section class="open-event" id="open-${esc(e.id)}">
  <h3>${esc(e.name)} <span class="mono">${esc(e.outfall)}</span></h3>
  <dl class="open-lines">
    <dt>Files</dt><dd ${slot(e.id, "files")}>Grading in your browser.</dd>
    <dt>Graph, in the model's words</dt><dd ${slot(e.id, "words")}>Grading in your browser.</dd>
    <dt>Graph, from the rows</dt><dd ${slot(e.id, "rows")}>Grading in your browser.</dd>
  </dl>
  <p class="runs" ${slot(e.id, "runs")}></p>
  <details class="words-open"><summary>The model's recorded words, median run of each arm</summary>
    <h4>Files</h4><pre class="words" ${slot(e.id, "words-files")}></pre>
    <h4>Graph</h4><pre class="words" ${slot(e.id, "words-graph")}></pre>
  </details>
</section>`).join("");
  return `<section id="open-board" class="open-board">
  <h2>Qwen3.5-4B, 2.4 GB, run in a browser tab, recorded</h2>
  <p class="lead" id="open-headline">Grading in your browser.</p>
  <p class="note">A different model, runner and set of limits from the section above. Its numbers are not set beside that section's, and nothing here compares the two. Recorded ${date(open.recorded)}.</p>
  <p class="note">Three runs each way on each outfall, in one Chrome tab on this machine's GPU through WebGPU. "Files" is the flat arm: the public files with four file tools, 16,384 tokens of context, and results cut at 6,000 characters. "Graph" is the page's own five tools, run in this tab's relate-wasm over the same graph. Runs 1 to 3 of the first three lines of rows.jsonl ran in one browser session. Every other run ran in a fresh browser (eval/open/each.py). The recorder is the same in both.</p>
  ${sections}
  <div class="open-notes">
    <h4>What the recorded runs show, and what they do not</h4>
    <ul>
      <li>The model's words and the graph's rows agreed in 8 of 9 graph runs. In Chemours run 3 the words named 13 of 14: NC7065007 was not in the answer. The list from that run's rows was 14 of 14.</li>
      <li>raleigh_reached is false in the truth for all three outfalls, so an empty answer that says false scores right. That fact does not separate the arms here.</li>
      <li>first_system was wrong in all 9 files runs and right in all 9 graph runs.</li>
      <li>Every files run hit the 300 second cap and gave an empty list on its closing request.</li>
    </ul>
  </div>
  <p class="note">Twenty attempts made the 18 kept runs. One attempt ended in a grammar error on its second reply and was rerun; its line is in rows.jsonl and not counted here. One attempt was killed by hand after about 51 minutes with no reply and wrote no row.</p>
  <p class="note">To rerun: <span class="mono">make eval-open-dry</span> runs all 18 in the tab with a scripted stub, with no model and no weights. <span class="mono">make eval-open</span> is the live recorder. It downloads WebLLM and about 2.4 GB of weights once, outside the repo, and needs Chrome with WebGPU and the repo's .venv. No key is read.</p>
  <p class="foot">Pre-registration for this section: <span id="open-prereg">eval/open/PREREGISTRATION.md</span>.</p>
</section>`;
}

/** "77 of 77 for Asheboro, 14 of 14 for Chemours and 78 of 78 for Osborne". */
function joinPlain(items) {
  return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`;
}

/** "Every run, graded here: files run 1, single session: 0 of 77 in the words; graph run 1, each.py: 77 of 77 in the words, 77 of 77 from the rows." */
function runsLine(kept, graded) {
  const parts = kept.slice().sort((a, b) => a.arm.localeCompare(b.arm) || a.run - b.run).map((r) => {
    const g = graded.get(r);
    const arm = r.arm === "flat" ? "files" : "graph";
    const rows = g.rows ? `, ${g.rows.hit} of ${g.rows.truth} from the rows` : "";
    return `${arm} run ${r.run}, ${r.setup}: ${g.words.hit} of ${g.words.truth} in the words${rows}`;
  });
  return `Every run, graded here: ${parts.join("; ")}.`;
}

/** Grades every recorded line in the tab and fills the section. `truths` is main()'s map of event id to truth. */
function fillOpen(root, open, truths) {
  const at = (event, role) => root.querySelector(`[data-open-event="${CSS.escape(event)}"][data-open-role="${CSS.escape(role)}"]`);
  const flat = [];
  const graph = [];
  for (const e of open.events) {
    const kept = open.rows.filter((r) => r.event === e.id && r.status !== "error");
    const graded = new Map(kept.map((r) => [r, gradeOpenRow(r, truths[e.id], e, open.raleigh_pwsid)]));
    const med = {};
    for (const arm of ["flat", "graph"]) {
      const runs = kept.filter((r) => r.arm === arm).map((r) => ({ run: r.run, recall: graded.get(r).words.recall, row: r }));
      med[arm] = medianRun(runs)?.row ?? null;
    }
    const files = med.flat && graded.get(med.flat);
    const words = med.graph && graded.get(med.graph);
    at(e.id, "files").textContent = files ? gradeLine(files.words) : "No run.";
    at(e.id, "words").textContent = words ? gradeLine(words.words) : "No run.";
    at(e.id, "rows").textContent = words?.rows ? gradeLine(words.rows) : "No list from the rows.";
    at(e.id, "words-files").textContent = med.flat?.words || NO_WORDS;
    at(e.id, "words-graph").textContent = med.graph?.words || NO_WORDS;
    at(e.id, "runs").textContent = runsLine(kept, graded);
    const short = e.id.charAt(0).toUpperCase() + e.id.slice(1);
    if (files) flat.push(`${files.words.hit} of ${files.words.truth} for ${short}`);
    if (words) graph.push(`${words.words.hit} of ${words.words.truth} for ${short}`);
  }
  root.querySelector("#open-headline").textContent = `In the median run, the model's words named ${joinPlain(graph)} with the graph. With the files, the median run named ${joinPlain(flat)}.`;
  root.querySelector("#open-prereg").innerHTML = openPreregLink(open.prereg.at(-1));
}

async function main() {
  const root = document.querySelector("main");
  const data = await (await fetch("data/eval.json")).json();
  const open = await (await fetch("data/eval-open.json")).json();
  root.querySelector("#board").innerHTML = render(data);
  root.querySelector("#board-open").innerHTML = renderOpen(open);
  root.querySelector("#recorded").textContent = data.recorded ? `Recorded ${date(data.recorded)}` : "Not recorded yet";
  root.querySelector("#prereg").innerHTML = preregLink(data.prereg_commits.at(-1));
  document.body.dataset.painted = String(Math.round(performance.now())); // ms since navigation start
  try {
    const db = await openDb();
    root.querySelector("#statement").textContent = db.queries.call_list_one;
    const truths = {};
    for (const e of data.events) truths[e.id] = await truthFor(db, e.outfall, data.raleigh_pwsid);
    fill(root, data, truths);
    fillOpen(root, open, truths);
    document.body.dataset.graded = String(Math.round(performance.now()));
  } catch (err) {
    root.querySelector("#graded").textContent = `not graded: the graph did not load in this tab (${err.message})`;
  }
}

if (typeof document !== "undefined") main();
