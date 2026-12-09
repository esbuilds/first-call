import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { openDb } from "../../web/db.js";
import { clockAt, callList, callListOne, callListMany, restsOn, salesOnList, strikeAll, nearNames, STORM_MAX, findUtility, reachCheck, rowPattern, upstreamOf, upstreamCount, sweepRow, sweepAll, radiusContrast, traceDown, traceStep, toFixedEven, riverSegments, pinOffset, EMPTY_MESSAGE, MISSING_KM_WARN } from "../../web/calllist.js";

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
    riverSystems: 10, riverSystemsInRadius: 2 });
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

// call_list_one (the one statement) against the stitched walk, in relate-wasm.
async function assertOneMatches(start, includeEmergency) {
  const ref = await callList(db, start, { includeEmergency });
  const { rows } = await db.query(db.queries.call_list_one, { start_id: start, include_emergency: includeEmergency, max_sales: 3 });
  assert.deepEqual(rows.map((r) => r.pwsid), ref.rows.map((r) => r.pwsid), `pwsids for ${start}`);
  rows.forEach((r, i) => {
    const want = ref.rows[i];
    assert.deepEqual([r.kind, r.via, r.sales_deep, r.river_km, r.path],
      [want.kind, want.via, want.salesDeep, want.riverKm, want.path], `${r.pwsid} in ${start}`);
  });
  assert.equal(rows.length, ref.systems);
  assert.equal(rows.reduce((n, r) => n + (r.people ?? 0), 0), ref.people);
  const cons = rows.filter((r) => r.conservative);
  assert.equal(cons.length, ref.systemsConservative);
  assert.equal(cons.reduce((n, r) => n + (r.people ?? 0), 0), ref.peopleConservative);
}

test("call_list_one matches callList: Asheboro with and without emergency links, and South Durham", async () => {
  await assertOneMatches(ASHEBORO, false);
  await assertOneMatches(ASHEBORO, true);
  await assertOneMatches(SOUTH_DURHAM, false);
  const { rows } = await db.query(db.queries.call_list_one, { start_id: ASHEBORO, include_emergency: false, max_sales: 3 });
  assert.equal(rows.length, 77);
});

// #sales-mode: one statement, $max_sales caps the BUYS_FROM hops. River only is 0; the full list is 3.
test("sales mode: Asheboro is 10 systems river only, 77 with water sales, and each cap adds hop by hop", async () => {
  const counts = {};
  for (const maxSales of [0, 1, 2, 3]) {
    const cl = await callListOne(db, ASHEBORO, { maxSales });
    assert.equal(new Set(cl.rows.map((r) => r.pwsid)).size, cl.systems, `max_sales ${maxSales}: a pwsid twice`);
    assert.ok(cl.rows.every((r) => r.salesDeep <= maxSales), `max_sales ${maxSales}: a row deeper than the cap`);
    counts[maxSales] = [cl.systems, cl.people];
  }
  assert.deepEqual(counts, { 0: [10, 806849], 1: [50, 1216155], 2: [75, 1322339], 3: [77, 1322885] });
  const full = await callListOne(db, ASHEBORO);
  assert.equal(full.systems, 77, "the default is the full list");
  const river = await callListOne(db, ASHEBORO, { maxSales: 0 });
  assert.deepEqual(river.rows.map((r) => r.pwsid), full.rows.filter((r) => r.kind === "intake").map((r) => r.pwsid),
    "river only is the full list's river rows, in the same order");
});

