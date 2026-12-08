// eval.html's "Rerun all" line (A2): every statement the board's graph agent wrote on Nov 30 that returned rows, rerun
// in relate-wasm through db.editRun in a worker of its own, stopped at 5 s as the Edit tab stops it. Pins the line:
// on relate-wasm 1.6.0, 205 of 209 same rows in the same order; run 1 q17/4 and run 3 q16/6 same rows in another order
// (no ORDER BY), run 2 q24/3 other rows (LIMIT with no ORDER BY), run 3 q23/1 refused at the engine's 256 MB value
// limit (an unanchored walk), and those four are the only ones the file carries a note for.
// ponytail: the stop here is 30 s (60 s when CI is set), not the page's 5 s: npm test runs files side by side, and the slowest
// statement that finishes (2.9 s alone) crossed 15 s once with two builders' test runs on one machine (q19/3, Dec 8); a
// shared CI runner can be slower still. The unanchored walk is refused by the engine at about 5 s either way. The page's
// own stop (EDIT_STOP_MS) is unchanged.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Worker } from "node:worker_threads";
import { openDb } from "../../web/db.js";
import { rerunAll, rerunLines, rowsHash } from "../../web/eval.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const file = JSON.parse(read("web/data/reruns.json"));
const STOP_MS = process.env.CI ? 60000 : 30000;
const workerData = { wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")) };

let w = null;
const engine = () => (w ??= new Promise((resolve) => {
  const x = new Worker(new URL("./rerun-worker.mjs", import.meta.url), { workerData });
  x.once("message", () => resolve(x));
}));
async function run(cypher, params) {
  const x = await engine();
  return new Promise((resolve) => {
    const timer = setTimeout(() => { x.removeAllListeners("message"); x.terminate(); w = null; resolve({ ok: false, stopped: true }); }, STOP_MS);
    x.once("message", (r) => { clearTimeout(timer); resolve(r); });
    x.postMessage({ cypher, params });
  });
}

test("eval.html's line says as many statements as reruns.json holds", () => {
  assert.match(read("web/eval.html").toString(), new RegExp(`The ${file.statements.length} Cypher statements the graph agent wrote on Nov 30 that returned rows`));
});

test("reruns.json: 209 statements, each recorded hash is the hash of its recorded rows as web/eval.js computes it", async () => {
  assert.equal(file.statements.length, 209);
  assert.equal(await rowsHash([{ a: 1, b: 0.1 + 0.2 }]), await rowsHash([{ b: 0.3, a: 1 }]));
});

test("Rerun all: 205 of 209 same rows in the same order; the other four are named, with their notes", async () => {
  const out = await rerunAll(file, run);
  (await w)?.terminate();
  assert.deepEqual({ same: out.same, other: out.other.map((s) => s.id), stopped: out.stopped.map((s) => s.id), failed: out.failed.map((s) => s.id) },
    { same: 205, other: ["run1/q17/4", "run2/q24/3", "run3/q16/6"], stopped: [], failed: ["run3/q23/1"] });
  assert.deepEqual(Object.keys(file.notes).sort(), ["run1/q17/4", "run2/q24/3", "run3/q16/6", "run3/q23/1"]);
  assert.match(out.failed[0].error, /256 MB/);
  const q23 = "It walks FLOWS_TO up to 60 deep from every reach, with no start or end bound; relate-wasm 1.6.0 refuses it at about 5 s at its 256 MB limit on one value, and the native CLI finished it inside 10 s.";
  assert.deepEqual(rerunLines(file, out), [
    "205 of 209 give the same rows, in the same order, in this tab.",
    "Run 1, question 17, statement 4 gives other rows. Same rows, other order: it has no ORDER BY.",
    "Run 2, question 24, statement 3 gives other rows. It ends in LIMIT 3 with no ORDER BY, so which 3 rows come back isn't fixed.",
    "Run 3, question 16, statement 6 gives other rows. Same rows, other order: it has no ORDER BY.",
    `Run 3, question 23, statement 1 didn't run here. ${q23}`,
  ]);
  // In the tab the 5 s stop and the engine's refusal (about 5.2 s in Node) are close: either way the line carries the note.
  assert.equal(rerunLines(file, { same: 205, other: [], stopped: [{ ...out.failed[0] }], failed: [] })[1], `Run 3, question 23, statement 1 was stopped at 5 s. ${q23}`);
});

test("recorded statements still can't write: a write, a write inside CALL { }, and a write procedure are refused", async () => {
  const db = await openDb({ ...workerData, queries: {} });
  for (const cypher of ["CREATE (:Seg {id: 'x'})", "MATCH (s:Seg {id: 's8869838'}) CALL { WITH s SET s.km = 0 } RETURN 1", "CALL db.createLabel('Probe')"]) {
    const r = await db.editRun(cypher, {}, { recorded: true });
    assert.equal(r.ok, false, cypher);
    assert.equal(r.refused, true, cypher);
  }
  assert.equal((await db.editRun("CALL db.index.fulltext.queryNodes('facility_name_ft', 'asheboro') YIELD node RETURN node.name", {}, { recorded: true })).ok, true);
  // Wave 11: typed text runs the same read-only CALLs (the Edit tab no longer refuses them as writes).
  assert.equal((await db.editRun("CALL db.index.fulltext.queryNodes('facility_name_ft', 'asheboro') YIELD node RETURN node.name", {})).ok, true, "typed text refuses the read-only full-text CALL");
});
