// Second Opinion (wave 7 A): every hop of every row on the call list, checked against the agency that owns the fact.
// Sale hops (BUYS_FROM) go to EPA SDWIS, one call per distinct seller, at most 8 in flight. River hops
// (DISCHARGES_TO, FLOWS_TO, DRAWS_FROM) go to USGS NLDI, one call per press: robots.txt keeps crawlers out of
// /nldi/linked-data/, so the page calls it only when a person presses. A call that times out (15 s) or finds the
// network off falls back to data/second-opinion.json, recorded once for the Asheboro default, and says so.
// Loaded on press (app.js imports it), precached in sw.js. tools/second_opinion.mjs runs the same functions in Node.
import { esc } from "./esc.js";

export const epaUrl = (seller) => `https://data.epa.gov/efservice/WATER_SYSTEM_FACILITY/SELLER_PWSID/${seller}/JSON`;
export const nldiUrl = (comid, km) =>
  `https://api.water.usgs.gov/nldi/linked-data/comid/${comid}/navigation/DD/flowlines?distance=${km}`;
export const TIMEOUT_MS = 15000;
export const IN_FLIGHT = 8;
export const RETRY_MS = 2000; // Envirofacts answers some calls with HTTP 500 and the same call works a moment later

/**
 * The distinct hops on the rows (path = [start, ...segs, intake, ...sales]; start is an outfall id or "pin:<comid>"),
 * and each row's hop keys. A river hop carries the NHDPlus comid NLDI has to list downstream: the start's own
 * reach, the reach where a FLOWS_TO edge enters the next segment, the reach the intake is snapped to; and starts,
 * the starts whose rows use it. A sale hop is buyer from seller.
 */
const startComid = (start, outfall) => outfall.get(start) ?? (start.startsWith("pin:") ? Number(start.slice(4)) : undefined);

/** The start USGS is asked from: the one most rows start at (a storm box has several), then the lowest id. */
export function sourceOf(rows) {
  const n = new Map();
  for (const r of rows) n.set(r.path[0], (n.get(r.path[0]) ?? 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1))[0][0];
}

export function hopsOf(rows, graph) {
  const outfall = new Map(graph.nodes.Outfall.map((o) => [o.id, o.comid]));
  const intake = new Map(graph.nodes.Intake.map((i) => [i.id, i.comid]));
  const entry = new Map(graph.rels.FLOWS_TO.map((r) => [`${r.a}>${r.b}`, r.p.entry]));
  const hops = new Map(), byRow = new Map();
  for (const row of rows) {
    const path = row.path, keys = [];
    const add = (h) => {
      hops.has(h.key) || hops.set(h.key, { ...h, starts: new Set() });
      hops.get(h.key).starts.add(path[0]);
      keys.push(h.key);
    };
    const at = path.findIndex((x, j) => j > 0 && intake.has(x));
    const segs = path.slice(1, at), sales = path.slice(at + 1);
    add({ key: `${path[0]}>${segs[0]}`, kind: "river", comid: startComid(path[0], outfall), from: path[0], to: segs[0] });
    for (let j = 1; j < segs.length; j++) {
      add({ key: `${segs[j - 1]}>${segs[j]}`, kind: "river", comid: entry.get(`${segs[j - 1]}>${segs[j]}`), from: segs[j - 1], to: segs[j] });
    }
    add({ key: `${path[at]}>${segs.at(-1)}`, kind: "river", comid: intake.get(path[at]), from: segs.at(-1), to: path[at] });
    for (let j = 1; j < sales.length; j++) add({ key: `${sales[j]}<${sales[j - 1]}`, kind: "sale", buyer: sales[j], seller: sales[j - 1] });
    byRow.set(row.pwsid, keys);
  }
  return { hops: [...hops.values()], byRow };
}

/** EPA lists the sale: an active consecutive connection (CC) row from that seller to that buyer, on an active system. */
export const onRecord = (buyer, seller, epaRows) => epaRows.some((r) => r.facility_type_code === "CC" && r.pwsid === buyer
  && r.seller_pwsid === seller && r.facility_activity_code === "A" && r.pws_activity_code === "A");