// #proof shows the "// pattern:" first line of the statement that ran. As a comment it changes nothing in relate-wasm.
test("the pattern comment changes no row in relate-wasm, and PROFILE and the Edit guard's EXPLAIN accept it", async () => {
  const params = { start_id: ASHEBORO, include_emergency: false, max_sales: 3 };
  const q = db.queries.call_list_one;
  assert.ok(q.startsWith("// pattern: (:Outfall)-[:DISCHARGES_TO]->"), "call_list_one's first line is its pattern");
  const bare = q.split("\n").slice(1).join("\n");
  assert.deepEqual((await db.query(q, params)).rows, (await db.query(bare, params)).rows);
  assert.equal((await db.query(q, params, { profile: true })).rows.length, 77);
  const edit = await db.editRun(q, params);
  assert.ok(edit.ok, edit.error);
  assert.equal(edit.rows.length, 77);
  const many = { ids: [ASHEBORO, "NC0047384001"], include_emergency: false, max_sales: 3 };
  assert.deepEqual((await db.query(db.queries.call_list_many, many)).rows,
    (await db.query(db.queries.call_list_many.split("\n").slice(1).join("\n"), many)).rows);
  assert.ok(db.queries.call_list_one_seg.startsWith("// pattern: (:Seg)-[:FLOWS_TO]->"));
});

test("call_list_one matches callList on every tidal outfall with intakes downstream", async () => {
  const { rows: tidal } = await db.query("MATCH (o:Outfall)-[d:DISCHARGES_TO]->(:Seg) WHERE d.tidal RETURN o.id AS id ORDER BY id");
  let checked = 0;
  for (const { id } of tidal) {
    if ((await callList(db, id)).rows.length) { await assertOneMatches(id, false); checked++; }
  }
  assert.ok(checked > 0, "no tidal outfall with downstream intakes");
});

// callListOne (the page's statement, plus phones) against callList, row for row, in every case the
// parity test above covers: Asheboro with and without emergency links, a tidal start, a pin, the
// reservoir warning, and the empty result. The phone fields are the only difference, by design.
const withoutPhones = (cl) => ({ ...cl, rows: cl.rows.map(({ phone, phoneExt, ...r }) => r) });
test("callListOne matches callList in full: Asheboro, emergency, a tidal start, pins, a reservoir warning, the empty one", async () => {
  const { rows: tidalStarts } = await db.query(
    "MATCH (o:Outfall)-[d:DISCHARGES_TO]->(:Seg) WHERE d.tidal RETURN o.id AS id ORDER BY id");
  let tidal = null;
  for (const { id } of tidalStarts) {
    if ((await callList(db, id)).rows.length) { tidal = id; break; }
  }
  const cases = [
    { start: ASHEBORO },
    { start: ASHEBORO, emergency: true },
    { start: tidal },
    { start: DEEP_RIVER_PIN },
    { start: { seg: "s8869838", comid: 8869838 } }, // mid segment
    { start: SOUTH_DURHAM },
    { start: "NC0066711001" }, // Wilmington Terminal: below every intake
  ];
  for (const c of cases) {
    const ref = await callList(db, c.start, { includeEmergency: !!c.emergency, rivers });
    const got = await callListOne(db, c.start, { includeEmergency: !!c.emergency, rivers });
    assert.deepStrictEqual(withoutPhones(got), ref, `callListOne differs from callList for ${JSON.stringify(c)}`);
  }
});

test("callListOne rows carry the SDWIS phone: 77 for Asheboro, most with a number, all in the (919) 777-1800 form", async () => {
  const cl = await callListOne(db, ASHEBORO);
  assert.equal(cl.rows.length, 77);
  const numbers = cl.rows.filter((r) => r.phone);
  assert.ok(numbers.length >= 70, `only ${numbers.length} of 77 have a number`);
  for (const r of numbers) assert.match(r.phone, /^\(\d{3}\) \d{3}-\d{4}$/);
  assert.ok(cl.rows.every((r) => r.phoneExt === null || typeof r.phoneExt === "string"));
});

test("findUtility: Raleigh resolves to City of Raleigh, and Raleigh has no path from Asheboro", async () => {
  const hit = await findUtility(db, "Raleigh");
  assert.equal(hit?.pwsid, RALEIGH);
  assert.equal(await reachCheck(db, ASHEBORO, hit.pwsid, false, "reach_check_row"), null);
  assert.equal(await findUtility(db, "zzqxvwk"), null);
});

test("reach_check_row proves every Asheboro row: its path is the row's path, emergency on and off", async () => {
  for (const includeEmergency of [false, true]) {
    const cl = await callListOne(db, ASHEBORO, { includeEmergency });
    for (const r of cl.rows) {
      const hit = await reachCheck(db, ASHEBORO, r.pwsid, includeEmergency, "reach_check_row");
      assert.ok(hit, `no path for ${r.pwsid}`);
      assert.deepStrictEqual(hit.path, r.path, r.pwsid);
    }
  }
});

