// Wave 6 A: the Edit view's stop. Wording, the trap test, the parse-error text, and the worker's place in
// the offline cache. tools/check_edit.py runs the real stop in Chrome.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EDIT_STOP, EDIT_STOP_MS, EDIT_TRAP, isTrap, openDb, parseError } from "../../web/db.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));

test("the stop message names 5 s and the two fixes", () => {
  assert.equal(EDIT_STOP_MS, 5000);
  assert.equal(EDIT_STOP, "Stopped after 5 s. If it's a path pattern, add ALL SHORTEST or anchor both ends.");
  assert.equal(EDIT_TRAP, "Relate gave up on that query (the engine trapped). The next run gets a fresh engine.");
  for (const s of [EDIT_STOP, EDIT_TRAP]) assert.ok(!/[—–]/.test(s), s);
});

test("a trap is told apart from an ordinary engine error, on 1.1.0's words and 1.5.0's", () => {
  assert.equal(isTrap(new WebAssembly.RuntimeError("unreachable")), true);
  assert.equal(isTrap(new Error("unreachable")), true); // a RuntimeError re-made after crossing from a worker
  assert.equal(isTrap(new Error("recursive use of an object detected which would lead to unsafe aliasing in rust")), true);
  assert.equal(isTrap(new RangeError("Maximum call stack size exceeded")), true);
  assert.equal(isTrap(new Error("relate: syntax error: UnknownFunction: unknown function foo()")), false);
  assert.equal(isTrap("unreachable"), false);
});

test("a syntax error reads \"Relate couldn't parse that:\" and its caret lines up with the user's text", () => {
  const engine = 'relate: syntax error: parse error: expected RightParen, got "RETURN" (RETURN)\n  EXPLAIN MATCH (n RETURN n\n                   ^';
  assert.equal(parseError(engine), 'Relate couldn\'t parse that: parse error: expected RightParen, got "RETURN" (RETURN)\n  MATCH (n RETURN n\n           ^');
  assert.equal(parseError("relate: some other failure"), null);
});

test("through the guard: a syntax error and an unknown function both read as a parse error", async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")), queries: {} });
  for (const q of ["MATCH (n RETURN n", "RETURN foo(1)"]) {
    const r = await db.editRun(q, null);
    assert.equal(r.ok, false, q);
    assert.match(r.error, /^Relate couldn't parse that: /, q);
    assert.ok(!r.error.includes("EXPLAIN"), "the guard's EXPLAIN prefix leaks into the message");
  }
  assert.equal((await db.editRun("RETURN 1 AS one", null)).ok, true);
});

test("the Edit worker is in the offline cache and is built only when Edit opens", () => {
  assert.match(read("web/sw.js").toString(), /"edit-worker\.js"/);
  const app = read("web/app.js").toString();
  assert.equal(app.match(/new Worker\(/g).length, 1);
  assert.ok(app.slice(app.indexOf("function editEngine()")).startsWith("function editEngine() {\n  if (editReady) return editReady;"), "the worker is not built lazily");
});

// Last in this file: the trap leaves this process's relate-wasm instance dead.
test("a query that traps the engine comes back as trap: true with the trap message, never thrown", async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: { load: { indexes: [], nodes: {}, rels: {} }, nodes: {}, rels: {} }, queries: {} });
  const r = await db.editRun(`RETURN 1${" + 1".repeat(20000)} AS x`, null);
  assert.deepEqual(r, { ok: false, refused: false, trap: true, error: EDIT_TRAP });
});
