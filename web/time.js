// As EPA's records stood: the call list replayed with the SDWIS sale records and system activity of an archived
// EPA file. Rivers and intakes stay as the store has them. Every BUYS_FROM gets p_in, the tags whose file holds it
// as a permanent sale record, and every Utility gets active_in; the statement is call_list_one with its sale and
// activity tests asked of one tag ($t). For $t = "now" it is call_list_one with permanent sales only. A pin uses
// call_list_one_seg and a storm box call_list_many, each with the same four swaps.
// The engine work runs in time-worker.js; this module builds it on the first press and draws the date strip.
import { pinOffset } from "./calllist.js";
import { esc } from "./esc.js";

// Each pair: the text in call_list_one, and what the time statement asks instead. Each must occur once. The sale test
// is a list of forms: call_list_one(_seg) carry it inline in the pattern (since 2026-12-08), call_list_many after the walk.
const SWAPS = [
  [["[l:BUYS_FROM WHERE l.availability = 'P' OR $include_emergency]", "[l:BUYS_FROM WHERE $t IN l.p_in]"],
   ["WHERE all(l IN relationships(chain) WHERE l.availability = 'P' OR $include_emergency)",
    "WHERE all(l IN relationships(chain) WHERE $t IN l.p_in)"]],
  ["all(x IN nodes(chain)[1..-1] WHERE x.active)", "all(x IN nodes(chain)[1..-1] WHERE $t IN x.active_in)"],
  ["AND (size(relationships(chain)) = 0 OR b.active)", "AND (size(relationships(chain)) = 0 OR $t IN b.active_in)"],
  ["WHERE l.availability = 'P' OR $include_emergency | x.pwsid]", "WHERE $t IN l.p_in | x.pwsid]"],
];

export function timeStatement(callListOne) {
  return SWAPS.reduce((s, swap) => {
    const forms = Array.isArray(swap[0]) ? swap : [swap];
    const [from, to] = forms.find(([f]) => s.split(f).length === 2) ?? forms[forms.length - 1];
    if (s.split(from).length !== 2) throw new Error(`call_list_one moved; the time statement needs: ${from}`);
    return s.replace(from, to);
  }, callListOne);
}

const OF = { outfall: "call_list_one", pin: "call_list_one_seg", storm: "call_list_many" };
export const timeStatements = (queries) => Object.fromEntries(Object.entries(OF).map(([k, q]) => [k, timeStatement(queries[q])]));

/** The time statement's parameters for the page's start, as calllist.js passes them to the statement it swaps. */
export function startParams(view, segs, maxSales) {
  const { start, kind } = view;
  if (kind === "storm") return { ids: start.ids, max_sales: maxSales };
  if (kind === "pin") return { start_id: `pin:${start.comid}`, seg_id: start.seg, max_sales: maxSales, ...pinOffset(segs.get(start.seg), start.comid) };
  return { start_id: start, max_sales: maxSales };
}

// The store as it stands holds "now"; snapshots.json lists only what differs from it.
export const PREP = [
  "MATCH (u:Utility) SET u.active_in = CASE WHEN u.active THEN $tags ELSE [] END",
  "MATCH ()-[l:BUYS_FROM]->() SET l.p_in = CASE WHEN l.availability = 'P' THEN $tags ELSE [] END",
  `UNWIND $systems AS s MERGE (u:Utility {pwsid: s.pwsid})
     ON CREATE SET u.name = s.name, u.population = s.population, u.then_only = true
   SET u.active_in = s.active_in`,
  `UNWIND $edges AS e MATCH (b:Utility {pwsid: e.buyer}) MATCH (s:Utility {pwsid: e.seller})
   MERGE (b)-[l:BUYS_FROM]->(s) ON CREATE SET l.then_only = true SET l.p_in = e.p_in`,
];

/** Turn a db holding the store (db.js openDb) into one that holds every snapshot too. */
export async function prepTimeStore(db, snaps) {
  for (const s of PREP) await db.query(s, { tags: snaps.tags, systems: snaps.systems, edges: snaps.edges });
}