test("a closed intake in the tab changes no call-list number, and reachCheck defaults to reach_check_row", async () => {
  const SANFORD = "NC0353010";
  const before = await callListOne(db, ASHEBORO);
  try {
    await db.query(db.queries.set_intake_closed, { pwsid: SANFORD, closed: true });
    const after = await callListOne(db, ASHEBORO);
    assert.deepStrictEqual([after.systems, after.people, after.systemsConservative, after.peopleConservative],
      [before.systems, before.people, before.systemsConservative, before.peopleConservative]);
    assert.deepStrictEqual(after.rows.map((r) => r.pwsid), before.rows.map((r) => r.pwsid));
  } finally {
    await db.query(db.queries.set_intake_closed, { pwsid: SANFORD, closed: false });
  }
  const calls = [];
  const spy = { queries: db.queries, query: (c, p) => { calls.push(c); return db.query(c, p); } };
  await reachCheck(spy, ASHEBORO, "NC0353015"); // Broadway, a direct buyer of Sanford
  assert.ok(calls.includes(db.queries.reach_check_row), "reachCheck's default is not reach_check_row");
  assert.equal(db.queries.reach_check, undefined, "the retired reach_check template is still shipped");
});

// Upstream from a tap (Card 1). The Python suite proves the symmetry with call_list_one over every outfall.
const OAK_ISLAND = "NC0410020";
test("upstreamOf: Oak Island has 609 permitted outfalls upstream, 46 major, nearest 7.8 km above Brunswick County's intake", async () => {
  const t0 = Date.now();
  const rows = await upstreamOf(db, OAK_ISLAND);
  console.log(`# upstream_of Oak Island ${Date.now() - t0} ms`);
  assert.equal(rows.length, 609);
  assert.equal(rows.filter((r) => r.major).length, 46);
  assert.ok(rows.some((r) => r.id === ASHEBORO), "Asheboro's outfall is upstream of Oak Island");
  assert.equal(rows[0].id, "NC0032913001");
  assert.equal(rows[0].river_pwsid, "NC0410045");
  assert.equal(toFixedEven(rows[0].river_km, 1), "7.8");
  // The km to Oak Island on Asheboro's own call list is the km upstream_of gives Asheboro.
  const ash = rows.find((r) => r.id === ASHEBORO);
  const oak = asheboro.rows.find((r) => r.pwsid === OAK_ISLAND);
  assert.ok(Math.abs(ash.river_km - oak.riverKm) < 1e-9);
});

test("upstreamOf: Raleigh's source is outside this graph, so no rows", async () => {
  assert.deepEqual(await upstreamOf(db, RALEIGH), []);
});

test("upstreamCount: Oak Island 609 outfalls, 46 major, in one statement with no paths", async () => {
  const t0 = Date.now();
  const c = await upstreamCount(db, OAK_ISLAND);
  console.log(`# upstream_count Oak Island ${Date.now() - t0} ms`);
  assert.deepEqual(c, { outfalls: 609, major: 46 });
  assert.deepEqual(await upstreamCount(db, RALEIGH), { outfalls: 0, major: 0 });
  assert.ok(db.queries.upstream_count.includes("ANY SHORTEST") && !db.queries.upstream_count.includes("p ="));
});

// Basin sweep (Card 2): the page's "Run it in this tab" loops sweepRow over outfall_picker and compares
// with web/data/sweep.json. Here: the swept ids, and the rows for a sample that covers each case.
test("sweepRow in relate-wasm matches web/data/sweep.json, and the file sweeps every outfall_picker id", async () => {
  const sweep = JSON.parse(read("web/data/sweep.json"));
  const want = new Map(sweep.outfalls.map((r) => [r.id, r]));
  const picker = (await db.query(db.queries.outfall_picker)).rows.map((r) => r.id).sort();
  assert.deepEqual([...want.keys()], picker);
  // Asheboro, the one intake-but-no-buyer outfall, one below every intake, one of the 600k+ group.
  const top = sweep.outfalls.find((r) => r.buyer_people >= 750_000).id;
  for (const id of [ASHEBORO, "NC0043796001", WILMINGTON_TERMINAL, top]) {
    assert.deepEqual(await sweepRow(db, id), want.get(id), id);
  }
  assert.deepEqual(want.get(ASHEBORO), { id: ASHEBORO, river: 10, river_people: 806_849, buyers: 67, buyer_people: 516_036 });
});

