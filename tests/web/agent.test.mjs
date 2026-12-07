import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callList, callListOne, toFixedEven } from "../../web/calllist.js";
import { ask, runTool, buildSystem, checkClaims, claimStart, MODELS } from "../../web/agent/tools.js";

const ASHEBORO = "NC0026123001";
const KEY = "sk-ant-test-0123456789-SECRET";
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const promptMd = read("agent/prompt.md").toString();

let db;
before(async () => {
  db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
});

// A fetch stub that replays canned responses and records every request.
function mockFetch(...replies) {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init, body: JSON.parse(init.body) });
    const r = replies.shift();
    return { ok: r.status === undefined || r.status < 400, status: r.status ?? 200, json: async () => r.body };
  };
  fn.calls = calls;
  return fn;
}
const msg = (content, stop_reason = "end_turn", extra = {}) => ({ body: { type: "message", role: "assistant", content, stop_reason, ...extra } });
const toolUse = (id, name, input) => ({ type: "tool_use", id, name, input });
const text = (t) => ({ type: "text", text: t });
// Recording fakes for every place a page could persist a key.
function recordStorage() {
  const writes = [];
  const fake = { setItem: (k, v) => writes.push(`${k}=${v}`), getItem: () => null, removeItem() {}, clear() {} };
  const saved = {};
  for (const n of ["localStorage", "sessionStorage", "document"]) saved[n] = Object.getOwnPropertyDescriptor(globalThis, n);
  Object.defineProperty(globalThis, "localStorage", { value: fake, configurable: true, writable: true });
  Object.defineProperty(globalThis, "sessionStorage", { value: { ...fake }, configurable: true, writable: true });
  Object.defineProperty(globalThis, "document", { value: { set cookie(v) { writes.push(`cookie=${v}`); } }, configurable: true, writable: true });
  globalThis.sessionStorage.setItem = (k, v) => writes.push(`${k}=${v}`);
  const restore = () => { for (const [n, d] of Object.entries(saved)) d ? Object.defineProperty(globalThis, n, d) : delete globalThis[n]; };
  return { writes, restore, fake };
}

test("system prompt keeps prompt.md's rules and drops the raw-Cypher parts", () => {
  const s = buildSystem(promptMd);
  for (const keep of ["## The call sheet", "## When the graph says no", "## When asked about safety"]) {
    assert.ok(s.includes(keep), keep);
  }
  assert.ok(s.includes("the notice names ten"));
  assert.ok(s.includes("The human sends every notice"));
  assert.ok(!s.includes("CALL db.index"), "no raw Cypher");
  assert.ok(!s.includes("read_cypher`, passing"), "no MCP tool instructions");
  assert.ok(!s.includes("write_cypher"), "this surface writes no Run nodes");
  assert.ok(!s.includes("—"));
  // The headline numbers are computed from query results, never recited in the prompt.
  for (const n of ["1,322,885", "1,069,372", "2,319,049", "47 systems", "114 systems"]) {
    assert.ok(!s.includes(n), `the prompt must not recite ${n}`);
  }
});

