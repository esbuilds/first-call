// C7's proof files: the first-paint copy of checked.json in index.html, and since the seal on the Nov 8
// provisional seal, from W7's committed copy of DEQ's feed (no request).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = new URL("../../", import.meta.url);
const read = (p) => readFileSync(new URL(p, ROOT), "utf8");

test("index.html's checked block holds web/data/checked.json, byte for byte", () => {
  const blocks = [...read("web/index.html").matchAll(/<script type="application\/json" id="checked">([\s\S]*?)<\/script>/g)];
  assert.equal(blocks.length, 1, "one checked block in web/index.html");
  assert.equal(blocks[0][1].replaceAll("<\\/", "</"), "\n" + read("web/data/checked.json"));
});

test("checked.json is a passing run: every hop matched, sale hops live", () => {
  const c = JSON.parse(read("web/data/checked.json"));
  assert.match(c.date, /^\d{4}-\d{2}-\d{2}$/);
  assert.equal(c.matched, c.total);
  assert.equal(c.sale.matched + c.river.matched, c.total);
  assert.equal(c.sale.epa, "live");
});

test("since the seal, on the Nov 8 provisional seal: the routed reports after it, each with its list", () => {
  const out = JSON.parse(execFileSync("node", ["tools/since_seal.mjs", "--copy", "--provisional=2026-11-08"],
    { cwd: ROOT, encoding: "utf8", maxBuffer: 1 << 26 }));
  assert.ok(out.inputs.every((i) => i.match));
  assert.ok(out.reports.length > 0);
  // Once web/data/seal.json is committed, every report's reach list must equal the sealed one.
  const sealed = existsSync(new URL("web/data/seal.json", ROOT));
  for (const r of out.reports) {
    assert.ok(r.started > "2026-11-09", r.record);
    assert.equal(r.intake_systems + r.buyers, r.systems, r.record);
    assert.match(r.reach_sha256, /^[0-9a-f]{64}$/);
    if (sealed) assert.equal(r.match, true, r.record);
  }
  // The Coats sewer overflow of Nov 22, as the README's link lists it: 33 systems.
  assert.equal(out.reports.find((r) => r.record === "202601886")?.systems, 33);
});

test("README's Rechecked date is checked.json's date", () => {
  const { date } = JSON.parse(read("web/data/checked.json"));
  const day = new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
  const m = /Rechecked (.+?), then daily/.exec(read("README.md"));
  assert.ok(m, "README.md has a Rechecked line");
  assert.equal(m[1], day);
});

test("the sealed inputs are still the inputs: store, graph.json, call_list_one(_seg) and relate-wasm match seal.json", () => {
  const seal = JSON.parse(read("web/data/seal.json"));
  const values = JSON.parse(execFileSync("node", ["--input-type=module", "-e",
    "import { sealValues } from './tools/seal.mjs'; console.log(JSON.stringify(sealValues()))"], { cwd: ROOT, encoding: "utf8" }));
  for (const [k, v] of Object.entries(values)) assert.equal(seal[k], v, `${k} changed since the seal (${seal.date}): re-seal and re-stamp, or revert`);
});
