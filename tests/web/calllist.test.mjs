import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { openDb } from "../../web/db.js";
import { callList, reachCheck, radiusContrast, toFixedEven, riverSegments, pinOffset, EMPTY_MESSAGE, MISSING_KM_WARN } from "../../web/calllist.js";

const ASHEBORO = "NC0026123001";
const RALEIGH = "NC0392010";
const WILMINGTON_TERMINAL = "NC0066711001"; // Cape Fear River km 42.1, below every intake
const DEEP_RIVER_PIN = { seg: "s8875954", comid: 8875906 }; // the pin in snap.test.mjs, 9th reach of 17
const SOUTH_DURHAM = "NC0047597001"; // its path to Sanford crosses 29.3 km of Jordan Lake reaches with no velocity

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
let db;
let asheboro;
const rivers = riverSegments(JSON.parse(read("web/data/rivers.geojson")));
before(async () => {
  db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")),
  });
  asheboro = await callList(db, ASHEBORO);
  console.log(`# graph load ${db.loadMs} ms`);
});

test("web/data/queries.json is byte-identical to agent/queries.json", () => {
  assert.ok(read("web/data/queries.json").equals(read("agent/queries.json")));
});

const byPwsid = (cl) => Object.fromEntries(cl.rows.map((r) => [r.pwsid, r]));

test("Asheboro: 77 systems, 1,322,885 people, conservative 47 / 1,069,372", () => {
  assert.equal(asheboro.systems, 77);
  assert.equal(asheboro.rows.length, 77);
  assert.equal(asheboro.people, 1_322_885);
  assert.equal(asheboro.systemsConservative, 47);
  assert.equal(asheboro.peopleConservative, 1_069_372);
  assert.equal(asheboro.emptyMessage, null);
  const river = asheboro.rows.filter((r) => r.kind === "intake");
  assert.equal(river.length, 10);
  assert.equal(river.reduce((n, r) => n + (r.people ?? 0), 0), 806_849);
  const depths = {};
  for (const r of asheboro.rows.filter((r) => r.kind === "buyer")) depths[r.salesDeep] = (depths[r.salesDeep] ?? 0) + 1;
  assert.deepEqual(depths, { 1: 40, 2: 25, 3: 2 });
});

test("Asheboro clock values", () => {
  const rows = byPwsid(asheboro);
  const river = asheboro.rows.filter((r) => r.kind === "intake");
  assert.ok(Math.abs(river.at(-1).riverKm - 368.4) < 3.7); // International Paper, within 1% as in test_hero.py
  const tidal = river.filter((r) => r.clock === "refused");
  assert.ok(tidal.length >= 4);
  for (const r of tidal) {
    assert.equal(r.hours, null);
    const m = r.reason.match(/^tidal reach from km ([\d.]+): NHDPlus has no travel time there$/);
    assert.ok(m && Math.abs(Number(m[1]) - 327.6) < 0.05, r.reason); // the store's 327.6, as in test_hero.py
  }
  const warn = river.filter((r) => r.clock === "warning");
  assert.ok(warn.length >= 1);
  for (const r of warn) {
    assert.equal(r.reason, `at least ${toFixedEven(r.hours, 0)} hours at mean annual flow; ` +
      "lock pools slow the river and NHDPlus velocity ignores them");
  }
  const ok = river.find((r) => r.clock === "ok");
  assert.equal(ok.reason, null);
  assert.ok(ok.hours > 0);
  const sanford = river.find((r) => r.name.includes("SANFORD"));
  assert.ok(sanford);
  assert.ok(Math.abs(sanford.riverKm - 149.3) < 1.5);
  assert.equal(Math.round(sanford.hours), 110);
  // buyers inherit the seller's clock and hang under a seller row
  for (const b of asheboro.rows.filter((r) => r.kind === "buyer")) {
    const s = rows[b.via];
    assert.deepEqual([b.riverKm, b.hours, b.clock], [s.riverKm, s.hours, s.clock]);
    assert.deepEqual(b.path, [...s.path, b.pwsid]);
  }
  const ids = asheboro.rows.map((r) => r.pwsid);
  assert.equal(new Set(ids).size, ids.length);
});

test("emergency toggle: 114 systems, 2,319,049 people", async () => {
  const cl = await callList(db, ASHEBORO, { includeEmergency: true });
  assert.equal(cl.systems, 114);
  assert.equal(cl.people, 2_319_049);
});

test("test_no_intakes_downstream: Wilmington Terminal outfall, below every intake", async () => {
  const cl = await callList(db, WILMINGTON_TERMINAL);
  assert.equal(cl.rows.length, 0);
  assert.equal(cl.systems, 0);
  assert.equal(cl.people, 0);
  assert.equal(cl.emptyMessage, "No drinking-water intakes downstream of this point");
  assert.equal(cl.emptyMessage, EMPTY_MESSAGE);
});

