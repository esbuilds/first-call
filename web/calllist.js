// Port of pipeline/queries.py post-processing, 1:1. Same Cypher (db.queries = agent/queries.json).
export const EMPTY_MESSAGE = "No drinking-water intakes downstream of this point";
// Spec section 6: hours skip reaches with no NHDPlus velocity, and calls Asheboro's 4.9 km of such
// lake reaches a "slight" underestimate. A path with more than this many km without velocity (a
// reservoir such as Jordan Lake) gets an "at least" warning instead of a plain clock.
export const MISSING_KM_WARN = 5.0;
const MILES = 1609.344;

// Python's format spec rounds half to even; Number.toFixed rounds exact ties up.
export function toFixedEven(x, d) {
  const p = x * 2 ** (d + 1); // exact: a power-of-two scale
  if (Number.isInteger(p) && Math.abs(p) % 2 === 1) { // x is exactly halfway between two d-digit decimals
    const lo = Math.floor(x * 10 ** d);
    return ((lo % 2 === 0 ? lo : lo + 1) / 10 ** d).toFixed(d);
  }
  return x.toFixed(d);
}

function clock(r) {
  if (r.tidal) {
    return ["refused", null, `tidal reach from km ${toFixedEven(r.tidal_from_km, 1)}: NHDPlus has no travel time there`];
  }
  const lake = r.missing_km > MISSING_KM_WARN;
  if (!(r.pool || lake)) return ["ok", r.hours, null];
  const why = [];
  if (r.pool) why.push("lock pools slow the river and NHDPlus velocity ignores them");
  if (lake) why.push(`${toFixedEven(r.missing_km, 1)} km of lake or reservoir have no NHDPlus velocity`);
  return ["warning", r.hours, `at least ${toFixedEven(r.hours, 0)} hours at mean annual flow; ` + why.join(", and ")];
}

function riverRow(r, startId) {
  const [clk, hours, reason] = clock(r);
  return { pwsid: r.pwsid, name: r.name, kind: "intake", via: null, salesDeep: 0,
    riverKm: r.river_km, hours, clock: clk, reason, people: r.people,
    path: [startId, ...r.segs, r.intake, r.pwsid] };
}

const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
function cmpList(a, b) { // Python list ordering: element-wise, shorter prefix first
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const c = cmp(a[i], b[i]);
    if (c) return c;
  }
  return a.length - b.length;
}

const fetchRows = async (db, name, params) => (await db.query(db.queries[name], params)).rows;

/** rivers.geojson feature properties by segment id: {id, name, comids, km, hours}. */
export function riverSegments(rivers) {
  return new Map(rivers.features.map((f) => [f.properties.id, f.properties]));
}

/** km and hours from reach comid through the end of seg (hours skip reaches with none, whose km sum to missing_km). */
export function pinOffset(seg, comid) {
  const i = seg.comids.indexOf(comid);
  if (i < 0) throw new Error(`comid ${comid} is not in segment ${seg.id}`);
  let km = 0, hours = 0, missing = false, missingKm = 0;
  for (let k = i; k < seg.comids.length; k++) {
    km += seg.km[k];
    if (seg.hours[k] == null) {
      missing = true;
      missingKm += seg.km[k];
    } else hours += seg.hours[k];
  }
  return { km, hours, velocity_missing: missing, missing_km: missingKm };
}

// [start id for paths, call_list_river rows] for an outfall id or a pin {seg, comid}.
async function riverPaths(db, start, rivers) {
  if (typeof start === "string") return [start, await fetchRows(db, "call_list_river", { start_id: start })];
  if ("km" in start) {
    const { seg, ...off } = start;
    return [`intake:${seg}`, await fetchRows(db, "call_list_river_seg", { seg_id: seg, ...off })];
  }
  if (!rivers) throw new Error("a pin start needs opts.rivers (riverSegments of rivers.geojson)");
  const off = pinOffset(rivers.get(start.seg), start.comid);
  return [`pin:${start.comid}`, await fetchRows(db, "call_list_river_seg", { seg_id: start.seg, ...off })];
}

