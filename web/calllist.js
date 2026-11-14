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

export async function reachCheck(db, startId, pwsid, includeEmergency = false) {
  const found = await fetchRows(db, "reach_check", { start_id: startId, pwsid, include_emergency: includeEmergency });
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