test("reachCheck: no path to Raleigh, path to a reached utility; radiusContrast numbers", async () => {
  assert.equal(await reachCheck(db, ASHEBORO, RALEIGH), null);
  const rows = byPwsid(asheboro);
  const buyer = asheboro.rows.find((r) => r.kind === "buyer" && r.salesDeep === 2);
  const hit = await reachCheck(db, ASHEBORO, buyer.pwsid);
  assert.deepEqual(hit.path, rows[buyer.pwsid].path);
  const rc = await radiusContrast(db, ASHEBORO);
  assert.deepEqual(rc, { radiusMiles: 50, intakesInRadius: 51, downstreamInRadius: rc.downstreamInRadius,
    riverSystems: 10, riverSystemsInRadius: rc.riverSystemsInRadius });
});

test("reachCheck looks the buyer up with the utility_by_pwsid template, not retyped Cypher", async () => {
  const seen = [];
  const spy = { queries: db.queries, async query(q, p) { seen.push(q); return db.query(q, p); } };
  const buyer = asheboro.rows.find((r) => r.kind === "buyer");
  await reachCheck(spy, ASHEBORO, buyer.pwsid);
  assert.ok(seen.includes(db.queries.utility_by_pwsid));
  assert.ok(seen.every((q) => Object.values(db.queries).includes(q)), "every query is a named template");
});

test("find_start and seg_names run through relate-wasm and match Python", async () => {
  const run = async (name, params) => (await db.query(db.queries[name], params)).rows;
  const top = (rows) => rows.toSorted((a, b) => b.score - a.score).slice(0, 5);
  const byName = await run("find_start", { text: "asheboro" });
  assert.ok(top(byName).some((r) => r.id === ASHEBORO && r.kind === "outfall"), "Asheboro outfall in the top results");
  assert.ok(byName.some((r) => r.kind === "utility"));
  for (const text of [ASHEBORO, "NC0026123"]) {
    const exact = await run("find_start", { text });
    assert.equal(top(exact)[0].id, ASHEBORO);
    assert.equal(top(exact)[0].score, 100);
  }
  const segs = asheboro.rows[0].path.slice(1, -2);
  const names = await run("seg_names", { ids: segs });
  assert.deepEqual(new Set(names.map((r) => r.id)), new Set(segs));
  assert.ok(names.every((r) => r.name));
});

test("pinOffset sums the snapped reach through the segment end, skipping missing hours", () => {
  const seg = { id: "s1", comids: [1, 2, 3], km: [1.5, 2.25, 4], hours: [1, null, 2.5] };
  assert.deepEqual(pinOffset(seg, 2), { km: 6.25, hours: 2.5, velocity_missing: true, missing_km: 2.25 });
  assert.deepEqual(pinOffset(seg, 3), { km: 4, hours: 2.5, velocity_missing: false, missing_km: 0 });
  assert.throws(() => pinOffset(seg, 9), /comid 9 is not in segment s1/);
});

test("a pin start needs the river segments", async () => {
  await assert.rejects(callList(db, DEEP_RIVER_PIN), /pin start needs opts.rivers/);
});

test("toFixedEven rounds half to even like Python", () => {
  assert.equal(toFixedEven(0.5, 0), "0");
  assert.equal(toFixedEven(1.5, 0), "2");
  assert.equal(toFixedEven(2.5, 0), "2");
  assert.equal(toFixedEven(3.5, 0), "4");
  assert.equal(toFixedEven(0.25, 1), "0.2");
  assert.equal(toFixedEven(0.75, 1), "0.8");
  assert.equal(toFixedEven(329.7, 1), "329.7");
  assert.equal(toFixedEven(1.15, 1), "1.1"); // binary value is below the tie, as in Python
  assert.equal(toFixedEven(110.4, 0), "110");
});

// A canned db to pin sort order and rounding without the real graph.
function fakeDb(river) {
  return {
    queries: { call_list_river: "R", call_list_buyers: "B" },
    async query(q) { return { rows: q === "R" ? structuredClone(river) : [], ms: 0 }; },
  };
}
const base = { pwsid: "P1", name: "One", people: 10, intake: "I1", river_km: 5, hours: 2.5, tidal: false, pool: true, missing_km: 0, tidal_from_km: 0 };

test("sort compares segs element-wise; a shorter prefix sorts first", async () => {
  const cl = await callList(fakeDb([{ ...base, segs: ["a", "b"] }, { ...base, segs: ["a"] }]), "S");
  assert.deepEqual(cl.rows[0].path, ["S", "a", "I1", "P1"]);
  const cl2 = await callList(fakeDb([{ ...base, segs: ["b"] }, { ...base, segs: ["a", "z"] }]), "S");
  assert.deepEqual(cl2.rows[0].path, ["S", "a", "z", "I1", "P1"]);
});