test("test_tool_dispatch: tool_use runs runTool, 77 systems go back, second request carries the assistant content", async () => {
  const assistant = [
    { type: "thinking", thinking: "plan", signature: "sig-abc" },
    text("Looking that up."),
    toolUse("toolu_1", "downstream_call_list", { start_id: ASHEBORO }),
  ];
  const f = mockFetch(msg(assistant, "tool_use"), msg([text("Call sheet: 77 systems.")]));
  const out = await ask("Who do I call for Asheboro?", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  assert.equal(out.error, undefined);
  assert.equal(out.text, "Call sheet: 77 systems.");
  assert.equal(f.calls.length, 2);
  assert.equal(out.toolCalls.length, 1);
  assert.equal(out.toolCalls[0].name, "downstream_call_list");

  const second = f.calls[1].body.messages;
  assert.equal(second.length, 3);
  assert.deepEqual(second[1], { role: "assistant", content: assistant }, "full assistant content, thinking block included");
  assert.equal(second[2].role, "user");
  assert.equal(second[2].content.length, 1);
  const [tr] = second[2].content;
  assert.equal(tr.type, "tool_result");
  assert.equal(tr.tool_use_id, "toolu_1");
  assert.notEqual(tr.is_error, true);
  const result = JSON.parse(tr.content);
  assert.equal(result.systems, 77);
  assert.equal(result.people, 1_322_885);
  assert.equal(result.systems_conservative, 47);
  assert.equal(result.rows.length, 77);
  assert.equal(result.rows[0].breadcrumb.length > 0, true);

  assert.equal(out.run.source, "page");
  assert.equal(out.run.query, "call_list_one, seg_names");
});

test("request shape: headers, model settings, tools", async () => {
  const f = mockFetch(msg([text("ok")]));
  await ask("hi", { apiKey: KEY, model: "claude-haiku-5-5", fetchImpl: f, db, prompt: promptMd });
  const [{ url, init, body }] = f.calls;
  assert.equal(url, "https://api.anthropic.com/v1/messages");
  assert.equal(init.method, "POST");
  assert.deepEqual(Object.keys(init.headers).sort(), ["anthropic-beta", "anthropic-dangerous-direct-browser-access", "anthropic-version", "content-type", "x-api-key"]);
  assert.equal(init.headers["anthropic-version"], "2023-06-01");
  assert.equal(init.headers["anthropic-dangerous-direct-browser-access"], "true");
  assert.equal(init.headers["anthropic-beta"], "server-side-fallback-2026-07-01");
  assert.equal(body.model, "claude-haiku-5-5");
  assert.equal(body.max_tokens, 16000);
  assert.equal(body.fallbacks, "default");
  assert.deepEqual(body.output_config, { effort: "low" });
  assert.equal("thinking" in body, false);
  assert.equal("stream" in body, false);
  assert.deepEqual(body.tool_choice, { type: "auto" });
  assert.deepEqual(body.tools.map((t) => t.name), ["find_start", "downstream_call_list", "explain_path", "upstream_outfalls", "what_if_intake_closed"]);
  for (const t of body.tools) {
    assert.equal(t.strict, true);
    assert.equal(t.input_schema.additionalProperties, false);
    assert.ok(t.input_schema.required.length > 0);
  }
  assert.ok(init.signal, "AbortController signal");
  assert.ok(!url.includes(KEY));
  // With no model given, ask uses the first of MODELS, which is also the panel's first option.
  const d = mockFetch(msg([text("ok")]));
  await ask("hi", { apiKey: KEY, fetchImpl: d, db, prompt: promptMd });
  assert.equal(d.calls[0].body.model, "claude-sonnet-5-5");
  assert.equal(MODELS[0], "claude-sonnet-5-5");
});

test("tool errors come back as is_error results, and unknown tools too", async () => {
  const f = mockFetch(
    msg([toolUse("a", "explain_path", { utility_pwsid: "NC0000000", start_id: ASHEBORO }), toolUse("b", "nope", {})], "tool_use"),
    msg([text("done")]),
  );
  const out = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  const results = f.calls[1].body.messages[2].content;
  assert.deepEqual(results.map((r) => r.tool_use_id), ["a", "b"]);
  assert.equal(results[1].is_error, true);
  assert.equal(out.text, "done");
});

test("explain_path: Raleigh is no path, an Asheboro buyer has a path", async () => {
  const none = await runTool(db, "explain_path", { utility_pwsid: "NC0392010", start_id: ASHEBORO });
  assert.equal(none.path, false);
  assert.match(none.message, /^No path/);
  const al = await callList(db, ASHEBORO);
  const buyer = al.rows.find((r) => r.kind === "buyer");
  const yes = await runTool(db, "explain_path", { utility_pwsid: buyer.pwsid, start_id: ASHEBORO });
  assert.equal(yes.path, true);
  assert.equal(yes.row.pwsid, buyer.pwsid);
  assert.ok(yes.row.breadcrumb.length > 0);
});

test("find_start resolves Asheboro to an outfall", async () => {
  const r = await runTool(db, "find_start", { text: ASHEBORO });
  assert.equal(r.matches[0].id, ASHEBORO);
  assert.equal(r.matches[0].kind, "outfall");
});

test("test_bad_key: a 401 returns one line, and the call list still works", async () => {
  const f = mockFetch({ status: 401, body: { type: "error", error: { type: "authentication_error", message: "invalid x-api-key" } } });
  const out = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  assert.deepEqual(Object.keys(out), ["error"]);
  assert.equal(out.error, "authentication_error: invalid x-api-key");
  assert.ok(!out.error.includes("\n"));
  const cl = await callList(db, ASHEBORO);
  assert.equal(cl.systems, 77);
});

test("no network: a rejected fetch is one line and never carries the key", async () => {
  const f = async () => { throw new TypeError(`Failed to fetch ${KEY}`); };
  const out = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  assert.match(out.error, /^Could not reach api\.anthropic\.com/);
  assert.ok(!out.error.includes(KEY));
  assert.ok(!out.error.includes("\n"));
});

test("test_key_not_persisted: no storage write, no console output, and the key only goes in x-api-key (storage, cookies and console recorded)", async () => {
  const rec = recordStorage();
  const logged = [];
  const orig = {};
  for (const m of ["log", "info", "warn", "error", "debug"]) {
    orig[m] = console[m];
    console[m] = (...a) => logged.push(a.map(String).join(" "));
  }
  let f;
  try {
    f = mockFetch(msg([toolUse("t", "find_start", { text: "asheboro" })], "tool_use"), msg([text("done")]));
    await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
    await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: mockFetch({ status: 401, body: { error: { type: "authentication_error", message: "invalid x-api-key" } } }), db, prompt: promptMd });
    // a tool failure and a refusal too
    await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: mockFetch(msg([toolUse("x", "find_start", {})], "tool_use"), msg([], "refusal")), db, prompt: promptMd });
    // prove the fakes record: a write through them is seen
    globalThis.localStorage.setItem("probe", "1");
  } finally {
    Object.assign(console, orig);
    rec.restore();
  }
  assert.deepEqual(rec.writes, ["probe=1"], "ask wrote nothing to localStorage, sessionStorage or cookies");
  assert.equal(rec.writes.filter((w) => w.includes(KEY)).length, 0);
  assert.equal(logged.filter((l) => l.includes(KEY)).length, 0);
  for (const c of f.calls) {
    const { "x-api-key": k, ...rest } = c.init.headers;
    assert.equal(k, KEY);
    assert.ok(!JSON.stringify(rest).includes(KEY) && !c.init.body.includes(KEY) && !c.url.includes(KEY));
  }
});