// ---------------------------------------------------------------- reading the runs

const FETCHED = "Nov 13, 2026"; // the page header: SDWIS and NPDES data fetched November 13, 2026
const day = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const count = (n) => `${n.toLocaleString("en-US")} ${n === 1 ? "system" : "systems"}`;

/**
 * What a list's changes rest on, from snapshots.json and the store. lists: {tag: rows} from the time statement.
 * Returns {tag: {then, now, joined, left}} for each archived file: joined are on the list now and not as that
 * file stood, left the reverse; each with {pwsid, name, reason}.
 */
export function diffLists(lists, snaps, graph) {
  const date = Object.fromEntries(snaps.snapshots.map((s) => [s.tag, day(s.date)]));
  const name = new Map(graph.nodes.Utility.map((u) => [u.pwsid, u.name]));
  for (const s of snaps.systems) if (s.name) name.set(s.pwsid, s.name);
  for (const rows of Object.values(lists)) for (const r of rows) name.set(r.pwsid, r.name);
  const nm = (p) => name.get(p) ?? p;
  const pIn = new Map(snaps.edges.map((e) => [`${e.buyer}>${e.seller}`, e.p_in]));
  const aIn = new Map(snaps.systems.map((s) => [s.pwsid, s.active_in]));
  const sellers = new Map(); // buyer -> every seller it has a permanent record from in any file
  const addSeller = (b, s) => sellers.set(b, [...(sellers.get(b) ?? []), s]);
  for (const r of graph.rels.BUYS_FROM) if (r.p.availability === "P" && !pIn.has(`${r.a}>${r.b}`)) addSeller(r.a, r.b);
  for (const e of snaps.edges) addSeller(e.buyer, e.seller);
  const allTags = snaps.tags;
  const gActive = new Map(graph.nodes.Utility.map((u) => [u.pwsid, !!u.active]));
  const edgeIn = (b, s) => pIn.get(`${b}>${s}`) ?? (sellers.get(b)?.includes(s) ? allTags : []);
  const activeIn = (p) => aIn.get(p) ?? (gActive.get(p) ? allTags : []);

  // row is on the list at `from` and not at `to`; its chain at `from` says which record differs at `to`.
  function reason(row, from, to) {
    const then = from === "now" ? to : from;
    const at = (t) => (t === "now" ? "now" : `as they stood on ${date[t]}`);
    const chain = row.path.slice(-(row.sales_deep + 1));
    for (let i = 1; i < chain.length; i++) {
      const [s, b] = [chain[i - 1], chain[i]];
      const who = b === row.pwsid ? "" : `For ${nm(b)}, `;
      // Activity first: the store keeps no sale record for an inactive buyer, so that is the record that differs.
      if (!activeIn(b).includes(to)) return `${who}${who ? "active" : "Active"} in EPA's records ${at(from)}, inactive ${at(to)}`;
      if (!edgeIn(b, s).includes(to)) {
        const other = (sellers.get(b) ?? []).find((x) => x !== s && edgeIn(b, x).includes(to) && !edgeIn(b, x).includes(from));
        if (other) {
          const [nowS, thenS] = from === "now" ? [s, other] : [other, s];
          return `${who}EPA's records name ${nm(nowS)} as the seller now; as they stood on ${date[then]}, ${nm(thenS)}`;
        }
        return `${who}${who ? "the" : "The"} permanent purchase record from ${nm(s)} is in EPA's records ${at(from)}, not ${at(to)}`;
      }
    }
    return `No chain of up to three permanent purchase records reaches it in EPA's records ${at(to)}`;
  }

  const out = {};
  const now = new Map(lists.now.map((r) => [r.pwsid, r]));
  for (const { tag } of snaps.snapshots) {
    const then = new Map(lists[tag].map((r) => [r.pwsid, r]));
    out[tag] = {
      then: then.size, now: now.size,
      joined: [...now.values()].filter((r) => !then.has(r.pwsid)).map((r) => ({ pwsid: r.pwsid, name: r.name, reason: reason(r, "now", tag) })),
      left: [...then.values()].filter((r) => !now.has(r.pwsid)).map((r) => ({ pwsid: r.pwsid, name: r.name, reason: reason(r, tag, "now") })),
    };
  }
  return out;
}

