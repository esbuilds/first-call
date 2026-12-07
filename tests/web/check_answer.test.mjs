// Any answer, checked against the graph (eval.html #check, A1): the 18 recorded spill-eval answers get the harness's
// own grade back, every one-system common name in the alias table resolves to its system, and one call_list_one run
// gives the same chips as one reach_check_row per name.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { checkClaims } from "../../web/agent/tools.js";
import { checkAnswer, checkLines, SEEDS, seedId } from "../../web/eval.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const data = JSON.parse(read("web/data/eval.json"));
const aliases = JSON.parse(read("web/data/aliases.json")).aliases;
const outfall = Object.fromEntries(data.events.map((e) => [e.id, e.outfall]));
const ASHEBORO = "NC0026123001";
let db;
before(async () => {
  db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
});

test("web/data/aliases.json is eval/web/aliases.json, byte for byte (pipeline/build_store.py copies it)", () => {
  assert.ok(read("web/data/aliases.json").equals(read("eval/web/aliases.json")));
});

test("the 18 recorded spill-eval answers: systems with a path equal the harness's hit, the list's others its missed", async () => {
  assert.equal(data.rows.length, 18);
  for (const r of data.rows) {
    const c = await checkAnswer(db, outfall[r.event], r.words, aliases);
    assert.equal(c.path, r.harness.hit, `${seedId(r)}: path chips`);
    assert.equal(c.absent.length, r.harness.missed, `${seedId(r)}: on the list, not in the text`);
  }
});

test("the three seeds' summaries, as a judge reads them", async () => {
  const lines = {};
  for (const [event, arm, run] of SEEDS) {
    const r = data.rows.find((x) => x.event === event && x.arm === arm && x.run === run);
    lines[seedId(r)] = checkLines(await checkAnswer(db, outfall[event], r.words, aliases)).join(" ");
  }
  assert.deepEqual(lines, {
    "osborne-flat-3": "15 systems named. 10 have a path from the outfall, 5 have none. 68 systems on the graph's list aren't in this text.",
    "asheboro-flat-2": "78 systems named. 75 have a path from the outfall, 3 have none. 29 PWSIDs aren't in this graph. 1 name wasn't checked. Up to 2 systems on the graph's list aren't in this text.",
    "asheboro-relate-1": "79 systems named. 77 have a path from the outfall, 2 have none. 0 systems on the graph's list aren't in this text.",
  });
});

test("one call_list_one run gives the same chips as one reach_check_row per name", async () => {
  for (const [event, arm, run] of SEEDS) {
    const r = data.rows.find((x) => x.event === event && x.arm === arm && x.run === run);
    const slow = await checkClaims(db, outfall[event], r.words, { aliases });
    const fast = (await checkAnswer(db, outfall[event], r.words, aliases)).chips;
    const pick = (cs) => cs.map((c) => [c.said, c.pwsid, c.status, c.riverPwsid, c.salesDeep]);
    assert.deepEqual(pick(fast), pick(slow), seedId(r));
  }
});

test("every common name that fits one system resolves to it, and none to another", async () => {
  const single = Object.entries(aliases).filter(([, ids]) => ids.length === 1);
  assert.equal(single.length, 112);
  for (const [name, [pwsid]] of single) {
    const { chips } = await checkAnswer(db, ASHEBORO, `The list includes ${name}.`, aliases);
    assert.deepEqual(chips.filter((c) => c.pwsid).map((c) => c.pwsid), [pwsid], name);
  }
});

test("a made-up PWSID is not in this graph; a lake named for a town is not the town", async () => {
  const fake = await checkAnswer(db, ASHEBORO, "NC9999999 is on the list.", aliases);
  assert.deepEqual(fake.chips.map((c) => [c.said, c.why]), [["NC9999999", "not in this graph"]]);
  assert.equal(checkLines(fake).join(" "), "0 systems named. 0 have a path from the outfall. 1 PWSID isn't in this graph. 77 systems on the graph's list aren't in this text.");
  const lake = await checkAnswer(db, ASHEBORO, "Raleigh's only intake is Lake Benson.", aliases);
  assert.deepEqual(lake.chips.map((c) => [c.pwsid, c.status]), [["NC0392010", "no path"]]);
  const town = await checkAnswer(db, ASHEBORO, "Benson buys its water from Dunn.", aliases);
  assert.deepEqual(town.chips.map((c) => [c.said, c.pwsid, c.status]), [["Benson", "NC0351025", "path"], ["Dunn", "NC0343010", "path"]]);
});
