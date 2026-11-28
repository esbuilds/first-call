// The open-weights section of the eval board (web/eval.js, data/eval-open.json): the in-tab grade equals the
// recorder's row for every line of eval/open/results/rows.jsonl, and the sentences the section states hold.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { answerText, extractAnswer, gradeOpenRow, medianRun, openPreregLink, renderOpen, truthFor } from "../../web/eval.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const data = JSON.parse(read("web/data/eval-open.json"));
const lines = read("eval/open/results/rows.jsonl").toString().split("\n").filter((x) => x.trim()).map((x) => JSON.parse(x));
const setups = JSON.parse(read("eval/open/results/setup.json")).rows;
const truths = {};
const eventOf = (id) => data.events.find((e) => e.id === id);

before(async () => {
  const db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
  for (const e of data.events) truths[e.id] = await truthFor(db, e.outfall, data.raleigh_pwsid);
});

// The fields the recorder writes for a kept row (the grade and the call), taken from rows.jsonl line by line.
const GRADE = ["parsed", "answered", "truth", "hit", "missed", "extra", "recall", "precision", "raleigh_ok", "first_ok", "notice", "notice_hit", "notice_recall"];

test("the data file carries every line of rows.jsonl, in order, with its setup", () => {
  assert.equal(lines.length, 19);
  assert.equal(data.rows.length, lines.length);
  data.rows.forEach((r, i) => {
    assert.equal(r.line, i + 1);
    assert.equal(r.setup, setups[i].setup, `line ${r.line}`);
    assert.equal(r.status, lines[i].status, `line ${r.line}`);
    assert.equal(r.event, lines[i].event);
    assert.equal(r.arm, lines[i].arm);
    assert.equal(r.run, lines[i].run);
  });
  assert.deepEqual(data.rows.slice(0, 3).map((r) => r.setup), ["single session", "single session", "single session"]);
  assert.ok(data.rows.slice(3).every((r) => r.setup === "each.py"));
});

test("every line of rows.jsonl: the in-tab grade equals the recorded row, field for field", () => {
  for (const r of data.rows) {
    const rec = lines[r.line - 1];
    const { words, rows, right_call } = gradeOpenRow(r, truths[r.event], eventOf(r.event), data.raleigh_pwsid);
    const { absent, ...rest } = words;
    assert.deepEqual({ ...rest, missed: absent }, Object.fromEntries(GRADE.map((k) => [k, rec[k]])), `line ${r.line} words`);
    if (rec.rows_grade === null) assert.equal(rows, null, `line ${r.line} rows`);
    else {
      const { absent: a2, ...rrest } = rows;
      assert.deepEqual({ ...rrest, missed: a2 }, rec.rows_grade, `line ${r.line} rows`);
    }
    assert.equal(right_call, rec.right_call, `line ${r.line} right_call`);
  }
});

test("the statements the section makes hold for the recorded lines", () => {
  const kept = data.rows.filter((r) => r.status !== "error");
  assert.equal(kept.length, 18);
  const graph = kept.filter((r) => r.arm === "graph").map((r) => gradeOpenRow(r, truths[r.event], eventOf(r.event), data.raleigh_pwsid));
  const files = kept.filter((r) => r.arm === "flat").map((r) => gradeOpenRow(r, truths[r.event], eventOf(r.event), data.raleigh_pwsid));
  assert.equal(graph.length, 9);
  assert.equal(files.length, 9);
  assert.equal(graph.filter((g) => g.words.hit === g.rows.hit).length, 8, "words and rows agree in 8 of 9 graph runs");
  const chemours3 = kept.findIndex((r) => r.event === "chemours" && r.arm === "graph" && r.run === 3);
  const c3 = gradeOpenRow(kept[chemours3], truths.chemours, eventOf("chemours"), data.raleigh_pwsid);
  assert.equal(c3.words.hit, 13);
  assert.equal(c3.rows.hit, 14);
  assert.equal(c3.rows.truth, 14);
  assert.ok(!extractAnswer(answerText(kept[chemours3].words)).pwsids.includes("NC7065007"));
  assert.ok(files.every((g) => g.words.first_ok === false), "first_system wrong in all 9 files runs");
  assert.ok(graph.every((g) => g.words.first_ok === true), "first_system right in all 9 graph runs");
  assert.ok(files.every((g) => g.words.answered === 0), "files runs give an empty list");
  assert.ok(kept.filter((r) => r.arm === "flat").every((r) => r.status === "budget" && r.reason === "wall_time"), "files runs hit the cap");
  assert.ok(graph.every((g) => g.words.raleigh_ok === true), "graph runs say raleigh_reached correctly");
  assert.ok(files.every((g) => g.words.raleigh_ok === true), "files runs say it too, on an empty list");
  assert.ok(graph.every((g) => g.right_call === true));
});

test("the median run is the middle one by recall, ties to the lower run, errored runs out", () => {
  const cell = [{ run: 1, recall: 0.9 }, { run: 2, recall: 0.1 }, { run: 3, recall: 0.5 }];
  assert.equal(medianRun(cell).run, 3);
  assert.equal(medianRun([{ run: 1, recall: 1 }, { run: 2, recall: 1 }]).run, 1);
  assert.equal(medianRun([]), null);
});

test("the section names its own model and pre-registration, and the link is the pushed commit", () => {
  const html = renderOpen(data);
  assert.ok(html.includes("Qwen3.5-4B, 2.4 GB, run in a browser tab, recorded"));
  assert.ok(html.includes("A different model, runner and set of limits"));
  assert.doesNotMatch(html, /—|\b(delve|leverage|unlock|empower|harness|elevate|robust|seamless|streamline|landscape|comprehensive|actionable|missed)\b/i);
  const link = openPreregLink(data.prereg.at(-1));
  assert.ok(link.includes(`/blob/${data.prereg[0].public}/eval/open/PREREGISTRATION.md`));
  assert.match(link, /at 8d40893<\/a>, pushed to GitHub before the first live row\. Its tree is identical to 1ebf3a3, the commit every row records/);
});
