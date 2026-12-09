// The race page's cases (tools/race/cases.js) in Node, on both lanes of web/upstream.html (tools/race/to_web.py): the
// left lane's four results on npm 1.5.0 (web/vendor/relate-wasm-1.5.0), and every want on the page's own engine
// (web/vendor/relate-wasm, npm 1.6.0), or on RACE_ENGINE=<package dir> when that is set.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { CASES, refusal } from "../../tools/race/cases.js";
import { runCase } from "../../tools/race/bench.mjs";

const VENDOR = fileURLToPath(new URL("../../web/vendor/relate-wasm-1.5.0", import.meta.url));
const MINE = process.env.RACE_ENGINE ?? fileURLToPath(new URL("../../web/vendor/relate-wasm", import.meta.url));
const run = (dir) => Promise.all(CASES.map((c) => runCase(dir, c.id))).then((r) => Object.fromEntries(CASES.map((c, i) => [c.id, r[i]])));

test("on npm 1.5.0, the left lane: no begin(), two cases still running at 5 s, the 501-hop walk refused", async () => {
  assert.equal(JSON.parse(readFileSync(`${VENDOR}/package.json`, "utf8")).version, "1.5.0");
  const r = await run(VENDOR);
  assert.equal(r.tx.no, "no begin");
  assert.deepEqual(r.pred, { stopped: true });
  assert.deepEqual(r.exists, { stopped: true });
  assert.match(r.depth.no, /TraversalDepthExceeded/);
  assert.deepEqual(refusal(r.depth.no), ["Refused", "Limit of 500 hops, with no way to raise it in the browser"]);
  assert.deepEqual(CASES.map((c) => c.before), ["no begin", "stopped", "stopped", "refused"]);
});

test("the rows' wording: issue and PR numbers only, #1156 never credited", () => {
  assert.deepEqual(CASES.map((c) => `${c.issue}, ${c.fix}`), ["#1246, fixed in #1251", "#1253, fixed in #1270",
    "#1102, fixed in #1308", "#1156, option added in #1107, merged about ten hours before our report"]);
  const page = readFileSync(fileURLToPath(new URL("../../tools/race/index.html", import.meta.url)), "utf8");
  assert.doesNotMatch(page, /4 of 4|four of four|—/i);
});

test("on the page's engine (npm 1.6.0) or RACE_ENGINE, every case answers with its want, the same twice", async () => {
  if (!process.env.RACE_ENGINE) assert.equal(JSON.parse(readFileSync(`${MINE}/package.json`, "utf8")).version, "1.6.0");
  const r = await run(MINE);
  for (const c of CASES) {
    assert.equal(r[c.id].text, c.want, c.id);
    assert.ok(r[c.id].same, c.id);
  }
});