/** null when EPA's record has the sale, else what EPA's record says (the graph's side is added by the caller). */
export function checkSale(hop, epaRows) {
  if (onRecord(hop.buyer, hop.seller, epaRows)) return null;
  const r = epaRows.find((x) => x.facility_type_code === "CC" && x.pwsid === hop.buyer && x.seller_pwsid === hop.seller);
  return r ? `the connection from ${hop.seller} to ${hop.buyer} has facility activity ${r.facility_activity_code} and system activity ${r.pws_activity_code}`
    : `no active sale from ${hop.seller} to ${hop.buyer}`;
}

/** null when NLDI lists the hop's reach downstream (with diversions) of the start, else what USGS's record says. */
export const checkRiver = (hop, downstream) => (downstream.has(hop.comid) ? null : `reach ${hop.comid} is not downstream of the outfall`);

/** The comids in an NLDI flowlines GeoJSON. */
export const comidsOf = (geojson) => new Set(geojson.features.map((f) => Number(f.properties.nhdplus_comid)));

/** The fields of an EPA row the check reads; the recorded file keeps only these, for CC rows. */
export const trimEpa = (rows) => rows.filter((r) => r.facility_type_code === "CC").map((r) => ({ pwsid: r.pwsid, seller_pwsid: r.seller_pwsid,
  facility_type_code: r.facility_type_code, facility_activity_code: r.facility_activity_code, pws_activity_code: r.pws_activity_code }));

/**
 * A sale the check should answer no to: two community water systems on the list (SDWIS type CWS, so towns and
 * counties, never a company's own system), the seller one the list already asks EPA about, with no BUYS_FROM
 * between them either way in the graph. First by seller, then buyer, in PWSID order. Picked from the graph alone,
 * so EPA's answer is unknown until it arrives. It never enters the store or the list; only the check sees it.
 */
export function madeUpSale(rows, hops, graph) {
  const linked = new Set(graph.rels.BUYS_FROM.flatMap((r) => [`${r.a}<${r.b}`, `${r.b}<${r.a}`]));
  const cws = new Set(graph.nodes.Utility.filter((u) => u.cws).map((u) => u.pwsid));
  const sellers = [...new Set(hops.filter((h) => h.kind === "sale").map((h) => h.seller))].filter((s) => cws.has(s)).sort();
  const buyers = rows.map((r) => r.pwsid).filter((p) => cws.has(p)).sort();
  for (const seller of sellers) {
    const buyer = buyers.find((b) => b !== seller && !linked.has(`${b}<${seller}`));
    if (buyer) return { key: `${buyer}<${seller}`, kind: "sale", buyer, seller, madeUp: true };
  }
  return null;
}

// ------------------------------------------------------------------ the live check

