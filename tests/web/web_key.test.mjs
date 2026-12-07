// Answer key for the two-agent board (eval/web/KEY.md): every question rerun in relate-wasm against the page's
// graph.json must give the answer tools/web_key.py read from the store.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { openDb } from "../../web/db.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const spec = JSON.parse(read("eval/web/questions.json"));
const key = JSON.parse(read("eval/web/key.json"));

// key.json is stamped and never rewritten. After a store rebuild, eval/web/RECHECK-*.md records the key's graph,
// the rebuilt graph and how many answers held; a record counts only with all three lines, in this order.
const RECORD = /^- Key graph sha256: `([0-9a-f]{64})`\n- Rechecked graph sha256: `([0-9a-f]{64})`\n- Answers unchanged: (\d+) of (\d+)$/gm;
const records = (text) => [...text.matchAll(RECORD)].map(([, from, to, held, of]) => ({ from, to, held: +held, of: +of }));
const recheckedTo = (text, from, n) => records(text).filter((r) => r.from === from && r.held === n && r.of === n).map((r) => r.to);

test("key.json is current: written from this graph.json, or a RECHECK record shows all its answers on this graph", () => {
  const graph = createHash("sha256").update(read("web/data/graph.json")).digest("hex");
  const n = spec.questions.length;
  const rechecked = readdirSync(new URL("../../eval/web/", import.meta.url))
    .filter((f) => /^RECHECK-.*\.md$/.test(f))
    .flatMap((f) => recheckedTo(read(`eval/web/${f}`).toString(), key.graph_sha256, n));
  assert.ok(key.graph_sha256 === graph || rechecked.includes(graph),
    `key.json is from graph ${key.graph_sha256}; no RECHECK record carries it to ${graph} with ${n} of ${n} unchanged`);
  assert.deepEqual(Object.keys(key.answers), spec.questions.map((q) => String(q.n)));
  // a record with an answer that moved, or a line missing, carries nothing
  const k = "a".repeat(64), g = "b".repeat(64);
  assert.deepEqual(recheckedTo(`- Key graph sha256: \`${k}\`\n- Rechecked graph sha256: \`${g}\`\n- Answers unchanged: 24 of 25\n`, k, 25), []);
  assert.deepEqual(recheckedTo(`- Key graph sha256: \`${k}\`\n- Answers unchanged: 25 of 25\n`, k, 25), []);
  assert.deepEqual(recheckedTo(`- Key graph sha256: \`${k}\`\n- Rechecked graph sha256: \`${g}\`\n- Answers unchanged: 25 of 25\n`, k, 25), [g]);
});

test("all 25 questions give the committed answer in relate-wasm", async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("web/data/queries.json")) });
  assert.equal(spec.questions.length, 25);
  for (const q of spec.questions) {
    const { rows } = await db.query(q.cypher, spec.ids);
    const got = q.type === "list" ? rows.map((r) => r.pwsid) : rows[0].answer;
    assert.deepEqual(got, key.answers[q.n], `question ${q.n}`);
  }
});