// sweep_all: the page's "Run it in this tab" is one statement now. It equals sweep.json on every outfall
// (an outfall with no row reaches nothing and counts as zero), and it is the sweep the loop above counts.
test("sweepAll in relate-wasm: one statement that equals web/data/sweep.json for all 759 outfalls", async () => {
  const sweep = JSON.parse(read("web/data/sweep.json"));
  const want = new Map(sweep.outfalls.map((r) => [r.id, r]));
  const t0 = Date.now();
  const rows = await sweepAll(db);
  console.log(`# sweep_all ${Date.now() - t0} ms, ${rows.length} rows`);
  const got = new Map(rows.map((r) => [r.id, r]));
  assert.equal(got.size, rows.length);
  const zero = { river: 0, river_people: 0, buyers: 0, buyer_people: 0 };
  for (const [id, w] of want) assert.deepEqual(got.get(id) ?? { id, ...zero }, w, id);
  assert.equal(rows.length, 610);
  assert.deepEqual(got.get(ASHEBORO), want.get(ASHEBORO));
  assert.ok(db.queries.sweep_all.startsWith("MATCH (i:Intake)") && db.queries.sweep_all.includes("ANY SHORTEST"));
});

// Storm mode (Card 5): callListMany runs call_list_many from many outfalls at once.
test("callListMany with one source is callListOne row for row: Asheboro 77 / 1,322,885", async () => {
  const one = await callListOne(db, ASHEBORO), many = await callListMany(db, [ASHEBORO]);
  assert.equal(many.systems, 77);
  assert.equal(many.people, 1_322_885);
  assert.deepEqual([many.systemsConservative, many.peopleConservative], [47, 1_069_372]);
  assert.deepEqual(many.rows.map(({ source, sources, ...r }) => r), one.rows);
  assert.ok(many.rows.every((r) => r.source === ASHEBORO && r.sources === 1));
});

test("callListMany keeps each river system's nearest source: two sources, each km the smaller of the two runs", async () => {
  const a = byPwsid(await callListOne(db, ASHEBORO)), b = byPwsid(await callListOne(db, SOUTH_DURHAM));
  const many = await callListMany(db, [ASHEBORO, SOUTH_DURHAM]);
  for (const r of many.rows.filter((x) => x.kind === "intake")) {
    const km = [a[r.pwsid], b[r.pwsid]].filter((x) => x?.kind === "intake").map((x) => x.riverKm);
    assert.ok(Math.abs(r.riverKm - Math.min(...km)) < 1e-9, r.pwsid);
    assert.equal(r.sources, km.length, r.pwsid);
  }
});

test("storm mode over every major outfall: 63 sources, Sanford first at 7.8 km, reached by 24; the cap is enforced", async () => {
  const majors = (await db.query(db.queries.outfall_picker)).rows.filter((o) => o.major).map((o) => o.id);
  assert.equal(majors.length, 63);
  assert.ok(majors.length <= STORM_MAX);
  const t0 = Date.now();
  const cl = await callListMany(db, majors);
  console.log(`# call_list_many, 63 major outfalls: ${Date.now() - t0} ms`);
  const first = cl.rows[0];
  assert.deepEqual([first.pwsid, toFixedEven(first.riverKm, 1), first.sources], ["NC0353010", "7.8", 24]);
  await assert.rejects(callListMany(db, []), /1 to/);
  await assert.rejects(callListMany(db, Array.from({ length: STORM_MAX + 1 }, (_, i) => `X${i}`)), /1 to/);
});

