// The race page's cases (tools/race/cases.js) on the vendored relate-wasm: the left lane's four results, which also
// says the day a bump changes them. With RACE_ENGINE=<package dir> set, the right lane's answers on that build too.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { CASES, refusal } from "../../tools/race/cases.js";
import { runCase } from "../../tools/race/bench.mjs";

const VENDOR = fileURLToPath(new URL("../../web/vendor/relate-wasm", import.meta.url));
const run = (dir) => Promise.all(CASES.map((c) => runCase(dir, c.id))).then((r) => Object.fromEntries(CASES.map((c, i) => [c.id, r[i]])));

test("on the vendored 1.5.0: no begin(), two cases still running at 5 s, the 501-hop walk refused", async () => {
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
    "#1102, fixed in #1308", "#1156, option added in #1107, before our report"]);
  const page = readFileSync(fileURLToPath(new URL("../../tools/race/index.html", import.meta.url)), "utf8");
  assert.doesNotMatch(page, /4 of 4|four of four|—/i);
});

test("on RACE_ENGINE, every case answers with its want, the same twice", { skip: !process.env.RACE_ENGINE && "RACE_ENGINE not set" }, async () => {
  const r = await run(process.env.RACE_ENGINE);
  for (const c of CASES) {
    assert.equal(r[c.id].text, c.want, c.id);
    assert.ok(r[c.id].same, c.id);
  }
});