test("refusal: one line, category when present", async () => {
  const f = mockFetch(msg([], "refusal", { stop_details: { category: "cyber" } }));
  const out = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  assert.equal(out.error, "The model declined to answer (cyber).");
  const f2 = mockFetch(msg([], "refusal"));
  assert.equal((await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f2, db, prompt: promptMd })).error, "The model declined to answer.");
});

test("max_tokens: one line", async () => {
  const f = mockFetch(msg([text("partial")], "max_tokens"));
  const out = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  assert.match(out.error, /^The answer ran past the length limit/);
});

test("the loop stops at 6 tool calls with a one-line note", async () => {
  const again = (i) => msg([toolUse(`t${i}`, "find_start", { text: "asheboro" })], "tool_use");
  const f = mockFetch(again(1), again(2), again(3), again(4), again(5), again(6), again(7));
  const out = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  assert.equal(out.toolCalls.length, 6);
  assert.equal(f.calls.length, 7);
  assert.match(out.text, /Stopped after 6 tool calls/);
  assert.ok(!out.text.includes("\n"));
});

test("web/data/prompt.md is byte-identical to agent/prompt.md", () => {
  assert.ok(read("web/data/prompt.md").equals(read("agent/prompt.md")));
});

test("the page preamble defines the conservative figure, the lake warning and the off-topic decline", () => {
  const s = buildSystem(promptMd);
  assert.ok(s.includes("the river systems plus the direct buyers whose every permanent seller is one of the river systems"));
  assert.ok(s.includes("km of lake or reservoir have no NHDPlus velocity"));
  assert.ok(s.includes("more than 5 km"));
  assert.match(s, /Decline anything else in one line/);
  assert.ok(s.includes("## Questions outside the graph"), "prompt.md's own rule reaches the page too");
});

test("an answer with no text (thinking only) is a one-line fallback, not a silent success", async () => {
  const f = mockFetch(msg([{ type: "thinking", thinking: "hmm", signature: "s" }]));
  const out = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: f, db, prompt: promptMd });
  assert.deepEqual(out, { error: "No answer text came back; try asking again." });
  const blank = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: mockFetch(msg([text("  \n")])), db, prompt: promptMd });
  assert.equal(blank.error, "No answer text came back; try asking again.");
});