test("the README's storm link, ?start=box:35.5,-80.3,36.4,-78.8: 29 sources, 94 systems, 2,129,292 people, Sanford first, reached by 23", async () => {
  const [[s, w], [n, e]] = [[35.5, -80.3], [36.4, -78.8]];
  const ids = (await db.query(db.queries.outfall_picker)).rows
    .filter((o) => o.major && o.lat >= s && o.lat <= n && o.lon >= w && o.lon <= e).map((o) => o.id).sort(); // as startStorm picks them
  assert.equal(ids.length, 29);
  const cl = await callListMany(db, ids);
  assert.deepEqual([cl.systems, cl.people], [94, 2_129_292]);
  assert.deepEqual([cl.rows[0].pwsid, toFixedEven(cl.rows[0].riverKm, 1), cl.rows[0].sources, cl.rows[0].source], ["NC0353010", "7.8", 23, "NC0003433008"]);
});

test("clockAt: Asheboro at the flows from July 10, 2026 puts Sanford at 285 h (mean 110); a pin works too", async () => {
  const at = await clockAt(db, "NC0026123001", "2026-07-10");
  const sanford = at.get("NC0353010");
  assert.ok(Math.abs(sanford.hours - 109.94) < 0.01, `mean ${sanford.hours}`);
  assert.ok(Math.abs(sanford.hoursAt - 284.5) < 0.5, `at ${sanford.hoursAt}`);
  assert.deepEqual(sanford.gauges, ["Deep River at Ramseur", "Deep River at Moncure", "Cape Fear River at Lillington"]);
  const held = await clockAt(db, "NC0026123001", "2026-11-24");
  assert.ok(held.get("NC0353010").hoursAt > 200 && held.get("NC0353010").hoursAt < sanford.hoursAt);
  const pin = await clockAt(db, DEEP_RIVER_PIN, "2026-07-10", { rivers });
  assert.ok(pin.size > 0 && [...pin.values()].every((r) => r.hoursAt == null || r.hoursAt >= r.hours));
});

test("clockAt: the Greensboro diesel pin at November 24's flow puts Pittsboro at 7.4 days (3.4 at mean flow), the video's numbers", async () => {
  const { snapPin, buildSegIndex } = await import("../../web/snap.js");
  const hit = snapPin(36.08587, -79.79704, buildSegIndex(JSON.parse(read("web/data/rivers.geojson"))));
  const at = (await clockAt(db, { seg: hit.segId, comid: hit.comid }, "2026-11-24", { rivers })).get("NC0319015");
  assert.equal(toFixedEven(at.hours / 24, 1), "3.4");
  assert.equal(toFixedEven(at.hoursAt / 24, 1), "7.4");
  assert.deepEqual(at.gauges, ["Haw River at Haw River", "Haw River near Bynum"]);
});

test("restsOn: 63 of Asheboro's 67 buyer rows rest on a sale; Johnston Co-West > Harnett carries 16 / 167,268; Python's numbers", async () => {
  const JOHNSTON = "NC0351070>NC0343045";
  const cl = await callListOne(db, ASHEBORO);
  const r = await restsOn(db, cl);
  assert.equal(r.buyers, 67);
  assert.equal(r.resting, 63);
  assert.equal(r.carried.size, 63);
  assert.equal(r.carried.get(JOHNSTON), 16);
  const people = new Map(cl.rows.map((x) => [x.pwsid, x.people ?? 0]));
  const on = [...r.byRow].filter(([, v]) => v.restsOn.includes(JOHNSTON)).map(([p]) => p);
  assert.equal(on.reduce((n, p) => n + people.get(p), 0), 167_268);
  assert.deepEqual(r.byRow.get("NC0351020").restsOn, [JOHNSTON, "NC0351020>NC0351070"]); // Clayton, river end first
  assert.deepEqual([...r.byRow].filter(([, v]) => !v.restsOn.length).map(([p, v]) => [p, v.chains]).sort(),
    [["NC0326020", 2], ["NC0351025", 2], ["NC0392055", 2], ["NC5026019", 2]]);
  const jcw = r.byRow.get("NC0351070");
  assert.deepEqual(jcw.intakes, ["NEUSE RIVER"]);
  assert.ok(jcw.sellers.some((s) => s.name === "RALEIGH, CITY OF"));
  const em = await restsOn(db, await callListOne(db, ASHEBORO, { includeEmergency: true }), true);
  assert.equal(em.buyers, 104);
  assert.equal(em.carried.size, 89);
  assert.equal(em.carried.get("NC0382070>NC0343010"), 13); // Sampson Co Water District II > Dunn
});

