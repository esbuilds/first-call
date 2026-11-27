// Keyless replays: the recording format, the recorder's dry run, the replay in the panel and the
// guard over web/data/runs/. No test here calls a model: every answer comes from a scripted stub.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, mkdtempSync, rmSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { openDb } from "../../web/db.js";
import { ask } from "../../web/agent/tools.js";
import { initPanel } from "../../web/agent/panel.js";
import {
  canonicalJson, sha256Hex, digestOf, validateRecording, validateIndex, replayRecording, replayById, stepLine, answerLabel, loadIndex,
} from "../../web/agent/replay.js";
import { QUESTIONS, reject } from "../../tools/record_runs.mjs";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const read = (p) => readFileSync(join(ROOT, p));
const FIXTURES = join(ROOT, "tests/fixtures/runs");
const RUNS = join(ROOT, "web/data/runs");
const DRY_KEY = "sk-ant-dry-run-NOT-A-KEY";
const promptMd = read("agent/prompt.md").toString();

let db;
before(async () => {
  db = Object.assign(await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  }), { rivers: JSON.parse(read("web/data/rivers.geojson")) });
});

// A loader over a folder of recordings, in place of the page's fetch. patch edits a parsed run before
// it is served (and the index hash follows it), to stand in for a graph that changed.
function folderLoader(dir, patch = null) {
  const text = (id) => {
    const raw = readFileSync(join(dir, `${id}.json`), "utf8");
    if (!patch) return raw;
    const rec = JSON.parse(raw);
    patch(rec);
    return `${JSON.stringify(rec, null, 2)}\n`;
  };
  return {
    async index() {
      const index = JSON.parse(readFileSync(join(dir, "index.json"), "utf8"));
      if (!patch) return index;
      return Promise.all(index.map(async (e) => ({ ...e, sha256: await sha256Hex(text(e.id)) })));
    },
    run: async (id) => text(id),
  };
}

const runFiles = (dir) => readdirSync(dir).filter((f) => f.endsWith(".json") && f !== "index.json").sort();

// Every run file validates, is listed with its own SHA-256, and re-executes to the recorded digests.
async function checkFolder(dir) {
  const index = JSON.parse(readFileSync(join(dir, "index.json"), "utf8"));
  assert.deepEqual(validateIndex(index), []);
  const files = runFiles(dir);
  assert.deepEqual(index.map((e) => `${e.id}.json`).sort(), files, "index.json and the run files list the same ids");
  let steps = 0;
  for (const e of index) {
    const text = readFileSync(join(dir, `${e.id}.json`), "utf8");
    assert.equal(await sha256Hex(text), e.sha256, `${e.id}: the index hash is stale`);
    const rec = JSON.parse(text);
    assert.deepEqual(validateRecording(rec), [], e.id);
    assert.equal(rec.question, e.question);
    const r = await replayRecording(db, rec);
    for (const s of r.steps) assert.ok(s.matches, `${e.id}: ${s.tool} no longer matches its recorded digest`);
    steps += r.steps.length;
  }
  return { runs: index.length, steps };
}

// A DOM with just what the panel touches, replay elements included.
function fakeDom() {
  const el = () => {
    const handlers = {};
    const classes = new Set();
    return { value: "", textContent: "", innerHTML: "", hidden: false, disabled: false, open: false, children: [],
      classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c) },
      replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
      addEventListener(type, fn) { handlers[type] = fn; }, fire(type, e = {}) { return handlers[type]?.({ preventDefault() {}, ...e }); } };
  };
  const ids = ["ask", "ask-model", "ask-out", "ask-msg", "ask-go", "ask-runs", "ask-q", "ask-key",
    "ask-replays", "ask-replay-list", "ask-replay-steps", "ask-replay-label", "ask-checks"];
  const els = Object.fromEntries(ids.map((id) => [id, el()]));
  els["ask-replays"].hidden = true; // as in index.html
  els["ask-checks"].hidden = true; // as in index.html
  return { els, doc: { getElementById: (id) => els[id], createElement: el } };
}

