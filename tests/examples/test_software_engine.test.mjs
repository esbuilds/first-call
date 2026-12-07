// The engine (web/engine.js) on the two software bundles gives the numbers their Python kill tests pin.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { loadProfile } from "../../web/profile.js";
import { reach } from "../../web/engine.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const wasm = read("web/vendor/relate-wasm/relate_bg.wasm");
const bundle = async (key) => {
  const j = (f) => JSON.parse(read(`web/data/examples/${key}/${f}.json`));
  const profile = loadProfile(j("profile"));
  const db = await openDb({ graph: j("graph"), queries: {}, wasm });
  return { profile, db, rows: (await reach(db, profile, profile.start.default)).rows };
};

test("Relate: 1 declares rustls, 9 more through dependencies, 12 more only through their own tests, relate-wasm not reached", async () => {
  const { rows } = await bundle("relate-cargo");
  const crates = rows.filter((r) => !r.key.endsWith(" tests"));
  const base = (r) => r.key.replace(/ tests$/, "");
  const testsOnly = new Set(rows.filter((r) => r.key.endsWith(" tests")).map(base).filter((k) => !crates.some((c) => c.key === k)));
  assert.deepEqual(crates.filter((r) => r.via.length === 1).map((r) => r.key), ["relate-bolt"]);
  assert.equal(crates.filter((r) => r.via.length >= 2).length, 9);
  assert.equal(testsOnly.size, 12);
  assert.equal(new Set(rows.map(base)).size, 22);
  assert.ok(!rows.some((r) => base(r) === "relate-wasm"));
});

test("npm: 16 of 40 Neo4j packages had a range that admitted a bad release, 4 directly", async () => {
  const { rows, db } = await bundle("neo4j-npm");
  assert.equal(rows.length, 16);
  assert.deepEqual(rows.filter((r) => r.via.length === 2).map((r) => r.key).sort(),
    ["@neo4j/graphql-plugin-auth@2.2.0", "@neo4j/graphql@7.2.11", "@neo4j/introspector@5.0.0", "neo4j-keygen@1.1.5"]);
  assert.equal((await db.query("MATCH (p:Package) RETURN count(p) AS n")).rows[0].n, 40);
});