test("pool warning hours use half-even like Python's {:.0f}", async () => {
  const half = async (h) => (await callList(fakeDb([{ ...base, hours: h, segs: ["a"] }]), "S")).rows[0].reason;
  assert.match(await half(2.5), /^at least 2 hours /);
  assert.match(await half(3.5), /^at least 4 hours /);
});

test("clock wording matches pipeline/queries.py test_clock_wording, the tide winning over everything", async () => {
  const clockOf = async (over) => {
    const [r] = (await callList(fakeDb([{ ...base, segs: ["a"], ...over }]), "S")).rows;
    return [r.clock, r.hours, r.reason];
  };
  assert.equal(MISSING_KM_WARN, 5);
  assert.deepEqual(await clockOf({ pool: false }), ["ok", 2.5, null]);
  assert.deepEqual(await clockOf({ pool: false, missing_km: 5 }), ["ok", 2.5, null]);
  assert.deepEqual(await clockOf({ pool: false, missing_km: 6.25 }),
    ["warning", 2.5, "at least 2 hours at mean annual flow; 6.2 km of lake or reservoir have no NHDPlus velocity"]);
  assert.deepEqual(await clockOf({ hours: 3.5 }),
    ["warning", 3.5, "at least 4 hours at mean annual flow; lock pools slow the river and NHDPlus velocity ignores them"]);
  assert.deepEqual(await clockOf({ hours: 3.5, missing_km: 6.25 }),
    ["warning", 3.5, "at least 4 hours at mean annual flow; lock pools slow the river and NHDPlus velocity " +
      "ignores them, and 6.2 km of lake or reservoir have no NHDPlus velocity"]);
  assert.deepEqual(await clockOf({ tidal: true, missing_km: 50, tidal_from_km: 300 }),
    ["refused", null, "tidal reach from km 300.0: NHDPlus has no travel time there"]);
});

// Parity with pipeline/queries.py, run through the real Python store.
const toJs = (v) => {
  if (Array.isArray(v)) return v.map(toJs);
  if (v && typeof v === "object") {
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k.replace(/_([a-z])/g, (_, c) => c.toUpperCase()), toJs(x)]));
  }
  return v;
};

function python(cases) {
  const code = `
import json, sys, relate
from pipeline.build_store import STORE
from pipeline.queries import call_list, reach_check, radius_contrast
c = relate.connect(str(STORE), read_only=True)
out = []
for k in json.loads(sys.argv[1]):
    if k["kind"] == "call_list": out.append(call_list(c, k["start"], k.get("emergency", False)))
    elif k["kind"] == "reach": out.append(reach_check(c, k["start"], k["pwsid"]))
    else: out.append(radius_contrast(c, k["start"]))
print(json.dumps(out))`;
  const res = execFileSync(".venv/bin/python", ["-c", code, JSON.stringify(cases)], { encoding: "utf8", maxBuffer: 1 << 28 });
  return JSON.parse(res).map(toJs);
}

test("parity with Python call_list: Asheboro, a tidal start, Asheboro with emergency, a pin, a reservoir warning", async () => {
  const { rows: tidalStarts } = await db.query(
    "MATCH (o:Outfall)-[d:DISCHARGES_TO]->(:Seg) WHERE d.tidal RETURN o.id AS id ORDER BY id");
  let tidal = null;
  for (const { id } of tidalStarts) {
    if ((await callList(db, id)).rows.length) { tidal = id; break; }
  }
  assert.ok(tidal, "no tidal outfall with downstream intakes");
  const cases = [
    { start: ASHEBORO },
    { start: tidal },
    { start: ASHEBORO, emergency: true },
    { start: DEEP_RIVER_PIN },
    { start: SOUTH_DURHAM },
  ];
  const py = python(cases.map((c) => ({ kind: "call_list", ...c })));
  for (const [i, c] of cases.entries()) {
    const js = await callList(db, c.start, { includeEmergency: !!c.emergency, rivers });
    assert.deepStrictEqual(js, py[i], `call list differs from Python for ${JSON.stringify(c)}`);
  }
  const durham = py.at(-1).rows.find((r) => r.kind === "intake" && r.name.includes("SANFORD"));
  assert.equal(durham.clock, "warning");
  assert.match(durham.reason, /^at least \d+ hours at mean annual flow; 29\.3 km of lake or reservoir have no NHDPlus velocity$/);
  const [pyReach, pyNo, pyRadius] = python([
    { kind: "reach", start: ASHEBORO, pwsid: asheboro.rows.find((r) => r.salesDeep === 3).pwsid },
    { kind: "reach", start: ASHEBORO, pwsid: RALEIGH },
    { kind: "radius", start: ASHEBORO },
  ]);
  assert.deepStrictEqual(await reachCheck(db, ASHEBORO, asheboro.rows.find((r) => r.salesDeep === 3).pwsid), pyReach);
  assert.equal(pyNo, null);
  assert.deepStrictEqual(await radiusContrast(db, ASHEBORO), pyRadius);
});