test("callListOne with cut runs call_list_cut(_seg): [] is the plain list, Johnston Co-West > Harnett cut gives 61 / 1,155,617, the rows that rest on it leave", async () => {
  const JOHNSTON = "NC0351070>NC0343045";
  const base = await callListOne(db, ASHEBORO);
  assert.deepEqual(await callListOne(db, ASHEBORO, { cut: [] }), base);
  assert.deepEqual(await callListOne(db, DEEP_RIVER_PIN, { rivers, cut: [] }), await callListOne(db, DEEP_RIVER_PIN, { rivers }));
  const nodes = (await db.query("MATCH () RETURN count(*) AS n", {})).rows[0].n;
  const cut = await callListOne(db, ASHEBORO, { cut: [JOHNSTON] });
  assert.equal(cut.systems, 61);
  assert.equal(cut.people, 1_155_617);
  const stay = new Set(cut.rows.map((r) => r.pwsid));
  const gone = base.rows.filter((r) => !stay.has(r.pwsid)).map((r) => r.pwsid).sort();
  const r = await restsOn(db, base);
  assert.deepEqual(gone, [...r.byRow].filter(([, v]) => v.restsOn.includes(JOHNSTON)).map(([p]) => p).sort());
  assert.equal((await db.query("MATCH () RETURN count(*) AS n", {})).rows[0].n, nodes);
});

test("strikeAll: every sale record on the list, struck in turn, drops exactly what rests_on counts (Asheboro 63 of 72, Chemours 9 of 9)", async () => {
  for (const [start, n, changed] of [[ASHEBORO, 72, 63], ["NC0003573002", 9, 9]]) {
    const base = await callListOne(db, start), rests = await restsOn(db, base);
    const sales = salesOnList(base, rests);
    assert.equal(sales.length, n);
    assert.equal(new Set(sales).size, n, "a sale record listed twice");
    const order = base.rows.map((r) => r.pwsid), at = (s) => order.indexOf(s.split(">")[0]);
    assert.ok(sales.every((s, i) => !i || at(sales[i - 1]) <= at(s)), "sale records out of call-list order");
    const seen = [];
    const res = await strikeAll(db, start, base, sales, { onEach: (r, i) => { seen.push(i); } });
    assert.deepEqual(seen, [...sales.keys()]);
    assert.deepEqual(res.map((r) => r.sale), sales, "results keep the order given");
    assert.equal(res.filter((r) => r.systems > 0).length, changed);
    for (const r of res) assert.equal(r.systems, rests.carried.get(r.sale) ?? 0, `${r.sale}: drop differs from rests_on`);
    if (start === ASHEBORO) {
      const top = res.reduce((a, b) => (b.systems > a.systems ? b : a));
      assert.deepEqual(top, { sale: "NC0351070>NC0343045", systems: 16, people: 167_268 });
    }
  }
});

// Trace it back (traceStep: trace_candidates and trace_next). tests/pipeline/test_trace.py runs every source.
const KINGS_BLUFF = "s8831848"; // Oak Island's one intake reach, through its sellers
const HASKETTS = "s8869838"; // Asheboro's reach: ASHEBORO WWTP and CITY OF ASHEBORO (NCL026123)