// A minimal DOM for the Ask panel: just the elements and events initPanel touches.
function fakePanelDom() {
  const el = (extra = {}) => {
    const handlers = {};
    return { value: "", textContent: "", innerHTML: "", hidden: false, disabled: false,
      classList: { add() {}, remove() {} }, replaceChildren() {},
      addEventListener(type, fn) { handlers[type] = fn; }, fire(type, e = {}) { return handlers[type]?.({ preventDefault() {}, ...e }); },
      ...extra };
  };
  const els = Object.fromEntries(["ask-model", "ask-out", "ask-msg", "ask-go", "ask-runs", "ask-q", "ask-key"].map((id) => [id, el()]));
  return { els, doc: { getElementById: (id) => els[id], createElement: () => ({}) } };
}

test("Enter while a question is pending does not send a second request", async () => {
  const { initPanel } = await import("../../web/agent/panel.js");
  const { els, doc } = fakePanelDom();
  let calls = 0, release;
  const askFn = () => { calls += 1; return new Promise((r) => { release = r; }); };
  initPanel({ db, doc, askFn, getPrompt: async () => promptMd });
  els["ask-q"].value = "Who do I call?";
  els["ask-key"].value = KEY;
  const tick = () => new Promise((r) => setTimeout(r, 0));
  els["ask-q"].fire("keydown", { key: "Enter" });
  await tick();
  els["ask-q"].fire("keydown", { key: "Enter" });
  els["ask-go"].fire("click");
  await tick();
  assert.equal(calls, 1);
  release({ text: "done", toolCalls: [], run: { started_at: "2026-11-13T00:00:00Z", question: "q", query: "none", result_summary: "" } });
  await tick();
  assert.equal(els["ask-out"].textContent, "done");
  els["ask-q"].fire("keydown", { key: "Enter" });
  await tick();
  assert.equal(calls, 2, "a new question goes through once the first has finished");
  release({ error: "stopped" }); // let the second request finish so its elapsed-time timer stops
  await tick();
  assert.equal(els["ask-msg"].textContent, "stopped");
});

test("ask decodes HTML entities the model adds to plain text", async () => {
  const r = await ask("q", { apiKey: KEY, model: "claude-opus-5-5", fetchImpl: mockFetch(msg([text("Woodlake W&amp;S &gt; 1 &#39;x&#39; &amp;amp;")])), db, prompt: promptMd });
  assert.equal(r.text, "Woodlake W&S > 1 'x' &");
});

const HARNETT = "NC0343045";
test("downstream from a utility's intake: everyone below the withdrawal, not the utility or its sole buyers", async () => {
  const r = await runTool(db, "downstream_call_list", { from: "utility", utility_pwsid: HARNETT });
  assert.equal(r.start.kind, "intake");
  assert.deepEqual(r.queries.slice(0, 2), ["intake_start", "call_list_river_seg"]);
  const river = r.rows.filter((x) => x.kind === "intake").map((x) => x.pwsid);
  // Dunn, Fayetteville PWC, Bladen Bluffs, then the three Kings Bluff systems, then Riegelwood.
  assert.deepEqual(river, ["NC0343010", "NC0326010", "NC5009012", "NC0410045", "NC0465010", "NC7071011", "NC0424820"]);
  const all = new Set(r.rows.map((x) => x.pwsid));
  assert.ok(!all.has(HARNETT));
  assert.ok(!all.has("NC0392055"), "Fuquay-Varina buys only from Harnett and Raleigh");
  assert.ok(all.has("NC5082022"), "Sampson Co Water District II buys from Dunn");
  // The intake offset in the store matches a pin dropped on the intake's reach (rivers.geojson).
  const rivers = (await import("../../web/calllist.js")).riverSegments(JSON.parse(read("web/data/rivers.geojson")));
  const pin = await callList(db, { seg: "s8846871", comid: 8846889 }, { rivers, exclude: HARNETT });
  assert.deepEqual(r.rows.map((x) => [x.pwsid, x.river_km]), pin.rows.map((x) => [x.pwsid, Number(toFixedEven(x.riverKm, 1))]));
});

