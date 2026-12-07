// Wave 6 A: the upstream panel's empty case. Harris Nuclear Plant (NC0392992) draws from Thomas Creek, on a
// reach, with no permitted outfall above it: the panel says so instead of "its source is outside this basin's
// graph". The page decides from intakes.geojson's seg (own intakes only); this pins that no utility in the store
// is on a river only through a seller with nothing above, so that shortcut never says the wrong sentence.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));

test("the panel's two empty sentences, and which utility each one is for", async () => {
  const app = read("web/app.js").toString();
  assert.ok(app.includes("): no permitted outfall in this store is upstream of its intake.</p>"));
  assert.ok(app.includes("): its source is outside this basin's graph."));
  assert.ok(app.includes("intakes.features.some((f) => f.properties.pwsid === pwsid && f.properties.seg)"));

  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });
  const onReach = new Set(JSON.parse(read("web/data/intakes.geojson")).features.filter((f) => f.properties.seg).map((f) => f.properties.pwsid));
  const chain = `MATCH chain = (:Utility {pwsid: $pwsid})-[:BUYS_FROM]->{0,3}(u:Utility)
    WHERE all(r IN relationships(chain) WHERE r.availability = 'P' OR $include_emergency)
      AND all(x IN nodes(chain)[1..-1] WHERE x.active) AND (size(relationships(chain)) = 0 OR nodes(chain)[0].active)
    MATCH (u)-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(:Seg) RETURN count(*) AS n`;
  for (const include_emergency of [false, true]) {
    const own = [], viaSeller = [];
    for (const u of JSON.parse(read("web/data/utilities.json"))) {
      if ((await db.query(db.queries.upstream_count, { pwsid: u.pwsid, include_emergency })).rows[0].outfalls > 0) continue;
      if (!(await db.query(chain, { pwsid: u.pwsid, include_emergency })).rows[0].n) continue;
      (onReach.has(u.pwsid) ? own : viaSeller).push(u.pwsid);
    }
    assert.deepEqual(own, ["NC0392992"], `emergency ${include_emergency}: the intake-on-a-reach, nothing-above case`);
    assert.deepEqual(viaSeller, [], `emergency ${include_emergency}: a seller-only case would get the off-graph sentence`);
  }
});
