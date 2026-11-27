// The flow clock at the NWS forecast (web/nwps.js), with two real /stageflow responses saved on 2026-11-25.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { clockAt } from "../../web/calllist.js";
import { NWS_LID, clearForecast, factor, fetchForecast, forecastReadings, isStale, nwsChange, observedCfs, writeForecast } from "../../web/nwps.js";

const ASHEBORO = "NC0026123001";
const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const graph = JSON.parse(read("web/data/graph.json"));
const queries = JSON.parse(read("agent/queries.json"));
const open = () => openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries });
const fixture = (lid) => JSON.parse(read(`tests/fixtures/nwps/${lid}-stageflow-2026-11-25.json`));
const LILLINGTON = fixture("LLLN7"), RAMSEUR = fixture("RMSN7");
const IV = JSON.parse(read("tests/fixtures/nwps/usgs-iv-2026-11-25.json"));
const gauges = graph.nodes.Gauge;

test("nwps: the JS factor equals pipeline/flow.py's on every reading in the store (to its 4 decimals)", () => {
  const bySite = new Map(gauges.map((g) => [g.site, g]));
  const siteOf = new Map(graph.rels.READ.map((r) => [r.b, r.a]));
  let n = 0;
  for (const r of graph.nodes.Reading) {
    const g = bySite.get(siteOf.get(r.id));
    assert.ok(Math.abs(factor(r.cfs / g.qa_cfs, g.qa_cfs, g.da_sqmi) - r.factor) <= 5e-5, r.id);
    n++;
  }
  assert.equal(n, 1012);
  assert.equal(factor(1, 3224, 3464), 1);
});

test("nwps: every gauge in the store has an NWS id", () => {
  assert.deepEqual(Object.keys(NWS_LID).sort(), gauges.map((g) => g.site).sort());
});

test("nwps: today is the last 24 h of USGS discharge at all 11 gauges; the NWS forecast is a change from its own latest flow", () => {
  const obs = observedCfs(IV);
  assert.equal(obs.size, 11);
  assert.ok([...obs.values()].every((o) => o.today === "2026-11-25" && o.cfs > 0));
  // Ramseur fell from 115 to 14.9 cfs over the saved day; the mean of its 94 values, computed separately in Python, is 61.07.
  assert.ok(Math.abs(obs.get("02100500").cfs - 61.0713) < 1e-3, `Ramseur ${obs.get("02100500").cfs}`);
  const m = nwsChange(LILLINGTON, "2026-11-25");
  assert.ok(m.length >= 4 && m.every((x) => x > 0), `${m.length} forecast days`);
  assert.deepEqual(nwsChange(RAMSEUR, "2026-11-25"), [], "Ramseur: stage only at the NWS, so no forecast flow");
});

// A fetch that serves the saved responses: Lillington's for gauges with a forecast, Ramseur's for the two without.
const stub = (fail = null) => async (url) => {
  if (fail) return { ok: false, status: fail };
  if (url.includes("waterservices.usgs.gov")) return { ok: true, status: 200, json: async () => IV };
  const lid = url.split("/").at(-2);
  return { ok: true, status: 200, json: async () => (["HRMN7", "RMSN7"].includes(lid) ? RAMSEUR : LILLINGTON) };
};

test("nwps: the forecast goes into the tab's graph, clock_at runs on it unchanged, and clearing it leaves the stored clock as it was", async () => {
  const db = await open();
  const stored = await clockAt(db, ASHEBORO, "2026-11-24");
  const fc = await fetchForecast(gauges, stub());
  assert.equal(fc.today, "2026-11-25");
  assert.equal(fc.withForecast, 9, "the stub gives Lillington's forecast to the nine gauges the NWS forecasts");
  const rows = forecastReadings(gauges, fc);
  const days = Math.max(...[...fc.bySite.values()].map((s) => s.cfs.length));
  assert.equal(rows.length, 11 * days, "every gauge gets the same number of days, so clock_at's day positions line up");
  await writeForecast(db, gauges, fc);
  await writeForecast(db, gauges, fc); // a second pick replaces, never doubles
  assert.equal((await db.query("MATCH (r:Reading {source: 'nwps'}) RETURN count(r) AS c")).rows[0].c, rows.length);
  const at = await clockAt(db, ASHEBORO, fc.today);
  const timed = [...at.values()].filter((r) => r.hours != null && r.hoursAt != null);
  assert.ok(timed.length >= 5, `${timed.length} river systems timed at the forecast`);
  // The forecast readings would change "November 24's flow, if it holds" (it reads every day from Nov 24 on),
  // which is why the page clears them whenever another option is picked.
  await clearForecast(db);
  assert.deepEqual(await clockAt(db, ASHEBORO, "2026-11-24"), stored);
});