/**
 * start: an outfall id, or a pin {seg, comid} (then opts.rivers is riverSegments(rivers.geojson)),
 * or {seg, km, hours, velocity_missing, missing_km} from intake_start. opts.exclude: a pwsid left
 * off the river rows (the utility whose intake is the start), so its own buyers appear only
 * through another seller.
 */
export async function callList(db, start, { includeEmergency = false, rivers = null, exclude = null } = {}) {
  const [startId, paths] = await riverPaths(db, start, rivers);
  paths.sort((a, b) => cmp(a.river_km, b.river_km) || cmp(a.pwsid, b.pwsid) || cmp(a.intake, b.intake) || cmpList(a.segs, b.segs));
  const rows = [];
  const river = new Set();
  for (const r of paths) {
    if (!river.has(r.pwsid) && r.pwsid !== exclude) {
      river.add(r.pwsid);
      rows.push(riverRow(r, startId));
    }
  }

  const sellersOf = new Map();
  if (rows.length) {
    const sales = await fetchRows(db, "call_list_buyers", { sellers: [...river].sort(), include_emergency: includeEmergency });
    const buyers = new Map();
    for (const s of sales) {
      if (!buyers.has(s.seller)) buyers.set(s.seller, []);
      buyers.get(s.seller).push(s);
      sellersOf.set(s.pwsid, s.sellers);
    }
    const seen = new Set([...river, ...(exclude ? [exclude] : [])]);
    for (const depth of [1, 2, 3]) {
      for (const parent of rows.filter((r) => r.salesDeep === depth - 1)) {
        for (const b of [...(buyers.get(parent.pwsid) ?? [])].sort((x, y) => cmp(x.pwsid, y.pwsid))) {
          if (seen.has(b.pwsid)) continue;
          seen.add(b.pwsid);
          rows.push({ ...parent, pwsid: b.pwsid, name: b.name, kind: "buyer", via: parent.pwsid,
            salesDeep: depth, people: b.people, path: [...parent.path, b.pwsid] });
        }
      }
    }
  }

  // own_source, looked up apart from call_list_one so the parity tests compare two derivations of its column
  const own = rows.length ? new Map((await fetchRows(db, "utility_sources", { pwsids: rows.map((r) => r.pwsid) })).map((r) => [r.pwsid, r.own_source])) : new Map();
  for (const r of rows) r.ownSource = own.get(r.pwsid) ?? null;
  const conservative = rows.filter((r) => r.kind === "intake" || sellersOf.get(r.pwsid).every((s) => river.has(s)));
  const sum = (rs) => rs.reduce((n, r) => n + (r.people ?? 0), 0);
  return {
    rows,
    systems: rows.length,
    people: sum(rows),
    systemsConservative: conservative.length,
    peopleConservative: sum(conservative),
    emptyMessage: rows.length ? null : EMPTY_MESSAGE,
  };
}

/**
 * The page's call list in one statement: call_list_one for an outfall id, call_list_one_seg for a pin
 * {seg, comid}, then the SDWIS phones for the rows. Same rows, in the same order, as callList (the
 * parity tests hold it to that); the Cypher drawer shows the statement that ran.
 */
// maxSales caps the sales hops (0 to 3): 3 is the full list, 0 the river systems alone ("River only").
// cut (sales as "buyer>seller") runs call_list_cut(_seg) instead: the same list with no chain through those sales.
export async function callListOne(db, start, { includeEmergency = false, rivers = null, maxSales = 3, cut = null } = {}) {
  let rows;
  const [name, more] = cut ? ["call_list_cut", { cut }] : ["call_list_one", {}];
  if (typeof start === "string") {
    rows = await fetchRows(db, name, { start_id: start, include_emergency: includeEmergency, max_sales: maxSales, ...more });
  } else {
    if (!rivers) throw new Error("a pin start needs opts.rivers (riverSegments of rivers.geojson)");
    const startId = `pin:${start.comid}`;
    const off = pinOffset(rivers.get(start.seg), start.comid);
    rows = await fetchRows(db, `${name}_seg`, { start_id: startId, seg_id: start.seg, include_emergency: includeEmergency, max_sales: maxSales, ...off, ...more });
  }
  return finishList(db, rows);
}

