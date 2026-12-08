// "Relate ran this" (wave 9 R1): each example's one statement gives the walk's list, row for row (and depth where
// it returns one), on every start; each cutStatement gives removeOne's list for every removable relationship on the
// list. Statements pass the engine's guard. NC reuses call_list_one; its cut form needs relate-wasm 1.6.0.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { loadProfile } from "../../web/profile.js";
import { reach, removeOne } from "../../web/engine.js";
import { runStatement, compare, runCut, withRelKeys, atLeast } from "../../web/statement.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const json = (p) => JSON.parse(read(p));
const wasm = read("web/vendor/relate-wasm/relate_bg.wasm");
const queries = json("web/data/queries.json");
const VERSION = json("web/vendor/relate-wasm/package.json").version;
const EX = {
  "nc-water": ["NC0026123001", "NC0003573002"],
  "relate-cargo": [null],
  "neo4j-npm": [null],
  "fda-predicates": ["48963", "46215", "29978"],
};

// As the page opens it: a cut form this engine runs gets its relationships keyed at load (about.cutKeys).
async function open(key) {
  const p = loadProfile(json(`web/data/examples/${key}/profile.json`));
  const about = json(`web/data/examples/${key}/about.json`);
  const raw = json(key === "nc-water" ? "web/data/graph.json" : `web/data/examples/${key}/graph.json`);
  const cuts = !!about.cutStatement && (!about.cutNeeds || atLeast(VERSION, about.cutNeeds));
  return { p, about, cuts, db: await openDb({ wasm, graph: cuts ? withRelKeys(raw, about.cutKeys) : raw, queries }) };
}

for (const [key, starts] of Object.entries(EX)) {
  test(`${key}: the one statement gives the walk's rows on every start`, async () => {
    const { p, about, db } = await open(key);
    assert.ok(about.statement, `${key} has a statement`);
    for (const s of starts) {
      const k = s ?? p.start.default;
      const walk = await reach(db, p, k);
      const one = await runStatement(db, about, k, queries);
      const c = compare(one.rows, walk.rows);
      assert.ok(c.same, `${key} ${k}: ${JSON.stringify(c)}`);
      assert.equal(one.rows.length, walk.rows.length);
      // Depth is compared where the statement returns one (all but npm, whose walk counts only Package hops).
      assert.equal(one.depths, key !== "neo4j-npm");
    }
  });
}

for (const key of ["relate-cargo", "neo4j-npm", "fda-predicates", "nc-water"]) {
  const about = json(`web/data/examples/${key}/about.json`);
  const skip = about.cutNeeds && !atLeast(VERSION, about.cutNeeds) ? `the cut form needs relate-wasm ${about.cutNeeds}; this is ${VERSION}` : false;
  test(`${key}: the cut statement gives removeOne's list for every removable relationship on the list`, { skip }, async () => {
    const { p, about, db, cuts } = await open(key);
    assert.ok(cuts);
    const types = new Set(p.carries.filter((c) => c.removable).map((c) => c.type));
    for (const s of EX[key]) {
      const k = s ?? p.start.default;
      const walk = await reach(db, p, k);
      let hops = [...new Set(walk.rows.flatMap((r) => r.via).filter((h) => types.has(h.type)).map((h) => h.relKey))];
      // NC: every intake and sale, and every fourth river link (the rest take minutes in removeOne and add nothing new).
      if (key === "nc-water") hops = hops.filter((h, i) => !h.startsWith("FLOWS_TO") || i % 4 === 0);
      assert.ok(hops.length > 10, `${key} ${k}: ${hops.length} removable relationships`);
      for (const rk of hops) {
        const { after } = await removeOne(db, p, k, rk);
        const cut = await runCut(db, about, k, rk);
        assert.deepEqual(cut.keys.sort(), after.map((r) => String(r.key)).sort(), `${key} ${k} without ${rk}`);
      }
    }
  });
}

test("nc-water: the cut form needs relate-wasm 1.6.0, and on an older engine the note says why", () => {
  const about = json("web/data/examples/nc-water/about.json");
  assert.equal(about.statement.query, "call_list_one");
  assert.equal(about.cutNeeds, "1.6.0");
  assert.deepEqual(about.cutKeys, ["FLOWS_TO"]);
  assert.match(about.cutStatement, /\[f:FLOWS_TO WHERE NOT f\.k IN \$cut\]/);
  assert.match(about.cutNote, /Fixed in PR #1270, from our report #1253, released in relate-wasm 1.6\.0\.$/);
  assert.equal(atLeast("1.5.0", about.cutNeeds), false);
  assert.equal(atLeast("1.5.1", about.cutNeeds), false);
  assert.equal(atLeast("1.6.0", about.cutNeeds), true);
});

test("withRelKeys keys only the named types, in the tab's copy, as the engine's relKey", () => {
  const g = json("web/data/graph.json");
  const k = withRelKeys(g, ["FLOWS_TO"]);
  assert.match(k.load.rels.FLOWS_TO, /SET x = r\.p, x\.k = 'FLOWS_TO:' \+ r\.a \+ '>' \+ r\.b$/);
  assert.equal(k.load.rels.BUYS_FROM, g.load.rels.BUYS_FROM);
  assert.notEqual(k.load.rels.FLOWS_TO, g.load.rels.FLOWS_TO);
  assert.equal(withRelKeys(g, []), g);
});

test("a statement that writes is refused by the guard before it runs", async () => {
  const { db } = await open("neo4j-npm");
  await assert.rejects(runStatement(db, { statement: { cypher: "MATCH (n:Package) DETACH DELETE n" } }, "x"), /Not run/);
  assert.ok((await db.query("MATCH (n:Package) RETURN count(n) AS n")).rows[0].n > 0);
});
