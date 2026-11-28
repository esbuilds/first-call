// The graph's list under an agent answer (web/agent/panel.js listLine and drawList): the count of
// row PWSIDs the answer names, and the full list beneath it. No model is called.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { runTool } from "../../web/agent/tools.js";
import { initPanel, listLine } from "../../web/agent/panel.js";

const CHEMOURS = "NC0003573002";
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
let db, rows;
before(async () => {
  db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")) });
  rows = (await runTool(db, "downstream_call_list", { from: "outfall", start_id: CHEMOURS })).rows;
});

// An answer in the shape the open model gave: every PWSID but one, plus one not on the list.
const answer = () => rows.slice(0, -1).map((r) => `- ${r.name} (${r.pwsid.toLowerCase()})`).join("\n") + "\n- NC9999999";

test("listLine counts the row PWSIDs the answer names: 13 of these 14", () => {
  assert.equal(rows.length, 14);
  const r = listLine(answer(), rows);
  assert.equal(r.line, "The model named 13 of these 14. The list is the graph's.");
  assert.equal(r.said.size, 13);
  assert.ok(!r.said.has(rows.at(-1).pwsid) && !r.said.has("NC9999999"));
  assert.equal(listLine("no ids at all", rows).named, 0);
});

// A small DOM: elements with children, enough for drawList.
function dom() {
  const make = (tag) => {
    const handlers = {};
    const n = { tag, id: "", value: "", textContent: "", innerHTML: "", className: "", hidden: false, disabled: false, open: false, children: [],
      classList: { add() {}, remove() {} },
      replaceChildren(...c) { n.children = c; }, append(...c) { n.children.push(...c); },
      after(x) { els[x.id] = x; n.next = x; },
      addEventListener(type, fn) { handlers[type] = fn; }, fire(type, e = {}) { return handlers[type]?.({ preventDefault() {}, ...e }); } };
    return n;
  };
  const els = Object.fromEntries(["ask-model", "ask-out", "ask-msg", "ask-go", "ask-runs", "ask-q", "ask-key"].map((id) => [id, make("div")]));
  return { els, doc: { getElementById: (id) => els[id], createElement: make } };
}

const tick = () => new Promise((r) => setTimeout(r, 20));

test("the panel shows the line and all 14 rows under an answer that ran the call list, and nothing without one", async () => {
  const { els, doc } = dom();
  const replies = [
    { text: answer(), toolCalls: [{ name: "downstream_call_list", input: { from: "outfall", start_id: CHEMOURS } }], run: { started_at: "2026-11-28T00:00:00Z", question: "q", query: "x", result_summary: "" } },
    { text: "Nothing to run.", toolCalls: [], run: { started_at: "2026-11-28T00:00:00Z", question: "q", query: "x", result_summary: "" } },
  ];
  initPanel({ db, doc, askFn: async () => replies.shift(), getPrompt: async () => "" });
  els["ask-q"].value = "Who do I call about Chemours?";
  els["ask-key"].value = "sk-test";
  els["ask-go"].fire("click");
  for (let i = 0; i < 50 && !els["ask-list"]; i++) await tick();
  const box = els["ask-list"];
  assert.ok(box && !box.hidden);
  const [head, details] = box.children;
  assert.equal(head.textContent, "The model named 13 of these 14. The list is the graph's.");
  const ol = details.children[1];
  assert.deepEqual(ol.children.map((li) => li.textContent), rows.map((r) => `${r.name} (${r.pwsid})`));
  assert.equal(ol.children.filter((li) => li.className === "named").length, 13);
  assert.ok(details.open, "14 rows show open");
  els["ask-go"].fire("click");
  for (let i = 0; i < 50 && !box.hidden; i++) await tick();
  assert.ok(box.hidden, "an answer with no call list clears it");
});