test("traceStep from Oak Island's tap: 609, the Haw first, Asheboro's two permits on one reach in 9 samples", async () => {
  const down = await traceDown(db, ASHEBORO);
  const found = [], clear = [], left = [], names = [], ties = [];
  let st = await traceStep(db, [KINGS_BLUFF]);
  assert.equal(st.n, (await upstreamCount(db, OAK_ISLAND)).outfalls);
  while (st.next) {
    left.push(st.n);
    names.push(st.next.name);
    ties.push(st.next.tie_name);
    assert.equal(st.next.n, st.n);
    (down.has(st.next.sample) ? found : clear).push(st.next.sample);
    st = await traceStep(db, [KINGS_BLUFF], found, clear);
  }
  assert.deepEqual([...left, st.n], [609, 228, 132, 65, 29, 19, 9, 5, 3, 2]);
  assert.equal(names[0], "Haw River");
  assert.equal(ties[0], "New Hope River"); // 381 or 228 of 609: the same distance from half
  assert.deepEqual(st.reaches.map((r) => [r.seg, r.name, [...r.outfalls].sort()]), [[HASKETTS, "Hasketts Creek", [ASHEBORO, "NCL026123"]]]);
  assert.ok(st.ms.next >= 0 && st.ms.candidates >= 0);
});

test("traceStep: every reach in play is listed by river km, and a sample that splits nothing is never asked", async () => {
  const st = await traceStep(db, [KINGS_BLUFF], ["s8898016"], []); // say the Haw sample came back found
  assert.equal(st.n, 381);
  const km = st.reaches.map((r) => r.km);
  assert.deepEqual(km, [...km].sort((a, b) => a - b));
  assert.ok(st.next.above > 0 && st.next.above < st.n && st.next.rest === st.n - st.next.above);
});

test("traceStep with candidates false runs trace_next alone, until no sample splits what is left", async () => {
  const st = await traceStep(db, [KINGS_BLUFF], [], [], { candidates: false });
  assert.equal(st.reaches, null);
  assert.equal(st.ms.candidates, null);
  assert.equal(st.n, 609);
  const end = await traceStep(db, [KINGS_BLUFF], [HASKETTS], ["s8872030", "s8872028"], { candidates: false });
  assert.equal(end.next, null); // nothing left to split, so trace_candidates runs for the last card
  assert.equal(end.n, 2);
  assert.deepEqual(end.reaches.map((r) => r.seg), [HASKETTS]);
});

test("nearNames: a typo gets the closest utility names by spelling, nothing for noise (F10)", () => {
  const u = JSON.parse(read("web/data/utilities.json"));
  const names = (t) => nearNames(u, t).map((x) => x.name);
  assert.deepEqual(names("Sanfrod"), ["SANFORD, CITY OF"]);
  assert.deepEqual(names("Ashboro"), ["ASHEBORO, CITY OF"]);
  assert.deepEqual(names("Raliegh"), ["RALEIGH, CITY OF"]);
  assert.deepEqual(names("Johnston Co Wst"), ["JOHNSTON CO-WEST", "JOHNSTON CO-EAST"]);
  assert.deepEqual(names("xyzzyq"), []);
  assert.deepEqual(names("ab"), []);
  assert.ok(nearNames(u, "Fayetville").length <= 3);
});

// Wave 12: the Outfall 002 card's rerun, which the video speaks ("five", then "fourteen").
test("Outfall 002 (NC0003573002): river only 5 systems; with water sales 14 systems and 452,109 people served", async () => {
  const river = await callListOne(db, "NC0003573002", { maxSales: 0 });
  const sales = await callListOne(db, "NC0003573002", { maxSales: 3 });
  assert.equal(river.systems, 5);
  assert.equal(sales.systems, 14);
  assert.equal(sales.people, 452_109);
  // The card's two lines: the river stops at Brunswick County's intake; a sale record reaches Oak Island.
  assert.ok(river.rows.some((r) => r.pwsid === "NC0410045" && r.kind === "intake"));
  assert.ok(sales.rows.some((r) => r.pwsid === "NC0410020" && r.via === "NC0410045"));
});

