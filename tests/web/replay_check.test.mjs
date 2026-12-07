// Wave 6 A, judge.md J6 (F5): the recorded Ask replay's check panel lists systems only. Stop words and river
// words make no chip; one word several systems share is checked as the one of them on the call list, if
// exactly one is ("Broadway"), else as the one there named by that word alone ("Clayton": CLAYTON, TOWN OF,
// not TOWN OF CLAYTON - NORTH), else it makes no chip.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { checkClaims, claimStart, chipText } from "../../web/agent/tools.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));

test("the Asheboro replay's panel: 67 with a path, 2 with no path, 2 not checked, and no ordinary word", async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });
  const run = JSON.parse(read("web/data/runs/asheboro-raleigh.json"));
  const start = claimStart(run.steps.flatMap((s) => s.calls ?? s.tool_calls ?? (s.tool ? [s] : [])));
  const text = typeof run.answer === "string" ? run.answer : run.answer.text;
  const chips = await checkClaims(db, start.startId, text, { includeEmergency: start.includeEmergency });
  const count = (s) => chips.filter((c) => c.status === s).length;
  assert.deepEqual([count("path"), count("no path"), count("not checked")], [67, 2, 2]);
  const towns = Object.fromEntries(["Broadway", "Linden", "Lillington", "Smithfield", "Clayton"].map((w) => {
    const c = chips.find((x) => x.said === w);
    return [w, c && `${c.pwsid} ${c.status}`];
  }));
  assert.deepEqual(towns, { Broadway: "NC0353015 path", Linden: "NC0326045 path", Lillington: "NC0343025 path",
    Smithfield: "NC0351010 path", Clayton: "NC0351020 path" });
  const said = chips.filter((c) => c.status === "not checked").map((c) => c.said);
  for (const word of ["I", "Neuse", "Clayton"]) assert.ok(!said.includes(word), `"${word}" still makes a chip`);
  assert.deepEqual(chips.filter((c) => c.status === "not checked").map(chipText),
    ['"Overhills Water Co": not checked, no system by that name in this graph', '"Fayetteville PWC": not checked, more than one system matches']);
  assert.deepEqual(await checkClaims(db, start.startId, "I think So. Here the Neuse, the Haw, Cape Fear and Rocky are fine."), []);
  // Fayetteville: four of its systems are on the list and none is named "Fayetteville" alone, so no chip.
  assert.deepEqual(await checkClaims(db, start.startId, "Fayetteville is on it."), []);
});