/** "77 systems as the records stood in 2021, and 77 now, but not the same 77: 6 joined and 6 left." */
export function headline(d, year) {
  const { then: a, now: b, joined: { length: j }, left: { length: l } } = d;
  if (!j && !l) return `The same ${count(a)} as the records stood in ${year} and now.`;
  const moved = [j && `${j.toLocaleString("en-US")} joined`, l && `${l.toLocaleString("en-US")} left`].filter(Boolean).join(" and ");
  if (a === b) return `${count(a)} as the records stood in ${year}, and ${b.toLocaleString("en-US")} now, but not the same ${a.toLocaleString("en-US")}: ${moved}.`;
  return `${count(a)} as the records stood in ${year}, ${b.toLocaleString("en-US")} now: ${moved}.`;
}

// ---------------------------------------------------------------- the section

let engine = null; // {worker, ready, snaps}: built on the first press, kept for every later start
function build(db) {
  if (engine) return engine;
  const worker = new Worker(new URL("./time-worker.js", import.meta.url), { type: "module" });
  const ready = fetch(new URL("./data/snapshots.json", import.meta.url))
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`data/snapshots.json: ${r.status}`))))
    .then((snaps) => new Promise((resolve, reject) => {
      worker.onmessage = ({ data }) => (data.ready ? resolve(snaps) : reject(new Error(data.error)));
      worker.onerror = (e) => reject(new Error(e.message || "time-worker.js did not load"));
      worker.postMessage({ open: { wasm: db.wasmModule, graph: db.graph, snaps, stmts: timeStatements(db.queries) } });
    }));
  engine = { worker, ready };
  ready.catch(() => { worker.terminate(); engine = null; }); // the next press builds a fresh one
  return engine;
}
let asked = 0;
function lists(worker, kind, params) {
  const id = ++asked;
  return new Promise((resolve, reject) => {
    worker.onmessage = ({ data }) => {
      if (data.id !== id) return;
      if (data.error) reject(new Error(data.error));
      else resolve(data);
    };
    worker.postMessage({ id, kind, params });
  });
}

const STYLE = "time-css"; // ponytail: the section's few rules ride with the module, so the cold load carries none
const CSS = `
.time .tstrip { margin: 10px 0 4px; }
.time .tstrip input { width: 100%; margin: 0; accent-color: var(--water); }
.time .tlabels { position: relative; height: 2.8em; font-size: 12px; line-height: 1.3; color: var(--muted); }
.time .tlabels span { position: absolute; top: 2px; transform: translateX(-50%); text-align: center; cursor: pointer; white-space: nowrap; }
.time .tlabels span:first-child { transform: none; text-align: left; }
.time .tlabels span:last-child { transform: translateX(-100%); text-align: right; }
.time .tlabels span[aria-current] { color: var(--ink); font-weight: 600; }
.time .thead { margin: 10px 0 2px; font-weight: 600; }
.time ul.tdiff { margin: 4px 0 0; padding: 0; list-style: none; }
.time ul.tdiff li { margin: 6px 0 0; font-size: 13.5px; }
.time .tchip { display: block; margin-top: 2px; font-size: 12.5px; color: var(--muted); }
`;

/**
 * The first press and every later one. ctx: {view, db, segs, maxSales, emergency, isCurrent}: an outfall, a pin or a storm box.
 */
