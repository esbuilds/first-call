// Source check on every example bundle, with the network off: each hop behind the default start's list matches its
// authority's recorded answer, and a hop made up from two real ones does not. Plus the two record rules the npm and
// FDA bundles need: a JSON object at a rows path is a table of {key, value}, and a list field matches on any item.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { loadProfile } from "../../web/profile.js";
import { reach, sourceCheck } from "../../web/engine.js";

const ROOT = new URL("../../", import.meta.url);
const read = (p) => readFileSync(new URL(p, ROOT));
const json = (p) => JSON.parse(read(p));
const wasm = read("web/vendor/relate-wasm/relate_bg.wasm");
const off = async () => {
  throw new Error("network off in this test");
};

test("a JSON object at a rows path is read as {key, value} rows; a list field matches when one item does", async () => {
  const p = loadProfile({
    profile: 1, nodes: { P: { key: "id" } }, start: { label: "P", default: "x" }, target: "P",
    carries: [{ type: "DEP", from: "P", to: "P", along: "in" }, { type: "IN", from: "P", to: "P", along: "out" }],
    sourceCheck: [
      { carry: "DEP", authority: "registry", url: "https://r.test/{b}", rows: ["dependencies", "optionalDependencies"], match: { key: "{a}" } },
      { carry: "IN", authority: "recalls", url: "https://f.test/{a}", rows: "results", match: { id: "{a}", ks: "{b}" } },
    ],
  });
  const recorded = { recorded: "2026-12-03", responses: {
    "https://r.test/app": { dependencies: { lib: "^1.0.0" }, optionalDependencies: { opt: "*" } },
    "https://f.test/Z-1": { meta: {}, results: [{ id: "Z-1", ks: ["K1", "K2"] }] },
  } };
  // DEP is walked against the arrow: stored app -> lib, so a (nearer the start) is lib and b is app.
  const hop = (type, a, b) => ({ relKey: `${type}:${a}>${b}`, type, a, b });
  const s = await sourceCheck(p, [hop("DEP", "app", "lib"), hop("DEP", "app", "opt"), hop("DEP", "app", "nope"),
    hop("IN", "Z-1", "K2"), hop("IN", "Z-1", "K9")], { recorded, fetchJson: off });
  assert.equal(s.hops, 5);
  assert.equal(s.matched, 3);
  assert.deepEqual(s.differs.map((d) => d.relKey).sort(), ["DEP:app>nope", "IN:Z-1>K9"]);
  assert.equal(s.usedRecorded, true);
  assert.equal(s.recordedOn, "2026-12-03");
});

const BUNDLES = readdirSync(new URL("web/data/examples/", ROOT)).filter((k) => existsSync(new URL(`web/data/examples/${k}/recorded.json`, ROOT)));

for (const key of BUNDLES) {
  test(`${key}: every hop behind the default list matches its recorded answer, and a made-up hop differs`, async () => {
    const dir = `web/data/examples/${key}/`;
    const p = loadProfile(json(`${dir}profile.json`));
    const graph = key === "nc-water" ? json("web/data/graph.json") : json(`${dir}graph.json`);
    const recorded = json(`${dir}recorded.json`);
    const db = await openDb({ wasm, graph, queries: {} });
    const rows = (await reach(db, p, p.start.default)).rows;
    const hops = rows.flatMap((r) => r.via);
    const s = await sourceCheck(p, hops, { recorded, db, fetchJson: off, fetchText: off });
    assert.ok(s.hops > 0, `${key} has hops to check`);
    assert.equal(s.unanswered, 0, `${key}: every hop has a recorded answer`);
    assert.equal(s.matched, s.hops, `${key}: ${JSON.stringify(s.differs.slice(0, 2))}`);
    assert.equal(s.usedRecorded, true);
    assert.equal(s.recordedOn, recorded.recorded);

    // Two real hops of one checked type, ends crossed: a pair no record holds. The first pair whose URL has a
    // recorded answer must differ (a check that cannot tell a real link from a made-up one would match it).
    const real = new Set(hops.map((h) => h.relKey));
    const checked = new Set(p.sourceCheck.map((c) => c.carry));
    const byType = Map.groupBy([...new Map(hops.filter((h) => checked.has(h.type)).map((h) => [h.relKey, h])).values()], (h) => h.type);
    let verdict = null;
    search: for (const [type, list] of byType) for (const h1 of list) for (const h2 of list) {
      const made = { type, a: h1.a, b: h2.b, relKey: `${type}:${h1.a}>${h2.b}` };
      if (real.has(made.relKey)) continue;
      const m = await sourceCheck(p, [made], { recorded, db, fetchJson: off, fetchText: off });
      if (m.unanswered) continue;
      verdict = { made: made.relKey, matched: m.matched, differs: m.differs.length };
      if (m.differs.length) break search;
    }
    assert.ok(verdict, `${key}: found a made-up hop with a recorded answer`);
    assert.deepEqual([verdict.matched, verdict.differs], [0, 1], `${key}: made-up ${verdict.made}`);
  });
}
