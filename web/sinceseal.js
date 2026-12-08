// Since the seal: DEQ overflow reports that started after the seal date, each checked against the sealed graph.
// data/seal.json holds what was sealed (eval/lists/SEAL.md, stamped with OpenTimestamps, names that file's
// SHA-256): the hashes of graph.json and the call_list_one and call_list_one_seg statements, the relate-wasm
// version, and one list_sha256 per outfall (call_list_one) and per reach (reachList below). Nothing is computed
// unless every one of those inputs matches what the page loaded. Runs in the page, in Node (tools/since_seal.mjs)
// and in the seal itself (tools/seal.mjs), so a reach's list is computed one way everywhere. It does no fetching.
import { callListOne } from "./calllist.js";

const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
/** SHA-256 of bytes or a string, as hex. */
export const sha256 = async (data) => hex(await crypto.subtle.digest("SHA-256", typeof data === "string" ? new TextEncoder().encode(data) : data));

/** A list's hash: its PWSIDs sorted, one per line, with a trailing newline. */
export const listSha256 = (rows) => sha256(rows.map((r) => r.pwsid).sort().join("\n") + "\n");

/** A reach's sealed list: call_list_one_seg from the reach's upstream end (its first NHDPlus reach). */
export const reachList = (db, rivers, seg) => callListOne(db, { seg, comid: rivers.get(seg).comids[0] }, { rivers });

/** The YYYY-MM-DD of a time in Eastern time, the day DEQ's reports are dated in. */
export const etDay = (ms) => new Date(ms).toLocaleDateString("en-CA", { timeZone: "America/New_York" });

/** Each sealed input beside what the page loaded: [{name, sealed, now, match}]. */
export async function sealInputs(db, seal, { graphBytes, wasmVersion }) {
  const now = {
    graph_sha256: await sha256(graphBytes),
    call_list_one_sha256: await sha256(db.queries.call_list_one),
    call_list_one_seg_sha256: await sha256(db.queries.call_list_one_seg),
    relate_wasm: wasmVersion,
  };
  return Object.entries(now).map(([name, v]) => ({ name, sealed: seal[name] ?? null, now: v, match: seal[name] === v }));
}

/** The reports in routes that started on a day (ET) after the seal date. Needs no seal.json, so a page can skip
 * fetching it when this is empty. */
export const afterSeal = (routes, date) => routes.filter((r) => r.status === "routed" && r.report.start_date && etDay(r.report.start_date) > date);

/**
 * The reports since the seal. routes: the page's routes after routeReport and checkSides (web/watch.js); only
 * status "routed" is used. rivers: riverSegments(rivers.geojson). Returns {inputs, ok, reports}; reports is
 * empty unless ok. A report is kept when it started on a day (ET) after seal.date and the call list from its
 * point names at least one system.
 * Per report: systems, intake_systems and buyers count the call list from the report's point (the list a reader
 * opens; no hash). reach_systems and reach_sha256 are its reach's list, computed as the seal computed it, beside
 * sealed_sha256, the sealed hash for that reach; match is reach_sha256 === sealed_sha256. outfalls: sealed
 * outfalls that discharge to the same reach.
 */
export async function sinceSeal({ db, seal, routes, rivers, graphBytes, wasmVersion }) {
  const inputs = await sealInputs(db, seal, { graphBytes, wasmVersion });
  const ok = !!seal.date && inputs.every((i) => i.match);
  if (!ok) return { inputs, ok, reports: [] };
  const onSeg = new Map();
  for (const r of db.graph.rels.DISCHARGES_TO) if (seal.outfalls?.[r.a]) onSeg.set(r.b, [...(onSeg.get(r.b) ?? []), r.a].sort());
  const reports = [];
  for (const { report: r, snap } of afterSeal(routes, seal.date)) {
    const { rows } = await callListOne(db, { seg: snap.segId, comid: snap.comid }, { rivers });
    if (!rows.length) continue;
    const reach = (await reachList(db, rivers, snap.segId)).rows;
    const reach_sha256 = await listSha256(reach), sealed_sha256 = seal.reaches?.[snap.segId] ?? null;
    reports.push({ record: r.incident_number, started: new Date(r.start_date).toISOString(), stream: r.waterbody,
      county: r.county, volume: r.volume, volume_waterbody: r.volume_waterbody, lat: r.latitude, lon: r.longitude,
      seg: snap.segId, systems: rows.length, intake_systems: rows.filter((x) => x.kind === "intake").length,
      buyers: rows.filter((x) => x.kind !== "intake").length, reach_systems: reach.length, reach_sha256,
      sealed_sha256, match: reach_sha256 === sealed_sha256, outfalls: onSeg.get(snap.segId) ?? [] });
  }
  reports.sort((a, b) => (a.started < b.started ? -1 : a.started > b.started ? 1 : a.record < b.record ? -1 : 1));
  return { inputs, ok, reports };
}
