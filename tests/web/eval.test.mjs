// The eval board's in-tab grade (web/eval.js) against the harness: same truth, same score, row for row.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { extractAnswer, grade, gradeLine, truthFor, render, preregLink } from "../../web/eval.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const data = JSON.parse(read("web/data/eval.json"));
const committed = JSON.parse(read("eval/truth.json"));
let truths;

before(async () => {
  const db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
  truths = {};
  for (const e of data.events) truths[e.id] = await truthFor(db, e.outfall, data.raleigh_pwsid);
});

test("the truth built in the tab is the committed truth the harness graded against", () => {
  assert.deepEqual(Object.keys(truths), Object.keys(committed));
  for (const [id, t] of Object.entries(committed)) {
    assert.deepEqual(truths[id].rows.map((r) => r.pwsid), t.pwsids, id);
    assert.deepEqual(truths[id].notice, t.notice, id);
    assert.ok(truths[id].rows.every((r) => r.name), `${id}: every system has a name to list`);
  }
});

test("every row in eval.json: the in-tab grade equals the harness row", () => {
  assert.ok(data.rows.length >= 18);
  for (const r of data.rows) {
    const { absentRows, absent, ...g } = grade(r.words, truths[r.event]);
    assert.deepEqual({ ...g, missed: absent }, r.harness, `${r.event} ${r.arm} run ${r.run}`);
    assert.equal(absentRows.length, absent);
  }
});

test("extractAnswer follows eval/grade.py: the last object with pwsids, braces inside strings, bad JSON skipped", () => {
  assert.equal(extractAnswer("no json here"), null);
  assert.equal(extractAnswer('{"pwsids": ["A"]'), null);
  assert.deepEqual(extractAnswer('x {"pwsids": ["A"]} y {"pwsids": ["B"], "note": "a } in a string"}').pwsids, ["B"]);
  assert.deepEqual(extractAnswer('{"other": 1} {"pwsids": ["C"]} {"tail": {"x": 2}}').pwsids, ["C"]);
  assert.deepEqual(extractAnswer('{ not json {"pwsids": ["D"]}').pwsids, ["D"]);
  assert.equal(extractAnswer('{"outer": {"pwsids": ["E"]}}'), null); // a nested answer is not the answer, as in Python
});

test("grade trims, upper-cases and de-duplicates, and wrong types score nothing", () => {
  const truth = { rows: [{ pwsid: "NC0000001", name: "A" }, { pwsid: "NC0000002", name: "B" }], raleigh: "NC0392010", notice: ["NC0000002"] };
  const w = (o) => "```json\n" + JSON.stringify(o) + "\n```";
  const g = grade(w({ pwsids: [" nc0000001 ", "NC0000001", "NC9", 7], raleigh_reached: false, first_system: "nc0000001" }), truth);
  assert.deepEqual({ ...g, absentRows: g.absentRows.map((r) => r.pwsid) },
    { parsed: true, answered: 2, truth: 2, hit: 1, absent: 1, extra: 1, raleigh_ok: true, first_ok: true, notice: 1, notice_hit: 0, absentRows: ["NC0000002"] });
  assert.equal(grade(w({ pwsids: "NC0000001", raleigh_reached: "false" }), truth).raleigh_ok, false);
  assert.equal(gradeLine(grade(null, truth)), "No answer block the grader could read, so it names 0 of 2.");
  assert.equal(gradeLine(g), "Named 1 of 2. 1 on the call list is not in this answer. Also named 1 not on the call list.");
  assert.equal(gradeLine({ parsed: true, hit: 31, truth: 77, absent: 46, extra: 0 }), "Named 31 of 77. 46 on the call list are not in this answer.");
});