async function getJson(url, fetchImpl) {
  const r = await fetchImpl(url, { signal: AbortSignal.timeout(TIMEOUT_MS) });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

let recordedP = null;
const recorded = () => (recordedP ??= fetch(new URL("./data/second-opinion.json", import.meta.url)).then((r) => r.json()).catch(() => null));

/** EPA's rows for one seller, live (one retry after RETRY_MS), else recorded: { rows, from: "live" | "recorded" | null }. */
async function epaFor(seller, live, fetchImpl) {
  for (let i = 0; live && i < 2; i++) {
    try {
      return { rows: await getJson(epaUrl(seller), fetchImpl), from: "live" };
    } catch {
      if (i === 0) await new Promise((ok) => setTimeout(ok, RETRY_MS));
    }
  }
  const rec = (await recorded())?.epa?.[seller];
  return rec ? { rows: rec, from: "recorded" } : { rows: null, from: null };
}

async function nldiFor(comid, km, live, fetchImpl) {
  if (live) {
    try {
      return { set: comidsOf(await getJson(nldiUrl(comid, km), fetchImpl)), from: "live" };
    } catch {}
  }
  const rec = await recorded();
  return rec?.nldi?.comid === comid && rec.nldi.km >= km ? { set: new Set(rec.nldi.comids), from: "recorded" } : { set: null, from: null };
}

const SKIP = Symbol("not asked"); // a river hop only rows from another start use: USGS is asked from one start per press

/**
 * Run the check for the rows on screen. on.seller(k, n) after each EPA answer, on.row(pwsid, state) once a row's
 * hops are all answered ("match", or "differs" when any differs). USGS is asked once, from sourceOf(rows); river
 * hops that only rows from other starts use are skipped. Returns the counts and the differences.
 */
export async function check({ rows, graph, on = {}, fetchImpl = fetch, live = navigator.onLine !== false }) {
  const { hops, byRow } = hopsOf(rows, graph);
  const source = sourceOf(rows);
  const sources = new Set(rows.map((r) => r.path[0])).size;
  const sellers = [...new Set(hops.filter((h) => h.kind === "sale").map((h) => h.seller))].sort();
  const km = Math.ceil(Math.max(...rows.filter((r) => r.path[0] === source).map((r) => r.riverKm ?? r.river_km)) + 10);
  const comid = startComid(source, new Map(graph.nodes.Outfall.map((o) => [o.id, o.comid])));
  const answer = new Map(); // hop key -> null (matches), a string (EPA's or USGS's side), undefined (no answer), SKIP
  const from = { epa: { live: 0, recorded: 0, none: 0 }, nldi: null, fellBack: [] }; // fellBack: sellers EPA didn't answer for while online
  const done = new Set();
  const settle = () => {
    for (const [pwsid, keys] of byRow) {
      if (done.has(pwsid) || !keys.every((k) => answer.has(k))) continue;
      done.add(pwsid);
      const got = keys.map((k) => answer.get(k));
      if (got.some((a) => typeof a === "string")) on.row?.(pwsid, "differs");
      else if (got.every((a) => a === null)) on.row?.(pwsid, "match");
    }
  };
  const river = nldiFor(comid, km, live, fetchImpl).then((r) => {
    from.nldi = r.from;
    for (const h of hops) if (h.kind === "river") answer.set(h.key, !h.starts.has(source) ? SKIP : r.set ? checkRiver(h, r.set) : undefined);
    settle();
  });
  const queue = [...sellers];
  const epaRows = new Map();
  let k = 0;
  await Promise.all([river, ...Array.from({ length: IN_FLIGHT }, async () => {
    for (let s; (s = queue.shift()); ) {
      const r = await epaFor(s, live, fetchImpl);
      from.epa[r.from ?? "none"]++;
      if (live && r.from === "recorded") from.fellBack.push(s);
      epaRows.set(s, r.rows);
      for (const h of hops) if (h.seller === s) answer.set(h.key, r.rows ? checkSale(h, r.rows) : undefined);
      on.seller?.(++k, sellers.length);
      settle();
    }
  })]);
  const differs = hops.filter((h) => typeof answer.get(h.key) === "string").map((h) => ({ hop: h, says: answer.get(h.key) }));
  const unanswered = hops.filter((h) => answer.get(h.key) === undefined).length;
  const skipped = hops.filter((h) => answer.get(h.key) === SKIP).length;
  return { hops, sellers, km, source, sources, from, differs, unanswered, skipped, epaRows,
    matched: hops.length - differs.length - unanswered - skipped,
    river: hops.filter((h) => h.kind === "river").length, sale: hops.filter((h) => h.kind === "sale").length };
}

/** Check the made-up sale: one EPA call for its seller (live, else recorded). */
export async function checkMadeUp(hop, { fetchImpl = fetch, live = navigator.onLine !== false } = {}) {
  const r = await epaFor(hop.seller, live, fetchImpl);
  return { from: r.from, onRecord: r.rows ? onRecord(hop.buyer, hop.seller, r.rows) : null };
}

// ------------------------------------------------------------------ the section

const clock = (d) => d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
const day = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

/** What the counter says about where the answers came from: nothing when all were live. */
function sourceLine(from, rec, sellers) {
  const parts = [];
  if (from.epa.recorded) parts.push(`${from.epa.recorded} of ${sellers} EPA answers`);
  if (from.nldi === "recorded") parts.push("the USGS answer");
  return parts.length ? ` ${parts.join(" and ")} from responses recorded ${day(rec.recorded)}, not live.` : "";
}

/** Run the check for the list on screen into #second. ctx: { rows (the list on screen), graph, names, isCurrent }. */
export async function run(box, ctx) {
  const btn = box.querySelector("[data-second]");
  const out = box.querySelector("#second-out");
  btn.disabled = true;
  out.hidden = false;
  out.innerHTML = `<p class="small" id="second-line" aria-live="polite">Asking EPA and USGS</p><ul class="small" id="second-diffs"></ul><ul class="small" id="second-fell"></ul><p class="small" id="second-note"></p>`
    + `<p class="small" hidden><button type="button" class="bt" data-second-fake>Try a sale that isn't on record</button></p><p class="small" id="second-fake" aria-live="polite"></p>`;
  const line = out.querySelector("#second-line");
  const nm = (p) => ctx.names.get(p) ?? p;
  const sheet = document.getElementById("sheet");
  sheet.querySelectorAll("[data-checked]").forEach((li) => delete li.dataset.checked);
  let res;
  try {
    res = await check({ rows: ctx.rows, graph: ctx.graph, on: {
      seller: (k, n) => ctx.isCurrent() && (line.textContent = `Checking ${k} of ${n} sellers with EPA`),
      row: (pwsid, state) => {
        const li = ctx.isCurrent() && sheet.querySelector(`[data-pwsid="${pwsid}"]`);
        if (li) li.dataset.checked = state;
      },
    } });
  } finally {
    btn.disabled = false;
  }
  if (!ctx.isCurrent()) return null;
  const at = clock(new Date()), rec = await recorded();
  const unans = res.unanswered ? ` ${res.unanswered} not checked: no answer from the agency and none recorded.` : "";
  const src = ctx.graph.nodes.Outfall.find((o) => o.id === res.source)?.name ?? "the start";
  const skip = res.skipped ? ` USGS is asked once per press, from ${src}, the start most rows share; ${res.skipped} river hops that only rows from the other ${res.sources - 1} starts use are not in this count.` : "";
  line.textContent = `${res.matched} of ${res.hops.length - res.skipped} hops match EPA and USGS records, checked ${at}.${sourceLine(res.from, rec, res.sellers.length)}${unans}${skip}`;
  out.querySelector("#second-diffs").innerHTML = res.differs.map(({ hop, says }) => `<li>${hop.kind === "sale"
    ? `EPA's record says ${esc(says)}; the graph says ${esc(nm(hop.buyer))} buys water from ${esc(nm(hop.seller))}`
    : `USGS's record says ${esc(says)}; the graph's path runs from ${esc(hop.from)} to ${esc(hop.to)}`} (as of ${at}).</li>`).join("");
  // A seller EPA didn't answer for (twice) while the rest answered: say which, and what the recorded response says.
  // When none answered, the counter's "recorded" clause says it once.
  const fell = res.from.fellBack.length < res.sellers.length ? res.from.fellBack : [];
  out.querySelector("#second-fell").innerHTML = fell.map((s) => {
    const mine = res.hops.filter((h) => h.seller === s), off = res.differs.filter((d) => d.hop.seller === s).length;
    return `<li>EPA didn't answer for ${esc(nm(s))}; recorded ${day(rec.recorded)} says ${mine.length - off} of ${mine.length} of its sales on this list match.</li>`;
  }).join("");
  const fake = madeUpSale(ctx.rows, res.hops, ctx.graph);
  out.querySelector("#second-note").innerHTML = `${res.sale} sale hops: EPA SDWIS lists each as an active purchase. ${res.river - res.skipped} river hops: USGS NLDI lists each reach on a row's path downstream of ${res.skipped ? esc(src) : "the outfall"}; that checks the reaches, not the route between them. A bar at the left marks a row whose hops all match.`;
  out.querySelector("[data-second-fake]").parentElement.hidden = !fake;
  out.querySelector("[data-second-fake]")?.addEventListener("click", async (e) => {
    const b = e.currentTarget, said = out.querySelector("#second-fake");
    b.disabled = true;
    said.textContent = "Asking EPA";
    const r = await checkMadeUp(fake);
    b.disabled = false;
    if (!ctx.isCurrent()) return;
    const src = r.from === "recorded" ? ` (response recorded ${day(rec.recorded)}, not live)` : r.from ? ` (checked ${clock(new Date())})` : "";
    said.textContent = `Test the check: does ${nm(fake.buyer)} buy water from ${nm(fake.seller)}? The graph has no such sale. ${r.onRecord === null
      ? "EPA didn't answer and none is recorded." : r.onRecord ? `EPA's record: this sale is on record${src}.` : `EPA's record: no such sale either${src}.`}`;
    window.__firstCall.second.madeUp = { buyer: fake.buyer, seller: fake.seller, onRecord: r.onRecord, from: r.from };
  });
  window.__firstCall.second = { matched: res.matched, hops: res.hops.length, river: res.river, sale: res.sale, sellers: res.sellers.length,
    differs: res.differs.length, unanswered: res.unanswered, skipped: res.skipped, sources: res.sources, source: res.source, from: res.from, line: line.textContent,
    fell: [...out.querySelectorAll("#second-fell li")].map((li) => li.textContent) };
  return res;
}
