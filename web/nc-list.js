// The statewide call list (web/nc.html): the main page's call_list_one, unchanged, plus the row where the
// water leaves North Carolina. No DOM here, so tests/web/nc.test.mjs runs it in Node.
import { callListOne, pinOffset } from "./calllist.js";

// Outfall.placed (tools/nc_build.py) to the line the page shows under the start. NLDI is the main page's source.
export const PLACED = {
  nldi: null,
  feature: "Placed from the permit's outfall coordinates (EPA ICIS-NPDES).",
  feature_unchecked: "Placed from the permit's outfall coordinates, which could not be checked against the facility's address; may be more than 1 km off.",
  facility: "Placed from the facility's address, not the pipe; up to 1 km off.",
};

/** Rows in river-km order; a buyer keeps its seller's km and follows it. */
export const inRiverOrder = (rows) => [...rows].sort((a, b) => a.riverKm - b.riverKm || a.salesDeep - b.salesDeep);

/**
 * start: an outfall id, or a pin {seg, comid}. queries: graph.json's own queries (start_seg, state_line).
 * rivers: riverSegments(rivers.geojson). Returns callListOne's result with rows in river-km order, and
 * stateLine {seg, river, state, river_km} for the last place the water leaves NC, or null.
 */
export async function ncList(db, queries, start, rivers) {
  const list = await callListOne(db, start, { rivers });
  let seg, km;
  if (typeof start === "string") ({ seg, km } = (await db.query(queries.start_seg, { start_id: start })).rows[0]);
  else [seg, km] = [start.seg, pinOffset(rivers.get(start.seg), start.comid).km];
  const [line] = (await db.query(queries.state_line, { seg_id: seg, km })).rows;
  return { ...list, rows: inRiverOrder(list.rows), stateLine: line ?? null };
}

/**
 * A two_rivers row's feeds grouped by basin, in the statement's order: [{basin, leaves, own, sellers}], where own
 * is true when the system draws from that basin itself and sellers are the systems it buys that water from.
 */
export function sourcesByBasin(feeds) {
  const out = new Map();
  for (const f of feeds) {
    const key = `${f.basin}\u0000${f.leaves ?? ""}`;
    if (!out.has(key)) out.set(key, { basin: f.basin, leaves: f.leaves ?? null, own: false, sellers: [] });
    const r = out.get(key);
    if (f.seller == null) r.own = true;
    else if (!r.sellers.includes(f.seller)) r.sellers.push(f.seller);
  }
  return [...out.values()];
}

/** One basin's line in the two-rivers table: "Neuse basin: draws from it; buys water from A and B". */
export function sourceText(s) {
  const parts = [];
  if (s.own) parts.push("draws from it");
  if (s.sellers.length) parts.push(`buys water from ${s.sellers.length > 1 ? `${s.sellers.slice(0, -1).join(", ")} and ${s.sellers.at(-1)}` : s.sellers[0]}`);
  return `${s.basin} basin${s.leaves ? `, which leaves for ${s.leaves}` : ""}: ${parts.join("; ")}`;
}

export const stateLineText = (s, km) =>
  `${s.river ?? "This stream"} leaves North Carolina for ${s.state} at about river km ${km}. Water systems past the state line are not in this list.`;