// Wave 12 flagship: tour stop 3 and Holly Springs' row, the lead example.
test("Holly Springs (NC0392050): 51,947 people served, one sale from Harnett Regional Water, whose intake is 174.4 river km and 123 h below Asheboro", async () => {
  const cl = await callListOne(db, ASHEBORO, { maxSales: 3 });
  const holly = cl.rows.find((r) => r.pwsid === "NC0392050");
  const harnett = cl.rows.find((r) => r.pwsid === "NC0343045" && r.kind === "intake");
  assert.equal(holly.people, 51_947);
  assert.equal(holly.salesDeep, 1);
  assert.equal(holly.via, "NC0343045");
  assert.equal(harnett.riverKm.toFixed(1), "174.4");
  assert.equal(harnett.clock, "ok");
  assert.equal(Math.round(harnett.hours), 123);
  assert.ok(readFileSync(new URL("../../web/app.js", import.meta.url), "utf8").includes("whose Cape Fear intake is 174.4 river km below this outfall."));
});

test("callListOne rows carry ownSource: Asheboro's 67 buyers, 61 buy all their water and 6 also have their own source", async () => {
  const buyers = (await callListOne(db, ASHEBORO)).rows.filter((r) => r.kind === "buyer");
  assert.deepEqual([buyers.length, buyers.filter((r) => r.ownSource === false).length, buyers.filter((r) => r.ownSource === true).length], [67, 61, 6]);
});

// ROWPATH: the open row's pattern line. The {n} and every relationship are checked hop by hop against graph.json,
// not against the function's own arithmetic.
test("rowPattern: Asheboro rows read as the graph's own relationships, with the real FLOWS_TO count", async () => {
  const graph = JSON.parse(read("web/data/graph.json"));
  const has = new Set(Object.entries(graph.rels).flatMap(([t, rs]) => rs.map((r) => `${r.a}|${t}|${r.b}`)));
  const names = new Map((await callListOne(db, ASHEBORO)).rows.map((r) => [r.pwsid, r.name]));
  const name = (p) => names.get(p) ?? p;
  const line = async (pwsid) => {
    const r = await reachCheck(db, ASHEBORO, pwsid);
    const segs = r.path.slice(1, -(r.salesDeep + 2)), intake = r.path.at(-(r.salesDeep + 2)), sales = r.path.slice(-(r.salesDeep + 1));
    const hops = [[ASHEBORO, "DISCHARGES_TO", segs[0]], ...segs.slice(1).map((s, i) => [segs[i], "FLOWS_TO", s]),
      [intake, "DRAWS_FROM", segs.at(-1)], [sales[0], "OPERATES", intake], ...sales.slice(1).map((b, i) => [b, "BUYS_FROM", sales[i]])];
    for (const h of hops) assert.ok(has.has(h.join("|")), `no ${h.join(" ")} in graph.json`);
    const out = rowPattern(r.path, r.salesDeep, "Outfall ASHEBORO WWTP", name);
    assert.equal(out.match(/FLOWS_TO\]->\{(\d+)\}/)[1], String(segs.length - 1));
    assert.equal(out.match(/BUYS_FROM/g)?.length ?? 0, r.salesDeep);
    return out;
  };
  assert.equal(await line("NC0353130"), "(Outfall ASHEBORO WWTP)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{21}(:Seg)<-[:DRAWS_FROM]-(Intake S01)<-[:OPERATES]-(PILGRIM'S PRIDE WATER SYSTEM)");
  assert.equal(await line("NC0319050"), "(Outfall ASHEBORO WWTP)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{30}(:Seg)<-[:DRAWS_FROM]-(Intake S01)<-[:OPERATES]-(SANFORD, CITY OF)<-[:BUYS_FROM]-(CHATHAM CO-ASBURY)<-[:BUYS_FROM]-(CHATHAM CO-SW CHATHAM)");
  assert.equal(await line("NC0392050"), "(Outfall ASHEBORO WWTP)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{34}(:Seg)<-[:DRAWS_FROM]-(Intake S01)<-[:OPERATES]-(HARNETT REGIONAL WATER)<-[:BUYS_FROM]-(HOLLY SPRINGS, TOWN OF)");
  // A pin starts at its own Seg; an intake on that Seg has no FLOWS_TO hop.
  assert.equal(rowPattern(["pin", "s1", "X-RW1", "U1"], 0, null), "(Pin :Seg)<-[:DRAWS_FROM]-(Intake RW1)<-[:OPERATES]-(U1)");
});