test("downstream from a point snaps to the nearest stream; bad or mixed starts are refused", async () => {
  const withRivers = Object.assign(Object.create(db), { rivers: JSON.parse(read("web/data/rivers.geojson")) });
  const r = await runTool(withRivers, "downstream_call_list", { from: "point", lat: 35.4091610379223, lon: -78.8189346163579 });
  assert.equal(r.start.kind, "point");
  assert.ok(r.rows.some((x) => x.pwsid === "NC0343010"), "Dunn is below a point at Harnett's intake");
  await assert.rejects(runTool(db, "downstream_call_list", { from: "point", lat: 35.4, lon: -78.8 }), /river map/);
  await assert.rejects(runTool(db, "downstream_call_list", { from: "utility", start_id: ASHEBORO }), /exactly one start/);
  await assert.rejects(runTool(db, "downstream_call_list", { from: "outfall", start_id: ASHEBORO, lat: 1, lon: 2 }), /exactly one start/);
  await assert.rejects(runTool(db, "downstream_call_list", { from: "utility", utility_pwsid: "NC0392010" }), /no intake on the Cape Fear/);
});

test("downstream_call_list for an outfall runs call_list_one and matches the stitched walk row for row", async () => {
  for (const [include_emergency, systems, people] of [[false, 77, 1_322_885], [true, 114, 2_319_049]]) {
    const r = await runTool(db, "downstream_call_list", { from: "outfall", start_id: ASHEBORO, include_emergency });
    assert.deepEqual(r.queries, ["call_list_one", "seg_names"]);
    const cl = await callList(db, ASHEBORO, { includeEmergency: include_emergency });
    assert.deepEqual([r.systems, r.people], [systems, people]);
    assert.deepEqual([r.systems, r.people, r.systems_conservative, r.people_conservative],
      [cl.systems, cl.people, cl.systemsConservative, cl.peopleConservative]);
    const nameOf = new Map(cl.rows.map((x) => [x.pwsid, x.name]));
    assert.deepEqual(
      r.rows.map((x) => [x.pwsid, x.name, x.kind, x.via_name, x.sales_deep, x.river_km, x.people]),
      cl.rows.map((x) => [x.pwsid, x.name, x.kind, x.via ? nameOf.get(x.via) : null, x.salesDeep, Number(toFixedEven(x.riverKm, 1)), x.people]),
    );
    assert.deepEqual(Object.keys(r.rows[0]), ["pwsid", "name", "kind", "via_name", "sales_deep", "river_km", "clock_text", "people", "breadcrumb"]);
    for (const x of r.rows) {
      assert.ok(x.clock_text.length > 0, x.pwsid);
      assert.ok(x.breadcrumb.endsWith(x.kind === "intake" ? `${x.name} intake` : `sold to ${x.name}`), x.breadcrumb);
    }
  }
});

test("downstream_call_list for a point runs call_list_one_seg and matches the stitched pin walk", async () => {
  const rivers = JSON.parse(read("web/data/rivers.geojson"));
  const withRivers = Object.assign(Object.create(db), { rivers });
  const r = await runTool(withRivers, "downstream_call_list", { from: "point", lat: 35.4091610379223, lon: -78.8189346163579 });
  assert.deepEqual(r.queries, ["call_list_one_seg", "seg_names"]);
  const { riverSegments } = await import("../../web/calllist.js");
  const { buildSegIndex, snapPin } = await import("../../web/snap.js");
  const hit = snapPin(35.4091610379223, -78.8189346163579, buildSegIndex(rivers));
  const cl = await callList(db, { seg: hit.segId, comid: hit.comid }, { rivers: riverSegments(rivers) });
  assert.deepEqual([r.systems, r.people, r.systems_conservative, r.people_conservative],
    [cl.systems, cl.people, cl.systemsConservative, cl.peopleConservative]);
  assert.deepEqual(r.rows.map((x) => [x.pwsid, x.river_km, x.people]), cl.rows.map((x) => [x.pwsid, Number(toFixedEven(x.riverKm, 1)), x.people]));
});

const SANFORD = "NC0353010";
const SANFORD_STRANDED = ["NC0319025", "NC0353015", "NC0353101", "NC4019010"]; // K9 and the raw-CSV hand check
const closedFlags = async () => (await db.query("MATCH (i:Intake) WHERE i.closed = true RETURN count(i) AS n")).rows[0].n;

test("explain_path runs reach_check_row, the statement the call list's rows prove", async () => {
  const r = await runTool(db, "explain_path", { utility_pwsid: SANFORD, start_id: ASHEBORO });
  assert.deepEqual(r.queries, ["reach_check_row", "seg_names", "utility_by_pwsid"]);
});