/**
 * The flow clock (clock_at, clock_at_seg): hours to each intake operator at the flows the gauges recorded
 * from date (YYYY-MM-DD), stepped day by day; a date past the last reading holds that reading. Map of
 * pwsid -> {hours (mean flow), hoursAt (null where a timed segment has no gauge), gauges (names crossed)}.
 */
export async function clockAt(db, start, date, { rivers = null } = {}) {
  let rows;
  if (typeof start === "string") {
    rows = await fetchRows(db, "clock_at", { start_id: start, date });
  } else {
    if (!rivers) throw new Error("a pin start needs opts.rivers (riverSegments of rivers.geojson)");
    const off = pinOffset(rivers.get(start.seg), start.comid);
    rows = await fetchRows(db, "clock_at_seg", { seg_id: start.seg, km: off.km, hours: off.hours, date });
  }
  return new Map(rows.map((r) => [r.pwsid, { hours: r.hours, hoursAt: r.hours_at, gauges: r.gauges }]));
}

/** Storm mode's cap: call_list_many refuses more sources than this (the page takes major outfalls only). */
export const STORM_MAX = 100;

/**
 * Storm mode: the call list from many outfalls at once (call_list_many). The same shape as callListOne,
 * and each row also carries source (the outfall its nearest path starts at) and sources (how many of
 * the ids reach its river system). With one id the rows are callListOne's.
 */
export async function callListMany(db, ids, { includeEmergency = false, maxSales = 3 } = {}) {
  if (!ids.length || ids.length > STORM_MAX) throw new Error(`storm mode takes 1 to ${STORM_MAX} outfalls, not ${ids.length}`);
  return finishList(db, await fetchRows(db, "call_list_many", { ids, include_emergency: includeEmergency, max_sales: maxSales }));
}

/**
 * What each buyer row of a call list rests on (rests_on): Map pwsid -> {restsOn, chains, sellers, intakes}.
 * restsOn lists the sale records ("buyer>seller") on every chain that reaches the row, so taking any one
 * away takes the row off the list; empty means chains that share no sale. carried counts, per sale, the
 * rows that rest on it. Nothing here sorts sales: the page shows one row's records at a time.
 */
export async function restsOn(db, cl, includeEmergency = false) {
  const river = cl.rows.filter((r) => r.kind === "intake").map((r) => r.pwsid);
  const rows = await fetchRows(db, "rests_on", { river, include_emergency: includeEmergency });
  const byRow = new Map(rows.map((r) => [r.pwsid, { restsOn: r.rests_on, chains: r.chains, sellers: r.sellers, intakes: r.intakes }]));
  const carried = new Map();
  for (const r of rows) for (const s of r.rests_on) carried.set(s, (carried.get(s) ?? 0) + 1);
  return { byRow, carried, resting: rows.filter((r) => r.rests_on.length).length, buyers: rows.length };
}

/**
 * Every sale record between two systems on the list ("buyer>seller"), buyer rows in call-list order, each
 * buyer's sellers as rests_on gives them (permanent only unless emergency links are on). Never sorted.
 */
export function salesOnList(cl, rests) {
  const on = new Set(cl.rows.map((r) => r.pwsid));
  return cl.rows.filter((r) => r.kind === "buyer")
    .flatMap((r) => (rests.byRow.get(r.pwsid)?.sellers ?? []).filter((s) => on.has(s.pwsid)).map((s) => `${r.pwsid}>${s.pwsid}`));
}

/**
 * Take each sale record away in turn: call_list_cut once per record, against cl (the same start's full list).
 * Returns {sale, systems, people} per record in the order given, systems and people being what leaves the
 * list; onEach(result, i) is awaited after each rerun (the page paints a tick there, or throws to stop).
 */