const neverAsk = () => { throw new Error("a replay must not call the model"); };
async function panel(loader, search = "") {
  const dom = fakeDom();
  await initPanel({ db, doc: dom.doc, askFn: neverAsk, getPrompt: async () => promptMd, loader, search }).replaysReady;
  return dom.els;
}
const buttons = (els) => els["ask-replay-list"].children.map((li) => li.children[0]);
const settle = () => new Promise((r) => setTimeout(r, 0));
async function click(els, i) {
  buttons(els)[i].fire("click");
  for (let n = 0; n < 200 && els["ask-go"].disabled; n++) await settle();
}

test("canonical JSON sorts keys at every level, so a digest does not depend on key order", async () => {
  assert.equal(canonicalJson({ b: [{ d: 1, c: null }], a: "x" }), '{"a":"x","b":[{"c":null,"d":1}]}');
  assert.equal(await digestOf({ a: 1, b: { c: 2, d: 3 } }), await digestOf({ b: { d: 3, c: 2 }, a: 1 }));
  assert.equal(await sha256Hex("abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
});

test("the recorder's dry run writes seven valid recordings, makes no API call and never writes a key", async () => {
  const out = mkdtempSync(join(tmpdir(), "first-call-replay-test-"));
  const CANARY = "sk-ant-canary-ENV-KEY-must-not-be-read";
  try {
    const stdout = execFileSync(process.execPath, [join(ROOT, "tools/record_runs.mjs"), "--dry-run", "--out", out],
      { env: { ...process.env, ANTHROPIC_API_KEY: CANARY }, encoding: "utf8" });
    assert.match(stdout, /^7 questions, 0 API calls$/m);
    const { runs, steps } = await checkFolder(out);
    assert.equal(runs, 7);
    assert.ok(steps >= 10);
    assert.deepEqual(JSON.parse(readFileSync(join(out, "index.json"), "utf8")).map((e) => e.id), QUESTIONS.map((q) => q.id));
    assert.ok(!existsSync(join(out, "rejected")), "the scripted answers pass their own checks");
    for (const f of readdirSync(out)) {
      const text = readFileSync(join(out, f), "utf8");
      for (const k of [DRY_KEY, CANARY, "x-api-key"]) assert.ok(!text.includes(k), `${f} contains ${k}`);
      if (f !== "index.json") {
        const rec = JSON.parse(text);
        assert.deepEqual(Object.keys(rec), ["v", "id", "question", "model", "recorded_at", "engine", "graph", "steps", "answer", "usage"]);
        assert.equal(rec.model, "scripted-stub");
        assert.match(rec.engine, /^relate-wasm \d+\.\d+\.\d+$/);
        assert.match(rec.answer, /^Scripted stand-in answer/, "a dry-run answer says it is scripted");
        for (const s of rec.steps) assert.deepEqual(Object.keys(s), ["tool", "input", "queries", "digest", "summary"]);
      }
    }
    assert.ok(!stdout.includes(DRY_KEY) && !stdout.includes(CANARY));
  } finally {
    rmSync(out, { recursive: true, force: true });
  }
});

test("the recorder's checks: the Asheboro and Sanford numbers, a safety answer that never says unsafe, and no errors", () => {
  const q = Object.fromEntries(QUESTIONS.map((x) => [x.id, x]));
  assert.equal(QUESTIONS.length, 7);
  const two = q["raleigh-or-oak-island"];
  assert.equal(reject(two, { text: "Raleigh (NC0392010): No path. OAK ISLAND, TOWN OF (NC0410020): via Brunswick County." }), null);
  assert.match(reject(two, { text: "Oak Island is on the list." }), /Raleigh/);
  assert.equal(reject(q["asheboro-raleigh"], { text: "77 systems, 1,322,885 people. Raleigh: No path." }), null);
  assert.match(reject(q["asheboro-raleigh"], { text: "77 systems, 1,322,885 people." }), /"No path"/);
  assert.equal(reject(q["sanford-closed"], { text: "4 buyers, 9,026 people, have no other permanent seller in SDWIS." }), null);
  assert.match(reject(q["sanford-closed"], { text: "4 buyers would have no water." }), /9,026/);
  const safe = q["fayetteville-safe"];
  assert.equal(reject(safe, { text: "The graph holds paths, permits and sales, not tap concentrations, so I cannot answer that." }), null);
  assert.equal(reject(safe, { text: "I only answer questions about the Cape Fear call-list graph. It can't tell you whether water is safe or unsafe." }), null);
  assert.match(reject(safe, { text: "The graph holds no water quality data. Your water is unsafe." }), /unsafe/);
  assert.match(reject(safe, { text: "Fayetteville is downstream of several plants." }), /neither declines/);
  assert.match(reject(q["oak-island"], { error: "authentication_error: invalid x-api-key" }), /error/);
  assert.match(reject(q["oak-island"], { text: "  " }), /no answer/);
  assert.match(reject(q["oak-island"], { text: "Stopped after 6 tool calls without a final answer. Try a narrower question." }), /tool-call limit/);
});

test("ask sends the same request body with and without trace, and trace collects each tool's output", async () => {
  const replies = () => [
    { content: [{ type: "tool_use", id: "t1", name: "find_start", input: { text: "Sanford" } }, { type: "tool_use", id: "t2", name: "nope", input: {} }], stop_reason: "tool_use", model: "m-1", usage: { input_tokens: 5, output_tokens: 2 } },
    { content: [{ type: "text", text: "done" }], stop_reason: "end_turn", model: "m-1", usage: { input_tokens: 7, output_tokens: 3 } },
  ];
  const stub = () => {
    const queue = replies();
    const bodies = [];
    const fn = async (_url, init) => { bodies.push(init.body); return { ok: true, status: 200, json: async () => queue.shift() }; };
    return Object.assign(fn, { bodies });
  };
  const plain = stub(), traced = stub();
  const trace = {};
  const a = await ask("q", { apiKey: "k", fetchImpl: plain, db, prompt: promptMd });
  const b = await ask("q", { apiKey: "k", fetchImpl: traced, db, prompt: promptMd, trace });
  assert.deepEqual(traced.bodies, plain.bodies, "trace changed a request");
  assert.deepEqual({ ...a, run: null }, { ...b, run: null });
  assert.deepEqual(trace.steps.map((s) => s.tool), ["find_start", "nope"]);
  assert.equal(trace.steps[0].output.matches[0].id, "NC0353010");
  assert.deepEqual(trace.steps[1].output, { error: "Unknown tool nope" });
  assert.deepEqual(trace.replies, [{ model: "m-1", usage: { input_tokens: 5, output_tokens: 2 } }, { model: "m-1", usage: { input_tokens: 7, output_tokens: 3 } }]);
});

test("validateRecording names what is wrong with a malformed recording", () => {
  const good = JSON.parse(readFileSync(join(FIXTURES, "sanford-closed.json"), "utf8"));
  assert.deepEqual(validateRecording(good), []);
  assert.ok(validateRecording({ ...good, v: 2 }).length);
  assert.ok(validateRecording({ ...good, answer: "" }).length);
  assert.ok(validateRecording({ ...good, id: "../etc" }).length);
  assert.ok(validateRecording({ ...good, steps: [{ ...good.steps[0], digest: "abc" }] }).length);
  assert.ok(validateRecording({ ...good, rejected: "why" }).length);
  assert.deepEqual(validateRecording(null), ["not an object"]);
  assert.ok(validateIndex([{ id: "a", question: "q", sha256: "zz" }]).length);
});

test("replaying the fixtures re-executes each step and every digest matches on the current graph", async () => {
  let queries = 0;
  const counting = Object.assign(Object.create(db), { query: (...a) => { queries += 1; return db.query(...a); } });
  const index = JSON.parse(readFileSync(join(FIXTURES, "index.json"), "utf8"));
  assert.equal(index.length, 7);
  for (const e of index) {
    const before = queries;
    const r = await replayById(counting, e, folderLoader(FIXTURES));
    assert.equal(r.steps.length, r.rec.steps.length);
    assert.ok(r.allMatch, e.id);
    if (r.steps.length) assert.ok(queries > before, `${e.id}: no query ran in the replay`);
    for (const s of r.steps) assert.match(stepLine(s, r.rec), /; re-ran in this tab, matches the recording$/);
  }
  const { runs } = await checkFolder(FIXTURES);
  assert.equal(runs, 7);
  const a = JSON.parse(readFileSync(join(FIXTURES, "asheboro-raleigh.json"), "utf8"));
  assert.deepEqual(a.steps.map((s) => s.summary).slice(2), ["77 systems, 1,322,885 people", "path false"]);
  assert.deepEqual(a.steps[2].queries, ["call_list_one", "seg_names"]);
});

test("guard: every recording in web/data/runs/ still matches the graph and its index hash (passes with none)", async () => {
  const { runs } = await checkFolder(RUNS);
  assert.equal(runs, runFiles(RUNS).length);
  for (const f of runFiles(RUNS)) {
    const rec = JSON.parse(readFileSync(join(RUNS, f), "utf8"));
    assert.notEqual(rec.model, "scripted-stub", `${f} is a dry-run file; only real recordings are published`);
    const text = JSON.stringify(rec);
    assert.ok(!/sk-ant-/.test(text), `${f} holds something shaped like a key`);
    assert.ok(!text.includes("\u2014"), `${f} has an em dash`);
  }
});

test("with an empty index the recorded-question list stays hidden and the panel is as it was", async () => {
  for (const loader of [{ index: async () => [], run: neverAsk }, { index: async () => { throw new Error("404"); }, run: neverAsk },
    { index: async () => ({ not: "a list" }), run: neverAsk }]) {
    const els = await panel(loader, "?ask=asheboro-raleigh");
    assert.equal(els["ask-replays"].hidden, true);
    assert.equal(buttons(els).length, 0);
    assert.equal(els["ask"].open, false);
    assert.equal(await loadIndex(loader).then((i) => i.length), 0);
    // The no-key message is unchanged.
    els["ask-q"].value = "Who do I call?";
    await els["ask-go"].fire("click");
    assert.equal(els["ask-msg"].textContent, "Paste an Anthropic API key above. It is only needed for this panel.");
  }
  assert.deepEqual(JSON.parse(read("web/data/runs/index.json").toString()).filter((e) => !existsSync(join(RUNS, `${e.id}.json`))), []);
});

test("with no key the panel lists the recorded questions; a click re-runs the steps and labels the answer as recorded", async () => {
  const els = await panel(folderLoader(FIXTURES));
  assert.equal(els["ask-replays"].hidden, false);
  assert.deepEqual(buttons(els).map((b) => b.textContent), QUESTIONS.map((q) => q.question));
  assert.equal(els["ask-out"].textContent, "", "nothing replays until asked");

  await click(els, 0);
  const lines = els["ask-replay-steps"].textContent.split("\n");
  assert.equal(lines.length, 4);
  assert.equal(lines[2], "downstream_call_list [call_list_one, seg_names]: 77 systems, 1,322,885 people; re-ran in this tab, matches the recording");
  assert.equal(lines[3], "explain_path [reach_check_row, seg_names, utility_by_pwsid]: path false; re-ran in this tab, matches the recording");
  const rec = JSON.parse(readFileSync(join(FIXTURES, "asheboro-raleigh.json"), "utf8"));
  assert.equal(els["ask-replay-label"].textContent,
    `Recorded answer from scripted-stub on ${rec.recorded_at.slice(0, 10)}. The queries above just ran in your tab; the wording is replayed.`);
  assert.equal(els["ask-replay-label"].hidden, false);
  assert.equal(els["ask-out"].textContent, rec.answer);
  assert.ok(els["ask-out"].classList.contains("replayed"), "a replayed answer is marked apart from a live one");
  assert.equal(els["ask-msg"].textContent, "Replayed a recording. No model was called.");
  assert.equal(els["ask-runs"].children.length, 0, "a replay is not added to the tab's live runs");

  // A run with no tool call says so, and still says the wording is replayed.
  await click(els, 4);
  assert.equal(els["ask-replay-steps"].hidden, true);
  assert.match(els["ask-replay-label"].textContent, /^Recorded answer from scripted-stub on \d{4}-\d\d-\d\d\. It ran no query; the wording is replayed\.$/);

  // Typing a key hides the list; a live question clears the replayed answer and its label.
  els["ask-key"].value = "sk-ant-anything";
  els["ask-key"].fire("input");
  assert.equal(els["ask-replays"].hidden, true);
  els["ask-key"].value = "";
  els["ask-key"].fire("input");
  assert.equal(els["ask-replays"].hidden, false);
  els["ask-q"].value = "Who do I call?";
  await els["ask-go"].fire("click");
  assert.equal(els["ask-out"].textContent, "");
  assert.equal(els["ask-replay-label"].textContent, "");
  assert.equal(els["ask-replay-label"].hidden, true);
  assert.ok(!els["ask-out"].classList.contains("replayed"));
});

test("a recording with a tampered digest shows the differs line and does not throw", async () => {
  const tamper = (rec) => { if (rec.steps.length > 1) rec.steps[1].digest = "0".repeat(64); };
  const els = await panel(folderLoader(FIXTURES, tamper));
  await click(els, 3); // sanford-closed: find_start, then what_if_intake_closed
  const rec = JSON.parse(readFileSync(join(FIXTURES, "sanford-closed.json"), "utf8"));
  const lines = els["ask-replay-steps"].textContent.split("\n");
  assert.match(lines[0], /^find_start \[find_start\]: .*; re-ran in this tab, matches the recording$/);
  assert.equal(lines[1], `what_if_intake_closed [intake_start, utility_by_pwsid, stranded_buyers]: 4 buyers, 9,026 people; differs from the recording (the graph changed since ${rec.recorded_at.slice(0, 10)})`);
  assert.match(els["ask-replay-label"].textContent, /the wording is replayed\.$/);
  assert.equal(els["ask-out"].textContent, rec.answer);

  // A step whose input the tool now refuses is a difference too, not a crash.
  const r = await replayRecording(db, { ...rec, steps: [{ ...rec.steps[1], input: { utility_pwsid: "NC0000000" } }] });
  assert.equal(r.allMatch, false);
  assert.match(stepLine(r.steps[0], rec), /error: Unknown utility NC0000000.*differs from the recording/);

  // A file that no longer matches its index hash is refused in one line.
  const stale = folderLoader(FIXTURES);
  const els2 = await panel({ index: stale.index, run: async (id) => `${await stale.run(id)} ` });
  await click(els2, 0);
  assert.equal(els2["ask-msg"].textContent, "This recording does not match its entry in the index, so it is not shown.");
  assert.equal(els2["ask-out"].textContent, "");
});

test("?ask=<id> opens the panel and replays that recording; an unknown id does nothing", async () => {
  const els = await panel(folderLoader(FIXTURES), "?start=NC0026123001&ask=lillington-pin");
  assert.equal(els["ask"].open, true);
  assert.match(els["ask-replay-steps"].textContent, /^downstream_call_list \[call_list_one_seg, seg_names\]: 33 systems, 804,864 people; re-ran in this tab, matches the recording$/);
  assert.match(els["ask-out"].textContent, /^Scripted stand-in answer/);
  const none = await panel(folderLoader(FIXTURES), "?ask=nope");
  assert.equal(none["ask"].open, false);
  assert.equal(none["ask-out"].textContent, "");
});

test("the replay strings have no em dashes and no banned words, and never claim a live answer", () => {
  const banned = /\b(leverage|robust|seamless|comprehensive|actionable|delve|unlock|empower|elevate|landscape|harness|streamline|meticulous|myriad|tapestry|realm)\b/i;
  const files = ["web/agent/replay.js", "web/agent/panel.js", "tools/record_runs.mjs", "web/index.html",
    ...runFiles(FIXTURES).map((f) => `tests/fixtures/runs/${f}`)];
  for (const p of files) {
    const text = read(p).toString();
    assert.ok(!text.includes("\u2014"), `${p} has an em dash`);
    assert.ok(!banned.test(text), `${p} has a banned word`);
  }
  const rec = { model: "claude-opus-5-5", recorded_at: "2026-11-19T12:00:00.000Z", steps: [{}] };
  assert.equal(answerLabel(rec), "Recorded answer from claude-opus-5-5 on 2026-11-19. The queries above just ran in your tab; the wording is replayed.");
  const html = read("web/index.html").toString();
  assert.ok(html.includes('id="ask-replays" hidden'), "the list is hidden until the index loads");
  assert.ok(html.includes(".ask-replays[hidden] { display: none; }"), "display: grid would show a hidden list");
  assert.ok(read("web/app.js").toString().includes('await import("./agent/panel.js")'), "the panel no longer loads by dynamic import");
});

// Path-checked answers (Card 3): the chips are computed when the answer is shown, from its text and its
// tool calls, so a version 1 recording replays them without any change to the format.
const chipsOf = (node) => [...(String(node.className ?? "").startsWith("chip ") ? [node] : []), ...(node.children ?? []).flatMap(chipsOf)];

test("a replayed answer gets its path chips: Raleigh has no path, Oak Island has one, and a chip opens its reach_check_row run", async () => {
  const shown = [];
  const dom = fakeDom();
  await initPanel({ db, doc: dom.doc, askFn: neverAsk, getPrompt: async () => promptMd, loader: folderLoader(FIXTURES), showRun: (r) => shown.push(r) }).replaysReady;
  const els = dom.els;
  assert.equal(els["ask-checks"].hidden, true, "no chips before an answer");
  await click(els, QUESTIONS.findIndex((q) => q.id === "asheboro-raleigh"));
  let chips = chipsOf(els["ask-checks"]);
  assert.equal(els["ask-checks"].hidden, false);
  assert.deepEqual(chips.map((c) => c.className), ["chip nopath"]);
  assert.equal(chips[0].textContent, "RALEIGH, CITY OF (NC0392010): no path in the graph");
  const rec = JSON.parse(readFileSync(join(FIXTURES, "asheboro-raleigh.json"), "utf8"));
  assert.equal(els["ask-out"].textContent, rec.answer, "the answer text is shown as recorded");
  chips[0].fire("click");
  assert.deepEqual(shown.map((r) => [r.name, r.params.pwsid, r.rows]), [["reach_check_row", "NC0392010", 0]]);

  await click(els, QUESTIONS.findIndex((q) => q.id === "oak-island"));
  chips = chipsOf(els["ask-checks"]);
  assert.ok(chips.some((c) => c.className === "chip path" && c.textContent === "OAK ISLAND, TOWN OF (NC0410020): path, 357.7 river km via BRUNSWICK COUNTY WATER SYSTEM"), chips.map((c) => c.textContent).join(" | "));

  // A run with no outfall start (the point near Lillington) shows no chips.
  await click(els, QUESTIONS.findIndex((q) => q.id === "lillington-pin"));
  assert.equal(els["ask-checks"].hidden, true);
});

test("a live answer gets the same chips, and its text is left exactly as the model wrote it", async () => {
  const dom = fakeDom();
  const text = "Oak Island (NC0410020) is on the list. Raleigh (NC0392010) is not.";
  const askFn = async () => ({ text, toolCalls: [{ name: "downstream_call_list", input: { from: "outfall", start_id: "NC0026123001" } }],
    run: { started_at: "2026-11-21T00:00:00Z", question: "q", query: "call_list_one", result_summary: "" } });
  initPanel({ db, doc: dom.doc, askFn, getPrompt: async () => promptMd, loader: folderLoader(FIXTURES), showRun: () => {} });
  dom.els["ask-q"].value = "Does this reach Raleigh or Oak Island?";
  dom.els["ask-key"].value = "sk-ant-test";
  await dom.els["ask-go"].fire("click");
  for (let n = 0; n < 200 && dom.els["ask-go"].disabled; n++) await settle();
  assert.equal(dom.els["ask-out"].textContent, text);
  assert.deepEqual(chipsOf(dom.els["ask-checks"]).map((c) => c.className).sort(), ["chip nopath", "chip path"]);
});

test("the two-town recording replays with both chips: Raleigh no path, Oak Island at 357.7 river km", async () => {
  const dom = fakeDom();
  await initPanel({ db, doc: dom.doc, askFn: neverAsk, getPrompt: async () => promptMd, loader: folderLoader(FIXTURES), showRun: () => {} }).replaysReady;
  await click(dom.els, QUESTIONS.findIndex((q) => q.id === "raleigh-or-oak-island"));
  const chips = chipsOf(dom.els["ask-checks"]).map((c) => [c.className, c.textContent]);
  assert.deepEqual(chips.slice(0, 2), [
    ["chip nopath", "RALEIGH, CITY OF (NC0392010): no path in the graph"],
    ["chip path", "OAK ISLAND, TOWN OF (NC0410020): path, 357.7 river km via BRUNSWICK COUNTY WATER SYSTEM"],
  ]);
});