test("what_if_intake_closed: the four direct buyers, read-only, and no closed flag reaches the tab", async () => {
  const r = await runTool(db, "what_if_intake_closed", { utility_pwsid: SANFORD });
  assert.ok(r.queries.includes("stranded_buyers"));
  assert.equal(r.systems, 4);
  assert.deepEqual(r.buyers.map((b) => b.pwsid).sort(), [...SANFORD_STRANDED].sort());
  assert.ok(r.buyers.every((b) => b.depth === 1 && b.sellers.includes(SANFORD)));
  assert.equal(r.people, 1187 + 1783 + 4516 + 1540);
  assert.equal(await closedFlags(), 0, "the agent's what-if wrote a flag");
  await assert.rejects(runTool(db, "what_if_intake_closed", { utility_pwsid: "NC0392010" }), /no intake/);
  await assert.rejects(runTool(db, "what_if_intake_closed", { utility_pwsid: "NC0353015" }), /no intake/, "a buyer with no intake of its own closes nothing");
});

test("the page's close and undo: the SET and the read run in the tab, and undo puts the flag back", async () => {
  try {
    await db.query(db.queries.set_intake_closed, { pwsid: SANFORD, closed: true });
    assert.equal((await db.query(db.queries.stranded_buyers, { closed: [], use_flags: true })).rows.length, 4);
  } finally {
    await db.query(db.queries.set_intake_closed, { pwsid: SANFORD, closed: false });
  }
  assert.equal((await db.query(db.queries.stranded_buyers, { closed: [], use_flags: true })).rows.length, 0);
  assert.equal(await closedFlags(), 0);
});

test("the page's agent prompt carries the what-if section and no write template", () => {
  const sys = buildSystem(promptMd);
  assert.ok(sys.includes("## What if an intake closed"), "the what-if section is missing from the page prompt");
  assert.ok(sys.includes("no other permanent seller in SDWIS"), "the what-if wording rule is missing");
  assert.ok(!/\bSET i\.closed/.test(sys) && !sys.includes(db.queries.set_intake_closed), "the page prompt carries the write");
  assert.ok(!/no water\b/i.test(promptMd.slice(promptMd.indexOf("## What if an intake closed"))), "the what-if section says no water");
});