export async function strikeAll(db, start, cl, sales, { includeEmergency = false, rivers = null, maxSales = 3, onEach = null } = {}) {
  const out = [];
  for (const sale of sales) {
    const t = await callListOne(db, start, { includeEmergency, rivers, maxSales, cut: [sale] });
    out.push({ sale, systems: cl.systems - t.systems, people: cl.people - t.people });
    if (onEach) await onEach(out.at(-1), out.length - 1);
  }
  return out;
}

// The one-statement rows, with clocks, phones and totals, as the page shows them.
async function finishList(db, rows) {
  const phones = await utilityPhones(db, [...new Set(rows.map((r) => r.pwsid))]);
  const out = rows.map((r) => {
    const [clk, hours, reason] = clock(r);
    const ph = phones.get(r.pwsid) ?? { phone: null, phoneExt: null };
    return { pwsid: r.pwsid, name: r.name, kind: r.kind, via: r.via, salesDeep: r.sales_deep,
      riverKm: r.river_km, hours, clock: clk, reason, people: r.people, path: r.path,
      phone: ph.phone, phoneExt: ph.phoneExt, ownSource: r.own_source ?? null, ...("source" in r && { source: r.source, sources: r.sources }) };
  });
  const sum = (rs) => rs.reduce((n, r) => n + (r.people ?? 0), 0);
  const conservative = out.filter((_, i) => rows[i].conservative);
  return {
    rows: out,
    systems: out.length,
    people: sum(out),
    systemsConservative: conservative.length,
    peopleConservative: sum(conservative),
    emptyMessage: out.length ? null : EMPTY_MESSAGE,
  };
}

/** SDWIS administrative contact for each pwsid: Map pwsid -> {phone, phoneExt}. */
export async function utilityPhones(db, pwsids) {
  if (!pwsids.length) return new Map();
  const rows = await fetchRows(db, "utility_phones", { pwsids });
  return new Map(rows.map((r) => [r.pwsid, { phone: r.phone, phoneExt: r.phone_ext }]));
}

// J5: words that say what kind of system a name is, not which one. The name check's floor ignores them.
const KIND = new Set(["city", "town", "village", "county", "co", "of", "the", "water", "system", "systems", "utilities", "utility",
  "authority", "district", "department", "dept", "works", "public", "commission", "pwc", "inc"]);
const nameWords = (s) => s.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
/**
 * J5's similarity floor: every word of text that says which system (not what kind) is a word of name, or
 * the start of one (4+ letters). "oak iland" does not cover WHITE OAK PLANTATION; "City of Raleigh" and
 * "Raleigh water" cover RALEIGH, CITY OF. Text of kind words only covers nothing.
 */
export function nameCovers(text, name) {
  const have = nameWords(name), want = nameWords(text).filter((w) => !KIND.has(w));
  return want.length > 0 && want.every((w) => have.some((h) => h === w || (w.length >= 4 && h.startsWith(w))));
}

/**
 * Text Relate's full-text parser takes as plain words: lower case (so AND, OR and NOT are words, not
 * operators) and every character but letters, digits and apostrophes made a space. Parentheses, " - ", + ! ^
 * : / " and brackets each make the parser reject the query, which hid 27 utility names from Check a system.
 */