export async function run(root, { view, db, segs, maxSales, emergency, isCurrent }) {
  if (!document.getElementById(STYLE)) document.head.insertAdjacentHTML("beforeend", `<style id="${STYLE}">${CSS}</style>`);
  const out = root.querySelector("#time-out"), btn = root.querySelector("[data-time]");
  out.hidden = false;
  btn.disabled = true;
  out.innerHTML = `<p class="small" id="time-line">${engine ? "Replaying the list" : "Loading the archived files into an engine of their own"}</p>`;
  let snaps, res;
  try {
    const e = build(db);
    snaps = await e.ready;
    res = await lists(e.worker, view.kind, startParams(view, segs, maxSales));
  } catch (err) {
    if (isCurrent()) out.innerHTML = `<p class="small">Could not replay the list: ${esc(err.message)}</p>`;
    return;
  } finally {
    btn.disabled = root.dataset.struck === "1"; // a strike during the run keeps the button waiting for Undo
  }
  if (!isCurrent()) return;
  const d = diffLists(res.lists, snaps, db.graph);
  const files = snaps.snapshots;
  window.__firstCall.time = { kind: view.kind, now: res.lists.now.map((r) => r.pwsid), ms: Math.round(res.ms), lists: Object.fromEntries(Object.entries(res.lists).map(([t, r]) => [t, r.length])),
    diff: Object.fromEntries(files.map((f) => [f.tag, { joined: d[f.tag].joined.map((x) => x.pwsid), left: d[f.tag].left.map((x) => x.pwsid) }])) };
  const label = (f) => (f ? esc(day(f.date)).replace(/, (\d{4})$/, ",<br>$1") : "now"); // "Jul 23,<br>2021": five fit at 390 px
  const tip = (f) => (f ? `EPA's ${f.quarter.replace("Q", " Q")} file, dated ${day(f.date)}, as the Internet Archive kept it on ${day(f.captured)}` : `SDWIS data fetched ${FETCHED}`);
  out.innerHTML = `
    <p class="small" id="time-perm">${emergency ? "Permanent purchase records only: this replay leaves out the emergency connections the list above includes."
      : "Permanent purchase records only."} Rivers and intakes are the store's; only SDWIS purchase records and system activity change.</p>
    <div class="tstrip">
      <input type="range" id="time-at" min="0" max="${files.length}" step="1" value="0" aria-label="Which EPA file the list is replayed with">
      <div class="tlabels">${[...files, null].map((f, i) => `<span data-at="${i}" style="left: ${(100 * i) / files.length}%" title="${esc(tip(f))}">${label(f)}</span>`).join("")}</div>
    </div>
    <p id="time-head"></p>
    <div id="time-diff"></div>
    <p class="small" id="time-run">Relate ran the call list once per file, ${files.length + 1} runs in ${res.ms.toFixed(0)} ms, in an engine of its own.</p>`;
  const at = out.querySelector("#time-at");
  const show = () => {
    const i = Number(at.value), f = files[i];
    out.querySelectorAll("[data-at]").forEach((s) => s.toggleAttribute("aria-current", Number(s.dataset.at) === i));
    at.setAttribute("aria-valuetext", f ? `as EPA's records stood on ${day(f.date)}` : `as fetched ${FETCHED}`);
    if (!f) {
      out.querySelector("#time-head").textContent = `${count(res.lists.now.length)} as EPA's records stand now (fetched ${FETCHED}).`;
      out.querySelector("#time-diff").innerHTML = "";
      return;
    }
    const x = d[f.tag], when = `as EPA's records stood on ${day(f.date)}`;
    out.querySelector("#time-head").textContent = headline(x, f.date.slice(0, 4));
    const group = (title, rows, key) => (rows.length ? `<p class="thead" data-group="${key}">${esc(title)} (${rows.length.toLocaleString("en-US")})</p>
      <ul class="tdiff">${rows.map((r) => `<li data-pwsid="${esc(r.pwsid)}"><b>${esc(r.name)}</b><span class="tchip">${esc(r.reason)}.</span></li>`).join("")}</ul>` : "");
    out.querySelector("#time-diff").innerHTML = group(`Not on the list ${when}`, x.joined, "joined")
      + group(`On the list ${when}, and not now`, x.left, "left");
  };
  at.addEventListener("input", show);
  out.querySelectorAll("[data-at]").forEach((s) => s.addEventListener("click", () => { at.value = s.dataset.at; show(); }));
  show();
}
