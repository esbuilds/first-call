// The 29 statements of the parity table: the page's queries with the parameters the page passes for Asheboro
// (the scout's list, moonshot-2026-12-03/scout-neo4j/compare.mjs). river and seg0 come from call_list_one on db.
import { EDIT_EXAMPLES } from "../../web/db.js";

export async function parityCases(db, queries, ids) {
  const base = { start_id: ids.asheboro, include_emergency: false, max_sales: 3 };
  const one = (await db.query(queries.call_list_one, base)).rows;
  const river = one.filter((r) => r.kind === "intake").map((r) => r.pwsid).sort();
  const seg0 = one[0].path[1];
  return [
    ["call_list_one", queries.call_list_one, base],
    ["call_list_river", queries.call_list_river, { start_id: ids.asheboro }],
    ["call_list_buyers", queries.call_list_buyers, { sellers: river, include_emergency: false }],
    ["rests_on", queries.rests_on, { river, include_emergency: false }],
    ["call_list_cut", queries.call_list_cut, { ...base, cut: [ids.strike] }],
    ["call_list_one_seg", queries.call_list_one_seg, { ...base, seg_id: seg0, km: 1.5, hours: 0.5, velocity_missing: false, missing_km: 0 }],
    ["call_list_many", queries.call_list_many, { ids: [ids.asheboro], include_emergency: false, max_sales: 3 }],
    ["reach_check_row (Raleigh)", queries.reach_check_row, { ...base, pwsid: ids.raleigh }],
    ["reach_check_row (Oak Island)", queries.reach_check_row, { ...base, pwsid: ids.oak_island }],
    ["upstream_of (Sanford)", queries.upstream_of, { pwsid: ids.sanford, include_emergency: false }],
    ["upstream_count (Sanford)", queries.upstream_count, { pwsid: ids.sanford, include_emergency: false }],
    ["clock_at", queries.clock_at, { start_id: ids.asheboro, date: ids.date }],
    ["radius_contrast", queries.radius_contrast, { start_id: ids.asheboro, radius_m: 80467.2 }],
    ["stranded_buyers", queries.stranded_buyers, { closed: [ids.sanford], use_flags: false }],
    ["trace_down", queries.trace_down, { start_id: ids.asheboro }],
    ["trace_candidates", queries.trace_candidates, { within: [seg0], found: [seg0], clear: [] }],
    ["trace_next", queries.trace_next, { within: [seg0], found: [seg0], clear: [] }],
    ["watch_starts", queries.watch_starts, { pwsid: ids.sanford, include_emergency: false, starts: [{ n: 1, seg: seg0, km: 1.0, hours: 0.2, missing_km: 0 }] }],
    ["intake_start", queries.intake_start, { pwsid: ids.sanford }],
    ["outfall_picker", queries.outfall_picker, {}],
    ["terminated_permits", queries.terminated_permits, {}],
    ["utility_phones", queries.utility_phones, { pwsids: river }],
    ["find_start", queries.find_start, { text: "asheboro" }],
    ["notice_named", "MATCH (:Notice {id: $id})-[:NAMED]->(u:Utility) RETURN u.pwsid AS pwsid ORDER BY pwsid", { id: ids.notice }],
    ["edit.sales", EDIT_EXAMPLES.sales, {}],
    ["edit.brunswick", EDIT_EXAMPLES.brunswick, {}],
    ["edit.labels", EDIT_EXAMPLES.labels, {}],
    ["sweep_all", queries.sweep_all, {}],
    ["call_zones", queries.call_zones, {}],
  ];
}

/** Rows in a form two engines can be compared on: integers as numbers, floats to 9 digits, keys sorted. */
export function canon(rows) {
  const norm = (v) => {
    if (v === null || v === undefined) return null;
    if (typeof v === "bigint") return Number(v);
    if (typeof v === "number") return Number.isInteger(v) ? v : Number(v.toPrecision(9));
    if (Array.isArray(v)) return v.map(norm);
    if (typeof v === "object") {
      if (typeof v.toNumber === "function") return v.toNumber();
      return Object.fromEntries(Object.keys(v).sort().map((k) => [k, norm(v[k])]));
    }
    return v;
  };
  return JSON.stringify(rows.map(norm));
}