export const ftText = (text) => String(text).toLowerCase().replace(/[^a-z0-9' ]+/g, " ").replace(/\s+/g, " ").trim();

/**
 * The utility free text points at, or null: a PWSID itself (8 out-of-state systems have no other name), else
 * the best utility_name_ft hit from find_start that passes nameCovers.
 */
export async function findUtility(db, text) {
  const id = String(text).trim().toUpperCase();
  if (/^[A-Z]{2}\d{7}$/.test(id)) {
    const [u] = await fetchRows(db, "utility_by_pwsid", { pwsid: id });
    return u ? { pwsid: id, name: u.name } : null;
  }
  const q = ftText(text);
  if (!q) return null;
  let hits;
  try {
    hits = await fetchRows(db, "find_start", { text: q });
  } catch {
    return null; // a full-text query can reject odd input; the page then says no system matched
  }
  // The full-text index matches any one word ("oak" in WHITE OAK PLANTATION), so a hit counts only past the floor.
  const best = hits.filter((h) => h.kind === "utility" && nameCovers(text, h.name)).sort((a, b) => b.score - a.score || cmp(a.id, b.id))[0];
  return best ? { pwsid: best.id, name: best.name } : null;
}

// Edits between two strings, a swap of neighbours counting as one (optimal string alignment).
function edits(a, b) {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      const c = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
  }
  return d[a.length][b.length];
}
/**
 * F10: the names closest in spelling to text that matched nothing ("Sanfrod" -> SANFORD, CITY OF), from the
 * utilities the page already has. Compared with the name before its comma and each word of 4+ letters; up
 * to 2 edits (1 for short text). Only the closest distance is kept, at most 3, in file order: not a ranking.
 */
export function nearNames(utilities, text) {
  const norm = (s) => s.toLowerCase().replace(/[^a-z0-9 ]/g, "").replace(/\s+/g, " ").trim();
  const t = norm(text);
  if (t.length < 3 || nameWords(text).every((w) => KIND.has(w))) return []; // "water" alone names no system
  const max = t.length <= 4 ? 1 : 2;
  const scored = utilities.filter((u) => u.name && u.name !== u.pwsid).map((u) => {
    const head = norm(u.name.split(",")[0]);
    return [Math.min(edits(t, head), ...head.split(" ").filter((w) => w.length >= 4).map((w) => edits(t, w))), u];
  }).filter(([d]) => d <= max);
  const best = Math.min(...scored.map(([d]) => d));
  return scored.filter(([d]) => d === best).slice(0, 3).map(([, u]) => ({ pwsid: u.pwsid, name: u.name }));
}

// ROWPATH: a row's path as a graph pattern, read off row.path ([start, ...segs, intake, ...sales]); no engine call.
// start is the start node's label ("Outfall ASHEBORO WWTP"), or null for a pin, whose path begins at its Seg.
// The {n} is the FLOWS_TO hops of the statement's own shortest path: segs minus one.
export function rowPattern(path, salesDeep, start, name = (p) => p) {
  const sales = path.slice(-(salesDeep + 1)); // river system first, then each buyer down to this one
  const intake = path.at(-(salesDeep + 2));
  const hops = path.length - salesDeep - 4;
  return (start ? `(${start})-[:DISCHARGES_TO]->(:Seg)` : "(Pin :Seg)")
    + (hops > 0 ? `-[:FLOWS_TO]->{${hops}}(:Seg)` : "")
    + `<-[:DRAWS_FROM]-(Intake ${intake.split("-").at(-1)})<-[:OPERATES]-(${name(sales[0])})`
    + sales.slice(1).map((p) => `<-[:BUYS_FROM]-(${name(p)})`).join("");
}

// reach_check_row is the path the call list shows for that row: the page's proof and the agent's.
export async function reachCheck(db, startId, pwsid, includeEmergency = false, template = "reach_check_row") {
  const found = await fetchRows(db, template, { start_id: startId, pwsid, include_emergency: includeEmergency });
  if (!found.length) return null;
  const r = found[0];
  const row = riverRow(r, startId);
  const sales = r.sales; // river utility first, then each buyer down to pwsid
  Object.assign(row, { pwsid: sales.at(-1), kind: sales.length === 1 ? "intake" : "buyer",
    via: sales.length > 1 ? sales.at(-2) : null, salesDeep: sales.length - 1,
    path: [...row.path, ...sales.slice(1)] });
  if (sales.length > 1) {
    const [u] = await fetchRows(db, "utility_by_pwsid", { pwsid });
    Object.assign(row, { name: u.name, people: u.people });
  }
  return row;
}

/**
 * Every permitted, non-stormwater outfall upstream of utility pwsid (upstream_of), nearest first, as the
 * query returns them. Each row's river_km is the km that outfall's call list shows for this utility.
 * No rows means none of its sources is in this graph.
 */
export async function upstreamOf(db, pwsid, includeEmergency = false) {
  return fetchRows(db, "upstream_of", { pwsid, include_emergency: includeEmergency });
}

/**
 * upstream_of's two counts without its paths (upstream_count, about 25 ms where upstream_of takes over a
 * second): {outfalls, major}, equal to the length and the major rows of upstreamOf for the same pwsid.
 */
export async function upstreamCount(db, pwsid, includeEmergency = false) {
  const [r] = await fetchRows(db, "upstream_count", { pwsid, include_emergency: includeEmergency });
  return { outfalls: Number(r.outfalls ?? 0), major: Number(r.major ?? 0) };
}

/** One outfall's row of web/data/sweep.json, run in this db: call_list_one counted as pipeline/sweep.py counts it. */
export async function sweepRow(db, id) {
  const rows = await fetchRows(db, "call_list_one", { start_id: id, include_emergency: false, max_sales: 3 });
  const sum = (rs) => rs.reduce((n, r) => n + (r.people ?? 0), 0);
  const river = rows.filter((r) => r.kind === "intake"), buyers = rows.filter((r) => r.kind === "buyer");
  return { id, river: river.length, river_people: sum(river), buyers: buyers.length, buyer_people: sum(buyers) };
}

/**
 * The basin sweep in one statement (sweep_all, pipeline/sweep.py's counts): one row per outfall that
 * reaches an intake, {id, river, river_people, buyers, buyer_people}, sorted by id. An outfall with no
 * row reaches nothing and counts as zero. The same numbers as sweepRow run over every outfall.
 */
export async function sweepAll(db) {
  return (await fetchRows(db, "sweep_all", {})).map((r) => ({ id: r.id, river: Number(r.river), river_people: Number(r.river_people),
    buyers: Number(r.buyers), buyer_people: Number(r.buyer_people) }));
}

export async function radiusContrast(db, startId, miles = 50) {
  const inside = new Set((await fetchRows(db, "radius_contrast", { start_id: startId, radius_m: miles * MILES })).map((r) => r.intake));
  const reached = await fetchRows(db, "call_list_river", { start_id: startId });
  return {
    radiusMiles: miles,
    intakesInRadius: inside.size,
    downstreamInRadius: new Set(reached.map((r) => r.intake).filter((i) => inside.has(i))).size,
    riverSystems: new Set(reached.map((r) => r.pwsid)).size,
    riverSystemsInRadius: new Set(reached.filter((r) => inside.has(r.intake)).map((r) => r.pwsid)).size,
  };
}

/**
 * Trace it back, one step (trace_candidates, trace_next). within: the tap's intake reaches; found / clear: reach
 * ids whose river sample came back found / not found. Returns {reaches: [{seg, name, km, outfalls}] by river
 * km (null with candidates false: trace_next alone, as the autoplay runs it), n: permitted outfalls still
 * consistent with these samples, next: {sample, name, km, gauge, gauge_name, above, rest, n, tie, tie_name}
 * or null when every candidate sits on one reach, ms: {candidates, next}}.
 */
export async function traceStep(db, within, found = [], clear = [], { candidates = true } = {}) {
  const p = { within, found, clear };
  const x = await db.query(db.queries.trace_next, p);
  const c = candidates || !x.rows.length ? await db.query(db.queries.trace_candidates, p) : null;
  const reaches = c?.rows ?? null;
  return { reaches, n: x.rows[0]?.n ?? reaches.reduce((a, r) => a + r.outfalls.length, 0), next: x.rows[0] ?? null,
    ms: { candidates: c?.ms ?? null, next: x.ms } };
}

/** The reaches below one outfall's reach (trace_down): the autoplay answers a sample found when it is one. */
export async function traceDown(db, outfallId) {
  return new Set((await fetchRows(db, "trace_down", { start_id: outfallId }))[0]?.down ?? []);
}
