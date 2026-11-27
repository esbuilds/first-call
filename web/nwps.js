// The flow clock at the flow the gauges report now and the National Weather Service's forecast, live.
// The only part of the page that needs the network, and only when "Hours at" picks it.
//
// Day 0 for each of the store's 11 gauges is the mean of the last 24 hours of USGS instantaneous discharge
// (waterservices.usgs.gov/nwis/iv, provisional), the same agency and gauge as the store's own readings.
// Days 1 to k follow the NWS forecast (api.water.noaa.gov/nwps/v1 /stageflow) as a change from its own latest
// observation: day k = USGS now x (NWS forecast for day k / NWS observed now). On 2026-11-25 the two disagreed
// at Lillington (USGS 272 cfs, NWS 127 cfs at the same time), so their flows are not mixed directly.
// A gauge with no NWS forecast or no NWS flow (Haw River near Moncure, Deep River at Ramseur) holds day 0,
// and every gauge holds its last day after that, the way clock_at treats any date past its last reading.
// The days are written into this tab's graph as Reading nodes from today onward (the store's own readings end
// before), so clock_at runs unchanged; clearForecast takes them out again.

// USGS site -> NWS gauge id, from api.water.noaa.gov/nwps/v1/gauges/<lid> (its usgsId), checked 2026-11-25.
// Haw River near Moncure and Deep River at Ramseur publish stage only there: no NWS flow and no forecast.
export const NWS_LID = {
  "02105769": "CPFN7", "02105500": "STPN7", "02102500": "LLLN7", "02098206": "HRMN7", "02102000": "MONN7",
  "02096960": "BYNN7", "02106500": "TOMN7", "02096500": "HAWN7", "02108000": "CHIN7", "02100500": "RMSN7",
  "02103000": "MANN7",
};
export const NWPS = "https://api.water.noaa.gov/nwps/v1";

// Jobson (1996) eq. 12 as a ratio, the same as pipeline/flow.py factor(); tests/web/nwps.test.mjs holds the two
// together on every reading in the store.
const CFS = 0.0283168466, SQMI = 2_589_988.11, G = 9.80665, SLOPE = 1e-3;
const vp = (q, qa, da) => 0.094 + 0.0143 * (da ** 1.25 * Math.sqrt(G) / qa) ** 0.919 * (q / qa) ** -0.469 * SLOPE ** 0.159 * q / da;
/** Travel time at flow ratio r over travel time at mean flow. */
export function factor(r, qaCfs, daSqmi) {
  const qa = qaCfs * CFS, da = daSqmi * SQMI;
  return vp(qa, qa, da) / vp(r * qa, qa, da);
}

// The Eastern calendar day of an instant, daylight time included (en-CA formats as YYYY-MM-DD).
const ET_DAY = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" });
const etDay = (iso) => ET_DAY.format(new Date(iso));
/** True once a fetch is over an hour old or from an earlier Eastern day: a tab left open fetches again. */
export const isStale = (fc, now = Date.now()) =>
  now - fc.fetchedAt > 3600e3 || etDay(new Date(fc.fetchedAt).toISOString()) !== etDay(new Date(now).toISOString());
const addDays = (iso, n) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * 864e5).toISOString().slice(0, 10);
const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
const last24 = (pts, t) => pts.filter((p) => Date.parse(t) - Date.parse(p.t) < 24 * 3600e3);
export const USGS_IV = "https://waterservices.usgs.gov/nwis/iv/";

/** Map site -> {cfs, at, today}: the mean of the last 24 h of USGS discharge, from an /iv JSON response. */
export function observedCfs(iv) {
  const out = new Map();
  for (const ts of iv.value.timeSeries) {
    const pts = (ts.values[0]?.value ?? []).map((v) => ({ t: v.dateTime, v: Number(v.value) })).filter((p) => Number.isFinite(p.v) && p.v >= 0);
    if (!pts.length) continue;
    const at = pts.at(-1).t;
    out.set(ts.sourceInfo.siteCode[0].value, { cfs: mean(last24(pts, at).map((p) => p.v)), at, today: etDay(at) });
  }
  return out;
}

/** One gauge's NWS forecast as multipliers on today's flow, one per day after `today`; [] with no forecast or no NWS flow. */
export function nwsChange(stageflow, today) {
  const pts = (s) => (s?.data ?? []).filter((p) => Number.isFinite(p.secondary) && p.secondary > 0).map((p) => ({ t: p.validTime, v: p.secondary }));
  const obs = pts(stageflow.observed), fc = pts(stageflow.forecast);
  if (!obs.length || !fc.length) return [];
  const now = mean(last24(obs, obs.at(-1).t).map((p) => p.v));
  const byDay = new Map();
  for (const p of fc) if (etDay(p.t) > today) byDay.set(etDay(p.t), [...(byDay.get(etDay(p.t)) ?? []), p.v]);
  // One multiplier per day from tomorrow to the last forecast day; a day with no forecast point holds the day before.
  const out = [];
  const last = [...byDay.keys()].sort().at(-1);
  for (let d = addDays(today, 1), m = 1; last && d <= last; d = addDays(d, 1)) {
    if (byDay.has(d)) m = mean(byDay.get(d)) / now;
    out.push(m);
  }
  return out;
}