test("nwps: at a forecast of mean flow on every gauge, the clock equals the mean-flow hours", async () => {
  const db = await open();
  const fc = { today: "2026-12-01", bySite: new Map(gauges.map((g) => [g.site, { cfs: [g.qa_cfs] }])) };
  await writeForecast(db, gauges, fc);
  for (const [pwsid, r] of await clockAt(db, ASHEBORO, fc.today)) {
    if (r.hoursAt != null) assert.ok(Math.abs(r.hoursAt - r.hours) < 1e-6, pwsid);
  }
});

test("nwps: an unreachable or failing source is an error that names it", async () => {
  await assert.rejects(fetchForecast(gauges, stub(503)), /USGS answered 503/);
  await assert.rejects(fetchForecast(gauges, async () => { throw new Error("offline"); }), /could not reach USGS \(offline\)/);
});

// From the independent review on 2026-11-26.
const iv = (...series) => ({ value: { timeSeries: series.map(([site, pts]) => ({
  sourceInfo: { siteCode: [{ value: site }] }, values: [{ value: pts.map(([dateTime, value]) => ({ dateTime, value })) }] })) } });

test("nwps: an Eastern day follows daylight time, so 00:30 EDT on July 10 is July 10", () => {
  assert.equal(observedCfs(iv(["X", [["2026-07-10T00:30:00.000-04:00", "10"]]])).get("X").today, "2026-07-10");
  assert.equal(observedCfs(iv(["X", [["2026-11-25T00:30:00.000-05:00", "10"]]])).get("X").today, "2026-11-25");
});

test("nwps: a gauge with an empty series counts as no discharge, not a crash", () => {
  assert.equal(observedCfs(iv(["X", []])).size, 0);
  assert.equal(observedCfs({ value: { timeSeries: [{ sourceInfo: { siteCode: [{ value: "X" }] }, values: [] }] } }).size, 0);
});

test("nwps: a forecast that skips a day holds the day before, so day positions stay dates", () => {
  const sf = { observed: { data: [{ validTime: "2026-11-25T12:00:00Z", secondary: 100 }] },
    forecast: { data: [{ validTime: "2026-11-27T17:00:00Z", secondary: 50 }, { validTime: "2026-11-28T17:00:00Z", secondary: 25 }] } };
  assert.deepEqual(nwsChange(sf, "2026-11-25"), [1, 0.5, 0.25]);
});

test("nwps: a response that isn't JSON is an error that names its source", async () => {
  const bad = async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError("Unexpected token '<'"); } });
  await assert.rejects(fetchForecast(gauges, bad), /USGS sent a response that is not JSON/);
});

test("nwps: a source that never answers times out with its name, so later picks aren't stuck behind it", async () => {
  const hang = async (url, init) => new Promise((_, reject) => init?.signal?.addEventListener("abort", () => reject(init.signal.reason)));
  const alive = setTimeout(() => {}, 5000); // AbortSignal.timeout's timer doesn't hold Node's event loop open
  await assert.rejects(fetchForecast(gauges, hang, 50), /could not reach USGS/);
  clearTimeout(alive);
});

test("nwps: a live fetch goes stale after an hour or when the Eastern day changes, so a tab left open overnight fetches again", async () => {
  const at = (iso) => Date.parse(iso);
  const fc = { fetchedAt: at("2026-11-25T17:00:00-05:00") };
  assert.equal(isStale(fc, at("2026-11-25T17:30:00-05:00")), false);
  assert.equal(isStale(fc, at("2026-11-25T18:01:00-05:00")), true, "over an hour");
  assert.equal(isStale({ fetchedAt: at("2026-11-25T23:50:00-05:00") }, at("2026-11-26T00:10:00-05:00")), true, "past midnight Eastern");
  assert.ok(Math.abs((await fetchForecast(gauges, stub())).fetchedAt - Date.now()) < 5000, "fetchForecast stamps when it fetched");
});