test("upstream_outfalls: Oak Island's permitted outfalls upstream, and Raleigh's source outside this graph", async () => {
  const r = await runTool(db, "upstream_outfalls", { utility_pwsid: "NC0410020" });
  assert.deepEqual(r.queries, ["utility_by_pwsid", "upstream_of"]);
  assert.equal(r.outfalls, 609);
  assert.equal(r.major, 46);
  assert.equal(r.nearest[0].id, "NC0032913001");
  assert.equal(r.nearest[0].river_km, 7.8);
  assert.deepEqual(r.sources.map((s) => s.river_pwsid), ["NC0410045"]);
  assert.equal(r.major_outfalls.length, 46);
  const none = await runTool(db, "upstream_outfalls", { utility_pwsid: "NC0392010" });
  assert.equal(none.outfalls, 0);
  assert.match(none.message, /outside this basin's graph/);
  await assert.rejects(runTool(db, "upstream_outfalls", { utility_pwsid: "NC9999999" }), /Unknown utility/);
});

test("the page's agent prompt carries the upstream section and its wording rule", () => {
  const sys = buildSystem(promptMd);
  assert.ok(sys.includes("## Upstream from a tap"));
  assert.ok(sys.includes("permitted outfalls upstream"));
  assert.ok(sys.includes("upstream_outfalls"));
});

// Path-checked answers (Card 3): every system an answer names is run through reach_check_row from the
// answer's start. No model call; the text is never changed.
const byPw = (chips) => Object.fromEntries(chips.map((c) => [c.pwsid ?? c.said, c]));

test("checkClaims: Oak Island has a path at river km 357.7 via Brunswick County, Raleigh has none", async () => {
  const chips = await checkClaims(db, ASHEBORO, "Oak Island (NC0410020) is on the list. Raleigh (NC0392010) is not.");
  assert.equal(chips.length, 2);
  const c = byPw(chips);
  assert.equal(c.NC0410020.status, "path");
  assert.equal(toFixedEven(c.NC0410020.riverKm, 1), "357.7");
  assert.equal(c.NC0410020.riverPwsid, "NC0410045");
  assert.equal(c.NC0410020.riverName, "BRUNSWICK COUNTY WATER SYSTEM");
  assert.deepEqual(c.NC0410020.run.params, { start_id: ASHEBORO, pwsid: "NC0410020", include_emergency: false });
  assert.equal(c.NC0410020.run.name, "reach_check_row");
  assert.equal(c.NC0392010.status, "no path");
  assert.equal(c.NC0392010.run.rows, 0);
});

test("checkClaims: names without a PWSID resolve when exactly one system matches, and repeats of one system make one chip", async () => {
  const raleigh = await checkClaims(db, ASHEBORO, "Raleigh: No path. The walk never reaches RALEIGH, CITY OF.");
  assert.deepEqual(raleigh.map((c) => [c.pwsid, c.status]), [["NC0392010", "no path"]]);
  const oak = await checkClaims(db, ASHEBORO, "OAK ISLAND, TOWN OF: Hasketts Creek, Deep River, Cape Fear River, BRUNSWICK COUNTY WATER SYSTEM intake, sold to OAK ISLAND, TOWN OF");
  assert.deepEqual(oak.map((c) => [c.pwsid, c.status]).sort(), [["NC0410020", "path"], ["NC0410045", "path"]], "streams are not systems");
});

test("checkClaims: an unknown name and a name several systems share are 'not checked'; the start's own name is no claim", async () => {
  const unknown = await checkClaims(db, ASHEBORO, "Call the Springfield Water Department first.");
  assert.deepEqual(unknown.map((c) => [c.said, c.status, c.why]), [["Springfield Water Department", "not checked", "no system by that name in this graph"]]);
  // Wave 6 A, J6: one word several systems share is the one of them on this call list, if exactly one is
  // (Broadway); with several there (four Fayetteville systems) it makes no chip. A longer shared name says so.
  assert.deepEqual(await checkClaims(db, ASHEBORO, "Fayetteville is on it."), []);
  assert.deepEqual((await checkClaims(db, ASHEBORO, "Broadway is on it.")).map((c) => [c.pwsid, c.status]), [["NC0353015", "path"]]);
  const several = await checkClaims(db, ASHEBORO, "Fayetteville PWC is on it.");
  assert.deepEqual(several.map((c) => [c.said, c.status, c.why]), [["Fayetteville PWC", "not checked", "more than one system matches"]]);
  const own = await checkClaims(db, ASHEBORO, "The City of Asheboro's plant at the Asheboro WWTP discharges; Sanford is first.");
  assert.deepEqual(own.map((c) => [c.pwsid, c.status]), [["NC0353010", "path"]]);
  assert.deepEqual(await checkClaims(db, ASHEBORO, "No system is named here."), []);
  const notHere = await checkClaims(db, ASHEBORO, "NC9999999 is not in the store.");
  assert.deepEqual(notHere.map((c) => [c.said, c.status, c.why]), [["NC9999999", "not checked", "not in this graph"]]);
});

test("checkClaims uses the question's include_emergency, and claimStart reads the start from the tool calls", async () => {
  const plain = new Set((await callListOne(db, ASHEBORO)).rows.map((r) => r.pwsid));
  const only = (await callListOne(db, ASHEBORO, { includeEmergency: true })).rows.find((r) => !plain.has(r.pwsid)).pwsid;
  assert.equal((await checkClaims(db, ASHEBORO, `${only} is on it.`))[0].status, "no path");
  assert.equal((await checkClaims(db, ASHEBORO, `${only} is on it.`, { includeEmergency: true }))[0].status, "path");
  assert.deepEqual(claimStart([
    { tool: "find_start", input: { text: "Asheboro" } },
    { tool: "downstream_call_list", input: { from: "outfall", start_id: ASHEBORO, include_emergency: true } },
    { tool: "explain_path", input: { utility_pwsid: "NC0392010", start_id: ASHEBORO } },
  ]), { startId: ASHEBORO, includeEmergency: true });
  assert.deepEqual(claimStart([{ tool: "explain_path", input: { utility_pwsid: "NC0392010", start_id: ASHEBORO } }]), { startId: ASHEBORO, includeEmergency: false });
  assert.equal(claimStart([{ tool: "downstream_call_list", input: { from: "point", lat: 35.4, lon: -78.8 } }]), null, "reach_check_row needs an outfall");
});

test("checkClaims makes no model call and leaves the text alone", async () => {
  const text = "Oak Island (NC0410020) is on the list.";
  const saved = globalThis.fetch;
  globalThis.fetch = () => { throw new Error("no network"); };
  try {
    await checkClaims(db, ASHEBORO, text);
  } finally {
    globalThis.fetch = saved;
  }
  assert.equal(text, "Oak Island (NC0410020) is on the list.");
});