/**
 * Today's flow and the forecast for every gauge. gauges: [{site}]. Returns {today, fetchedAt, at, issued, withForecast,
 * bySite: Map site -> {cfs: [day 0, day 1, ...]}}. Throws, naming the source, when either cannot be read or a
 * gauge reported no discharge in the last 24 hours, or a source takes longer than timeoutMs.
 */
export async function fetchForecast(gauges, fetchImpl = fetch, timeoutMs = 20e3) {
  const json = async (url, who) => {
    let r;
    try {
      r = await fetchImpl(url, { signal: AbortSignal.timeout(timeoutMs) }); // app.js queues picks behind this, so it must end
    } catch (err) {
      throw new Error(`could not reach ${who} (${err.message})`);
    }
    if (!r.ok) throw new Error(`${who} answered ${r.status}`);
    try {
      return await r.json();
    } catch {
      throw new Error(`${who} sent a response that is not JSON`);
    }
  };
  const sites = gauges.map((g) => g.site);
  const [iv, ...flows] = await Promise.all([
    json(`${USGS_IV}?format=json&sites=${sites.join(",")}&parameterCd=00060&period=P1D`, "USGS"),
    ...sites.map((s) => {
      if (!NWS_LID[s]) throw new Error(`no NWS gauge for USGS ${s}`);
      return json(`${NWPS}/gauges/${NWS_LID[s]}/stageflow`, `the NWS (${NWS_LID[s]})`);
    }),
  ]);
  const obs = observedCfs(iv);
  const missing = sites.filter((s) => !obs.has(s));
  if (missing.length) throw new Error(`USGS reported no discharge in the last day at ${missing.join(", ")}`);
  const today = sites.map((s) => obs.get(s).today).sort().at(-1);
  const bySite = new Map(sites.map((s, i) => [s, { cfs: [obs.get(s).cfs, ...nwsChange(flows[i], today).map((m) => obs.get(s).cfs * m)] }]));
  return {
    today,
    fetchedAt: Date.now(),
    at: sites.map((s) => obs.get(s).at).sort().at(-1),
    issued: flows.map((f) => f.forecast?.issuedTime).filter(Boolean).sort().at(-1) ?? null,
    withForecast: [...bySite.values()].filter((x) => x.cfs.length > 1).length,
    bySite,
  };
}

/** Readings for every gauge, from `today`, all the same length. gauges: [{site, qa_cfs, da_sqmi}]. */
export function forecastReadings(gauges, fc) {
  const n = Math.max(...[...fc.bySite.values()].map((s) => s.cfs.length));
  return gauges.flatMap((g) => {
    const s = fc.bySite.get(g.site).cfs;
    return Array.from({ length: n }, (_, i) => {
      const cfs = s[Math.min(i, s.length - 1)];
      const ratio = cfs / g.qa_cfs;
      const date = addDays(fc.today, i);
      return { site: g.site, id: `${g.site}:${date}:nwps`, date, cfs, ratio, factor: factor(ratio, g.qa_cfs, g.da_sqmi), filled: i >= s.length };
    });
  });
}

export const WRITE_READINGS = `UNWIND $rows AS x
MATCH (g:Gauge {site: x.site})
CREATE (g)-[:READ]->(:Reading {id: x.id, date: x.date, cfs: x.cfs, ratio: x.ratio, factor: x.factor, filled: x.filled, source: 'nwps'})`;
export const CLEAR_READINGS = `MATCH (r:Reading {source: 'nwps'}) DETACH DELETE r`;

export async function writeForecast(db, gauges, fc) {
  await db.query(CLEAR_READINGS);
  await db.query(WRITE_READINGS, { rows: forecastReadings(gauges, fc) });
}
export const clearForecast = (db) => db.query(CLEAR_READINGS);

// The gauges on the map (app.js imports this module only once "Hours at" picks a flow, so a plain load stays offline-sized).
export const GAUGES = `MATCH (g:Gauge) RETURN g.site AS site, g.name AS name, g.lat AS lat, g.lon AS lon, g.qa_cfs AS qa_cfs, g.da_sqmi AS da_sqmi ORDER BY g.ix`;
export const GAUGE_CFS = `MATCH (g:Gauge)-[:READ]->(r:Reading {date: $date}) RETURN g.site AS site, r.cfs AS cfs`;
export const gaugeList = async (db) => (await db.query(GAUGES)).rows;
/** Map site -> the cfs a stored reading gives for date. */
export const gaugeCfs = async (db, date) => new Map((await db.query(GAUGE_CFS, { date })).rows.map((x) => [x.site, x.cfs]));