test("the board labels dry-run data and keeps the shared wording", () => {
  const html = render(data);
  assert.equal(html.includes('id="dry-run"'), data.dry_run);
  for (const e of data.events) assert.ok(html.includes(`id="event-${e.id}"`));
  // What a visitor reads: the page shell, the rendered board and the in-tab sentences.
  const page = read("web/eval.html").toString() + html + read("web/eval.js").toString().match(/`[^`]*`|"[^"\n]*"/g).join("\n");
  assert.ok(page.includes("Without the graph") && page.includes("With the graph") && page.includes("graded in your browser"));
  assert.doesNotMatch(page, /—|\b(delve|leverage|unlock|empower|harness|elevate|robust|seamless|streamline|landscape|comprehensive|actionable)\b/i);
  assert.doesNotMatch(page, /% more|percent more|more accurate/i);
});

test("the footer links the pushed pre-registration and names the commit the rows record", () => {
  const c = { recorded: "d45fdbc5a7179ba56245e5ca405990d77a85634f", public: "6f60168be92c9d120ad7daae388a77396b8c6426", pushed_at: "2026-11-27T15:28:15+00:00" };
  const link = preregLink({ ...c, pushed_before_rows: true });
  assert.ok(link.includes("/blob/6f60168be92c9d120ad7daae388a77396b8c6426/eval/PREREGISTRATION.md"));
  assert.match(link, /at 6f60168<\/a>, pushed to GitHub on November 27, 2026, before the first live row\. Its tree is identical to d45fdbc, the commit every row records/);
  assert.match(preregLink({ ...c, pushed_before_rows: false }), /pushed to GitHub on November 27, 2026\. Its tree/);
  assert.doesNotMatch(link, /15:28/);
  assert.match(preregLink(undefined), /dry run/);
});

test("the two-agent section's every number is eval/web's: SCORES.md, questions.json and the transcripts", () => {
  // Wave 9 A3: static HTML at the top of eval.html, so it paints first. Recomputed here from the committed files.
  const kinds = Object.fromEntries(JSON.parse(read("eval/web/questions.json")).questions.map((q) => [q.n, q.type]));
  const yesno = Object.keys(kinds).filter((n) => kinds[n] === "yesno").map(Number);
  const lists = Object.keys(kinds).filter((n) => kinds[n] !== "yesno").map(Number);
  const scores = read("eval/web/SCORES.md").toString();
  const rows = [...scores.matchAll(/^\| (graph|web) \| (\d) \| \d+ of 25 \| \d+ of 25 \| [\d.]+, ([\d.]+) \|/gm)].map((m) => ({ agent: m[1], run: +m[2], recall: m[3] }));
  const misses = [...scores.matchAll(/^- (graph|web) run (\d), question (\d+):(.*)$/gm)].map((m) => ({ agent: m[1], run: +m[2], q: +m[3], unknown: m[4].includes("answered unknown") }));
  const runs = 3;
  assert.equal(rows.filter((r) => r.agent === "graph").length, runs);
  assert.equal(rows.filter((r) => r.agent === "web").length, runs);
  const right = (agent, qs) => runs * qs.length - misses.filter((m) => m.agent === agent && qs.includes(m.q)).length;
  const recall = (agent) => rows.filter((r) => r.agent === agent).sort((a, b) => a.run - b.run).map((r) => r.recall).join(", ");
  const page = read("web/eval.html").toString();
  for (const [agent, label] of [["graph", "Graph agent"], ["web", "Web agent"]]) {
    const row = `<tr><th>${label}</th><td>${right(agent, yesno)} of ${runs * yesno.length}</td><td>${right(agent, lists)} of ${runs * lists.length}</td><td>${recall(agent)}</td></tr>`;
    assert.ok(page.includes(row), row);
  }
  assert.ok(page.includes(`<th>Yes/no (${yesno.length} questions x ${runs} runs)</th><th>Lists and counts (${lists.length} questions x ${runs} runs)</th>`));
  // The web agent's right list answers: one question, in every run.
  const webRight = [1, 2, 3].map((r) => lists.filter((q) => !misses.some((m) => m.agent === "web" && m.run === r && m.q === q)));
  assert.ok(webRight.every((qs) => qs.length === 1 && qs[0] === webRight[0][0]), JSON.stringify(webRight));
  const webListMisses = misses.filter((m) => m.agent === "web" && lists.includes(m.q));
  const unknown = webListMisses.filter((m) => m.unknown).length;
  assert.ok(page.includes(`The web agent's ${right("web", lists)} are question ${webRight[0][0]} (which systems Oak Island buys from), right in all three runs. `
    + `Of its other ${webListMisses.length} list and count answers, ${unknown} were "unknown" and ${webListMisses.length - unknown} were wrong.`));
  // The timeout hint: graph answers whose transcript holds the tool's 10 s reply.
  const dir = "eval/web/transcripts/graph";
  const files = readdirSync(new URL(`../../${dir}`, import.meta.url)).flatMap((r) => readdirSync(new URL(`../../${dir}/${r}`, import.meta.url)).map((q) => `${dir}/${r}/${q}`));
  const hinted = files.filter((p) => read(p).toString().includes("Query timed out after 10 s")).length;
  assert.ok(page.includes(`In ${hinted} of the graph agent's ${files.length} answers, at least one query ran past 10 seconds`), `${hinted} of ${files.length}`);
  // It comes first in <main>, before Hop Decay and the spill eval.
  const at = (id) => page.indexOf(`id="${id}"`);
  assert.ok(at("two-agents") > 0 && at("two-agents") < at("hops") && at("hops") < at("spill") && at("spill") < at("board"));
});
