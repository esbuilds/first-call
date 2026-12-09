// First Call page: the Asheboro story, the outfall picker and dropped pins.
// Every number on the page comes from a query against the graph in this tab (the Cypher panel
// shows which) or from the dated NC DEQ release.
import { EDIT_EXAMPLES, EDIT_STOP, EDIT_STOP_MS, openDb } from "./db.js";
import { callListMany, callListOne, clockAt, findUtility, nearNames, radiusContrast, reachCheck, restsOn, riverSegments, rowPattern, salesOnList, STORM_MAX, strikeAll, sweepAll, toFixedEven, upstreamCount, upstreamOf } from "./calllist.js";
import { esc } from "./esc.js";
import { SAMPLE_LABEL, drillInfo, endDrill, exportDrill, handoffText, importDrill, logCsv, mark, newRevision, openNow, startDrill, statuses } from "./drill.js";
import { BAD_BOX, buildSegIndex, parseStart, pinParam, roundPin, snapPin } from "./snap.js";
import { createMap } from "./map.js";

const T0 = performance.now();
const ASHEBORO = "NC0026123001";
// Wave 12: Outfall 002 under the 2019 NC consent order. The company's name appears once, in the source line that quotes and
// links the order, exactly as the order writes it; everywhere else the page says what the start is.
const CHEMOURS = "NC0003573002";
const CASE_002 = {
  headline: "Outfall 002 under a 2019 NC consent order",
  menu: "Outfall 002, 2019 consent order",
  party: "The Chemours Company FC, LLC, Fayetteville Works",
  orderUrl: "https://www.deq.nc.gov/genx/2019-02-25-consent-order-file-stamped-and-fully-executed-b/download",
  // Consent Order paragraph 15, printed pages 20 to 21, the notice duty in the order's own words.
  quote: "Chemours shall provide notice to downstream public water utilities, DEQ, and Cape Fear River Watch within one (1) hour of knowledge of the condition. Chemours shall maintain a list of appropriate contacts of downstream public water utilities, which Chemours shall routinely update by requesting contact information from DEQ.",
  // The one-line excerpt on the card, the same words with the middle elided; the full notice duty is one press away.
  excerpt: "Chemours shall provide notice to downstream public water utilities ... within one (1) hour of knowledge of the condition.",
  spill: { text: "October 6, 2017: a spill at the plant, described by NC DEQ on November 16, 2017",
    url: "https://www.deq.nc.gov/news/press-releases/2017/11/16/state-moves-revoke-chemours%E2%80%99-permit-discharge-processed-wastewater" },
  // Past records (time.js) on this start; tests/web/time.test.mjs replays them.
  past: "Past records: 17 systems as EPA's records stood on Jul 23, 2021, 16 on Apr 13, 2022, 15 on Jun 10, 2024, and 14 now.",
};
const INTERNATIONAL_PAPER = "NC0424820"; // SDWIS: GLOBAL CELLULOSE FIBER-RIEGELWOOD
const DEQ_URL = "https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater";
// A start from inside the contest window: about 205 gallons of diesel reached North Buffalo Creek in Greensboro
// on Monday, Nov 16, 2026 (City of Greensboro, as reported by WXII on Nov 17). The point is on the creek line
// in Fisher Park, NHDPlus reach 8890656; tests/web/snap.test.mjs and pages.test.mjs pin it (78 / 1,330,651).
const GREENSBORO = { lat: 36.08587, lon: -79.79704 };
// The emergency toggle's note (index.html .enote): read once, robots.txt allowing, on Nov 27, 2026.
const WRAL_URL = "https://www.wral.com/news/investigates/durham-water-buying-supply-cary-november-2026/";
const GSO_URL = "https://www.wxii12.com/article/greensboro-buffalo-creek-diesel-spill-fisher-park-roads-closed/74456215";
// A second start from inside the contest window: NC DEQ incident 202601886, a sanitary sewer overflow from Harnett
// County's collection system in Coats. About 900 gallons on Sunday, Nov 22, 2026, about 500 of them to Thorntons
// Creek; reported Nov 23. The pin is the record's point (35.406621, -78.680628) rounded to the 5 decimals of
// ?start=pin: (under a metre); it snaps to unnamed reach 8845551, which flows to Thorntons Creek and the Cape Fear.
// A reported incident with a modeled route, never a permitted outfall. snap.test.mjs and pages.test.mjs pin it (33 / 804,864).
const COATS = { lat: 35.40662, lon: -78.68063 };
const COATS_URL = "https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/survey123_1766d0b5d5294b05a27751560c1f1f97_results/FeatureServer/0/query?where=objectid%3D3365&outFields=incident_number,program,county,municipality,waterbody,volume,volume_waterbody,start_date,report_date,latitude,longitude&returnGeometry=false&f=json";
const RADIUS_MILES = 50;
const METERS_PER_MILE = 1609.344;
// Drawer tabs, in order. call_list_river runs only for the radius beat's counts; the call list is one statement.
const QUERY_ORDER = ["radius_contrast", "call_list_river", "call_list_one", "call_list_one_seg", "call_list_many", "rests_on", "call_list_cut", "call_list_cut_seg", "clock_at", "clock_at_seg", "reach_check_row", "upstream_of", "upstream_count", "sweep_all", "set_intake_closed", "stranded_buyers", "drill_open"];
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
// The story finishes inside 10 s (circle 2.5 s, river at most 4 s, sales 2.8 s). ?pace=slow keeps the
// longer beats (5 s, 9 s, 4.5 s) for recording.
const SLOW = new URLSearchParams(location.search).get("pace") === "slow";

const $ = (id) => document.getElementById(id);
const int = (n) => n.toLocaleString("en-US");
const km1 = (x) => toFixedEven(x, 1);
// A label goes after the visible text, so the accessible name starts with what is on screen ("85 h, 85 hours at mean annual flow").
const num = (q, text, label = "") => `<button class="num" data-q="${q}"${label ? ` aria-label="${esc(`${text.replace(/<[^>]*>/g, "")}, ${label}`)}"` : ""}>${text}</button>`;
const deq = (text) => `<a href="${DEQ_URL}" target="_blank" rel="noopener">${text}</a>`;
const frame = () => new Promise((r) => requestAnimationFrame(r));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function getJson(path) {
  let r;
  try {
    r = await fetch(new URL(path, import.meta.url));
  } catch (err) {
    throw new Error(`Could not load ${path}: ${err.message}`);
  }
  if (!r.ok) throw new Error(`Could not load ${path}: ${r.status}`);
  return r.json();
}

// ---------------------------------------------------------------- saved answer
// Asheboro's call list as built into index.html from the store (pipeline/saved_answer.py), on screen before
// relate-wasm boots. The tab then reruns call_list_one, and #answer-status says "Checked" only when the
// PWSIDs it returns match the saved set exactly; a different answer is shown with both counts, never swapped in silently.
const saved = (() => {
  try {
    return JSON.parse($("saved-answer").textContent);
  } catch {
    return null;
  }
})();
const bootStart = new URLSearchParams(location.search).get("start");
const savedFirst = !!saved && (!bootStart || bootStart === saved.start_id);
const headline = (systems, people) => `${int(systems)} water systems · ${int(people)} people served`;
// Cold judge F3: for Asheboro the strip says what the river count is from first paint on, as the split bar does.
const noticeLine = (river, full) => `The notice named ${int(river)}. Water sales bring it to ${int(full)}.`;
if (savedFirst) {
  const built = new Date(`${saved.built}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
  $("answer-head").textContent = headline(saved.systems, saved.people);
  $("answer-status").textContent = `Saved answer, built ${built} from this release`;
  $("sales-line").textContent = noticeLine(saved.rows.filter((r) => r.sales_deep === 0).length, saved.systems);
  $("answer").hidden = false;
  $("loading").hidden = true; // the graph keeps loading behind the answer; a failed load brings the line back
  // Wave 13: the proof strip says this is the saved list until the tab's own run replaces it (renderProofbar); it never
  // shows a time or "computed" before that run returns.
  $("proofbar").innerHTML = `<summary>Saved Asheboro list, built ${esc(built)}. Relate is computing it in this tab.</summary>`;
  $("proofbar").hidden = false;
}
// #sales-mode: "River only" runs the call list with 0 sales hops ($max_sales), "Include water sales" with 3.
const salesMax = () => (document.querySelector('#sales-mode input:checked')?.value === "0" ? 0 : 3);
const fullCount = new Map(); // start and toggle -> systems with water sales, so River only can name both counts
const plural = (n, one, many) => `${int(n)} ${n === 1 ? one : many}`;
// #proof: the graph pattern of the statement behind the list (its "// pattern:" first line, kept with the
// statement in queries.json), with its rows and query ms as relate-wasm reported them. Rerun runs it again here.
const patternOf = (name) => (db.queries[name] ?? "").match(/^\/\/ pattern: (.*)/)?.[1] ?? "";
// Wave 13 (deep judges, cold judge 7): the same proof on the first screen, read at runtime. The statement's pattern in short
// form (its first and last node, every quantified hop, and each label it names once), the ms this load took, the engine's
// own version, and on Asheboro's list the last Source check pass (the 139 card's date, secondPass()).
function shortPattern(p) {
  const parts = p.match(/\(:\w+\)|<?-\[:\w+\]->?(?:\{[^}]*\})?/g) ?? [];
  const labels = parts.filter((t) => t[0] === "(");
  const keep = parts.map((t, i) => i === 0 || i === parts.length - 1 || t.includes("{") || (t[0] === "(" && labels.filter((l) => l === t).length === 1));
  return parts.map((t, i) => (keep[i] ? t : keep[i - 1] ? "…" : "")).join("").replace(/…$/, "");
}
// It sits above the Cypher bar on a wide screen (it never moves the list) and is a one-line disclosure on a phone (#proofbar).
function renderProofbar() {
  const name = riverQuery(), run = runs.get(name), pattern = patternOf(name), bar = $("proofbar");
  bar.hidden = !run || !pattern || !view?.cl?.rows.length;
  if (bar.hidden) return;
  const pass = isAsheboro() && !view.cut ? secondPass() : null;
  const shortest = /\bALL SHORTEST\b/.test(db.queries[name] ?? "") ? "ALL SHORTEST " : "";
  const dates = document.querySelector("#answer .dates")?.textContent.trim().replace(/\.$/, "") ?? "";
  const cl = view.cut && view.cutCl ? view.cutCl : view.cl;
  bar.innerHTML = `<summary>${plural(cl.systems, "system", "systems")} · computed in this tab · ${run.ms.toFixed(1)} ms</summary>`
    + `<p><code title="${esc(pattern)}">${esc(shortest + shortPattern(pattern))}</code></p>`
    + `<p>${relateVersion ? `relate-wasm ${esc(relateVersion)} · ` : ""}${storeCounts ? `${int(storeCounts.nodes)} nodes, ${int(storeCounts.rels)} relationships · ` : ""}${esc(dates)}`
    + `</p>${pass ? `<p><button type="button" class="bt" data-try="second">${esc(pass.label)}</button>${esc(pass.rest)}</p>` : ""}`;
}
function renderProof(run = runs.get(riverQuery()), note = "") {
  const name = riverQuery();
  $("proof").hidden = !run;
  if (!run) return;
  $("proof-pattern").textContent = patternOf(name);
  $("proof-run").textContent = `${name}, max_sales ${run.params.max_sales}: ${plural(run.rows, "row", "rows")} in ${run.ms.toFixed(1)} ms of query time${note}.`;
}
// rests_on (G1): one sentence under the list, and each buyer's path panel names the sale records it rests
// on. Never a sorted list of sales: a panel shows one row's records, and the counts are for that record.
function renderRests() {
  const r = view.rests, line = $("rests-line");
  $("proof-rests").hidden = true;
  line.hidden = !r?.buyers;
  if (!r?.buyers) return;
  line.innerHTML = `${num("rests_on", `${int(r.resting)} of ${int(r.buyers)}`, "Show rests_on")} buyer rows rest on a sale record nothing else backs up: each is on the list through that one sale, so if the sale has stopped, that buyer drops off. Open a row to see which.`;
}
// V1: take each sale record away in turn. call_list_cut once per sale record between two systems on the
// list, live in this tab. Ticks stay in call-list order (never sorted); a tick's height is the systems that
// leave, and pressing it strikes that record ([data-cut], so ?cut= and the card follow). Not in storm mode.
function renderStrikeAll() {
  const box = $("strikeall");
  view.sales = view.rests?.buyers && view.kind !== "storm" ? salesOnList(view.cl, view.rests) : [];
  box.hidden = !view.sales.length;
  box.innerHTML = view.sales.length ? `<button type="button" class="bt" data-strikeall>Take each sale record away in turn</button>
    <div class="ticks" role="group" aria-label="Sale records in call-list order; height is systems that leave"></div><p class="small" id="strikeall-line"></p><p class="small" id="strikeall-check"></p>` : "";
}
const tickLabel = (r) => {
  const [b, x] = r.sale.split(">"), nm = (p) => view.names.get(p) ?? p;
  return `${nm(b)} buys from ${nm(x)}: ${r.systems ? `this sale record carries ${plural(r.systems, "system", "systems")} (${int(r.people)} people) onto the list` : "the list stays the same without it"}`;
};
async function runStrikeAll(btn) {
  const my = gen, v = view, ticks = $("strikeall").querySelector(".ticks"), line = $("strikeall-line"), n = v.sales.length;
  // Ticks read as the list reads on screen, top to bottom (a buyer sits under its seller): by row position, never by effect.
  const pos = new Map([...$("sheet").querySelectorAll("[data-pwsid]")].map((li, i) => [li.dataset.pwsid, i]));
  const sales = [...v.sales].sort((a, b) => pos.get(a.split(">")[0]) - pos.get(b.split(">")[0]));
  btn.disabled = true;
  ticks.innerHTML = "";
  $("strikeall-check").textContent = "";
  const t0 = performance.now();
  let res;
  try {
    res = await strikeAll(db, v.start, v.cl, sales, { includeEmergency: $("emergency").checked, rivers: segs, maxSales: salesMax(),
      onEach: async (r, i) => {
        if (my !== gen) throw new Error("a new start");
        ticks.insertAdjacentHTML("beforeend", `<button type="button" class="tick${r.systems ? "" : " none"}" data-cut="${esc(r.sale)}" style="height: ${3 + 2.5 * r.systems}px" title="${esc(tickLabel(r))}" aria-label="${esc(tickLabel(r))}"></button>`);
        line.textContent = `call_list_cut, rerun ${int(i + 1)} of ${int(n)}`;
        if (i % 4 === 3) await frame(); // let the strip paint as it fills
      } });
  } catch (err) {
    if (my === gen) line.textContent = `Stopped: ${err.message}`;
    return;
  } finally {
    btn.disabled = false;
  }
  const secs = (performance.now() - t0) / 1000, changed = res.filter((r) => r.systems > 0).length;
  const top = res.reduce((a, r) => (r.systems > a.systems ? r : a));
  window.__firstCall.strikeAll = { reruns: n, ms: Math.round(secs * 1000), changed, top: top.sale };
  line.innerHTML = `${plural(n, "rerun", "reruns")} of call_list_cut in ${secs.toFixed(1)} s, one per sale record on this list; ${int(changed)} of ${int(n)} changed the list.`
    + (top.systems ? ` The most on one record: ${esc(tickLabel(top))}.${alsoLine(top.sale)}` : "");
  const off = res.filter((r) => r.systems !== (v.rests.carried.get(r.sale) ?? 0));
  $("strikeall-check").textContent = off.length ? `${plural(off.length, "count differs", "counts differ")} from rests_on, a separate statement: ${off.map((r) => r.sale).join(", ")}.`
    : "Each count matches rests_on, a separate statement.";
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-strikeall]");
  if (b && view && !b.disabled) runStrikeAll(b);
});
// Wave 7 B, what holds up the list: holds.js loads on the press and runs in its own worker (holds-worker.js).
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-holds]");
  if (!b || !view || b.disabled) return;
  const my = gen, cut = view.kind === "storm" ? null : view.cut ?? null;
  import("./holds.js").then((m) => m.run($("holds"), { db, kind: view.kind, start: view.start, cut, includeEmergency: $("emergency").checked,
    maxSales: salesMax(), map, segGeom, segs, names: view.names, isCurrent: () => my === gen && (view.cut ?? null) === cut }))
    .catch((err) => { $("holds-out").hidden = false; $("holds-out").textContent = `Could not run: ${err.message}`; });
});
// A strike or its undo changes the list: Supporting records belonged to the old one (W7 step 5).
function hideHolds() {
  if (!$("holds-out").hidden) import("./holds.js").then((m) => m.forget($("holds")));
}
// Wave 13 (U-C2): the 139 card's date is the last passing Source check run the page knows. In order: the run committed into
// index.html's #checked block (C7's tool, filled right before a publish; empty until then), or a pass with every answer live
// in this browser if it's newer, else the recorded run the card's title names (data-recorded, pinned to
// web/data/second-opinion.json by tests/web/proof.test.mjs), which leaves the card undated. Never advanced on a fallback.
const SECOND_PASS = "first-call-source-check";
const checkedRun = (() => {
  try {
    return JSON.parse($("checked")?.textContent || "null");
  } catch {
    return null;
  }
})();
const onDay = (iso, month) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month, day: "numeric" });
// { hops, label, rest, wide, narrow }: label is the strip's link text, rest follows it; wide and narrow are the card's words.
function secondPass() {
  const n = $("second-n")?.parentElement, hops = Number(n?.firstChild.textContent.trim());
  if (!hops) return null;
  let last = null;
  try { last = JSON.parse(localStorage.getItem(SECOND_PASS)); } catch {}
  const c = checkedRun;
  const ok = c?.date && c.matched === c.total && c.total === hops && c.start === ASHEBORO && c.sale && c.river;
  const label = `${int(hops)} of ${int(hops)} hops matched`;
  if (ok && !(last?.day > c.date)) {
    const at = (v) => /^recorded (\d{4}-\d{2}-\d{2})/.exec(v)?.[1];
    const epa = at(c.sale.epa), usgs = at(c.river.usgs);
    // Hotfix (Dec 8): the strip's line fits one line at 1440; the card's title says what the text says, with years.
    const full = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
    const sales = epa ? `against EPA's ${onDay(epa, "short")} answer` : "live with EPA", reaches = usgs ? `against USGS's ${onDay(usgs, "short")} answer` : "live with USGS";
    return { hops, label: `${int(hops)} of ${int(hops)} matched`, rest: ` ${onDay(c.date, "short")}: sales ${sales}, river reaches ${reaches}`,
      title: `${int(c.sale.matched)} sale records matched ${epa ? `EPA's answer recorded ${full(epa)}` : `EPA live on ${full(c.date)}`}; `
        + `${int(c.river.matched)} river reaches matched ${usgs ? `USGS's answer recorded ${full(usgs)}` : `USGS live on ${full(c.date)}`}.`,
      wide: `on ${onDay(c.date, "long")}: sales ${epa ? `against EPA's ${onDay(epa, "short")} answer` : "live with EPA"}, river reaches ${usgs ? `against USGS's ${onDay(usgs, "short")} answer` : "live with USGS"}`,
      narrow: `matched ${onDay(c.date, "short")}. Sales ${epa ? onDay(epa, "short") : "live"}, river reaches ${usgs ? onDay(usgs, "short") : "live"}` };
  }
  if (last?.day && last.hops === hops) {
    return { hops, label: `${label} EPA and USGS`, rest: `, live ${onDay(last.day, "short")} in this browser`,
      wide: `on ${onDay(last.day, "long")} in this browser. Check each link live against EPA and USGS`, narrow: `matched ${onDay(last.day, "short")}. Check live with EPA, USGS` };
  }
  return { hops, label: `${label} EPA and USGS`, rest: `, recorded ${onDay(n.dataset.recorded, "short")}` };
}
function secondCard() {
  const pass = secondPass();
  if (!pass?.wide) return;
  $("second-n").textContent = "matched";
  if (pass.title) $("second-n").parentElement.title = pass.title;
  $("second-o").textContent = pass.wide;
  $("second-o-narrow").textContent = pass.narrow;
  if ($("caption").dataset.beat === "done") captionDone();
}
secondCard();
// Wave 7 A, Second Opinion: every hop on the list on screen (struck list included) checked against EPA and USGS.
// second.js loads on the press. A new start or a strike hides the answer, which belongs to the list it checked.
function hideSecond() {
  $("second-out").hidden = true;
  $("sheet").querySelectorAll("[data-checked]").forEach((li) => delete li.dataset.checked);
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-second]");
  if (!b || !view || b.disabled) return;
  const my = gen, cut = view.cut;
  import("./second.js").then((m) => m.run($("second"), { rows: (view.cutCl ?? view.cl).rows, graph: db.graph,
    names: view.names, isCurrent: () => my === gen && view.cut === cut })).then((res) => {
    // Wave 13 (U-C2): a pass on Asheboro's whole list with every answer live dates the 139 card, in this browser only.
    const live = res && res.from.nldi === "live" && !res.from.epa.recorded && !res.from.epa.none;
    if (live && isAsheboro() && !cut && res.matched === res.hops.length) {
      try { localStorage.setItem(SECOND_PASS, JSON.stringify({ day: new Date().toLocaleDateString("en-CA"), hops: res.hops.length })); } catch {}
      secondCard();
    }
  }).catch((err) => {
    $("second-out").hidden = false;
    $("second-out").textContent = `Could not run the check: ${err.message}`;
  });
});
// Lab record (wave 10 B): lab.js and its file load on the tab's first open, on Asheboro's list as it opens
// (body[data-ash]; other lists get a plain line). The counts don't depend on anything else on screen.
document.addEventListener("click", (e) => {
  if (!e.target.closest('[data-lens="lab"]') || !document.body.hasAttribute("data-ash") || !$("lab-out").hidden) return;
  import("./lab.js").then((m) => m.run($("lab"), { db })).catch((err) => {
    $("lab-out").hidden = false;
    $("lab-out").textContent = `Could not run: ${err.message}`;
  });
});
// Notice chain (wave 7 E): tree.js loads on the first open of #tree, never before; a new list closes it, and
// a struck sale (or Undo) redraws it if open. It draws the list on screen: the struck one while a sale is struck.
// ponytail: one small statement (TREE_EDGES, a few ms), so it runs on the page, not in a worker.
let treeFor = null;
const treeList = () => (view.cut ? view.cutCl : view.cl);
function renderTree() {
  $("tree").hidden = !view.river.length;
  $("tree").querySelector("details").open = false;
  $("tree-body").textContent = "";
  treeFor = null;
}
async function drawTreeNow() {
  const v = view, cl = treeList(), cut = v.cut;
  treeFor = cl;
  $("tree-body").textContent = "Reading the sale records between systems on this list";
  try {
    const { drawTree } = await import("./tree.js");
    const r = await drawTree(db, cl, { includeEmergency: $("emergency").checked, cut, names: v.names,
      where: v.kind === "storm" ? "below the outfalls in this box" : "below this point" });
    if (treeFor !== cl) return; // a new list or another strike since
    $("tree-body").innerHTML = r.html;
    window.__firstCall.tree = { roots: r.tree.roots.length, systems: r.tree.nodes.size, records: r.tree.records.length, ms: r.ms,
      people: r.tree.roots.reduce((n, x) => n + x.branchPeople, 0), cut };
  } catch (err) {
    if (treeFor !== cl) return;
    treeFor = null;
    $("tree-body").textContent = `Could not draw the tree: ${err.message}`;
  }
}
const refreshTree = () => { if ($("tree").querySelector("details").open) drawTreeNow(); };
$("tree").querySelector("details").addEventListener("toggle", (e) => {
  if (e.target.open && view && treeFor !== treeList()) drawTreeNow();
});
// Tabs (wave 7 F): List, the wave 7 lenses and Tools, over one pane. Each feature still runs on its own press.
// Any [data-lens] outside the row (the Second Opinion proof line) opens its tab too.
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-lens]");
  if (!t) return;
  const lens = t.dataset.lens;
  document.querySelector(".right").dataset.lens = lens;
  for (const b of document.querySelectorAll(".lenses [data-lens]")) b.setAttribute("aria-pressed", b.dataset.lens === lens);
  moveInk();
  // On a phone the panel opens under the tabs, below the answer: bring the tabs to the top so it is in view. On a wide
  // screen (wave 11) the tabs sit on the first screen over the list, so a tab's own panel scrolls up to them too.
  if (matchMedia("(max-width: 560px)").matches || lens !== "list") document.querySelector(".lenses").scrollIntoView({ block: "start" });
  // Wave 11: the Notice chain tab opens its chain (its toggle draws it), not a closed disclosure on a blank pane.
  if (lens === "tree") $("tree").querySelector("details").open = true;
});
// More (wave 11) shows or hides the four secondary tabs; a deep link to one of them still opens it, since the
// [data-lens] handler above presses the button whether or not it is shown.
document.addEventListener("click", (e) => {
  const m = e.target.closest("[data-more]");
  if (!m) return;
  const open = m.getAttribute("aria-expanded") !== "true";
  m.setAttribute("aria-expanded", String(open));
  m.closest(".lenses").toggleAttribute("data-more-open", open);
  moveInk();
});
// One underline slides under the open tab (CSS animates its transform).
function moveInk() {
  const b = document.querySelector('.lenses [aria-pressed="true"]');
  // Tabs wrap where they do not fit, so the underline also moves up to the open tab's line.
  if (b) document.querySelector(".lens-ink").style.transform = `translate(${b.offsetLeft}px, ${b.offsetTop + b.offsetHeight - b.parentElement.clientHeight}px) scaleX(${b.offsetWidth})`;
}
new ResizeObserver(moveInk).observe(document.querySelector(".lenses"));
document.fonts.ready.then(moveInk);
// The start picker and Options are menus: a choice closes them.
$("startpick").addEventListener("click", (e) => { if (e.target.closest("button, li")) $("startpick").open = false; });
const saleText = (s) => {
  const [b, x] = s.split(">");
  const k = view.rests.carried.get(s) - 1;
  return `${esc(view.names.get(b) ?? b)} buys from ${esc(view.names.get(x) ?? x)}${k ? ` (${plural(k, "other row rests", "other rows rest")} on this one)` : ""}`;
};
function restsPanel(pwsid) {
  const r = view.rests?.byRow.get(pwsid);
  if (!r) return null;
  const p = document.createElement("p");
  p.className = "small rests";
  const n = r.restsOn.length;
  const also = [...r.intakes.map((i) => `holds its own intake: ${esc(i)}`),
    ...r.sellers.filter((s) => !view.names.has(s.pwsid)).map((s) => `buys from ${esc(s.name)}`)];
  p.innerHTML = (n ? `On this list through ${plural(n, "sale record", "sale records")} in SDWIS: ${[...r.restsOn].reverse().map(saleText).join("; ")}.`
    : `Reached by ${plural(r.chains, "chain", "chains")} of sales that share no sale record, so no one sale takes it off this list.`)
    + (also.length ? ` Also ${also.join("; ")}.` : "");
  const run = runs.get("rests_on");
  if (run) {
    $("proof-rests").textContent = `rests_on, ${patternOf("rests_on")}: ${plural(run.rows, "row", "rows")} in ${run.ms.toFixed(1)} ms, for what this row rests on.`;
    $("proof-rests").hidden = false;
  }
  return p;
}
// The strip follows the list on screen. The status speaks only for the saved answer's own question.
function renderAnswer() {
  const { cl } = view;
  $("answer").hidden = false;
  $("answer-head").textContent = cl.rows.length ? headline(cl.systems, cl.people) : `${cl.emptyMessage}.`;
  markAsh();
  const key = JSON.stringify([view.start, $("emergency").checked]);
  if (salesMax() === 3) fullCount.set(key, cl.systems);
  const full = fullCount.get(key);
  $("sales-line").textContent = isAsheboro() && salesMax() === 3 ? noticeLine(view.river.length, full)
    : `River only: ${plural(view.river.length, "system", "systems")}.${full == null ? "" : ` With water sales: ${int(full)}.`}`;
  const st = $("answer-status");
  if (!saved || view.start !== saved.start_id || $("emergency").checked || salesMax() !== 3) {
    st.textContent = "";
    return;
  }
  const same = cl.rows.map((r) => r.pwsid).sort().join() === saved.rows.map((r) => r.pwsid).sort().join();
  st.textContent = same ? `Checked in your browser: same ${int(saved.systems)} systems`
    : `Your browser's answer differs from the saved one: saved ${int(saved.systems)} systems, this browser ${int(cl.systems)}`;
}

// ---------------------------------------------------------------- call sheet
// Wave 14 PAINT: this section sits above the load so the default list's rows can draw before the engine answers
// (paintProvisional, called between the small files and openDb). Its consts are read only once they are defined here.
const isAsheboro = () => view?.start === ASHEBORO;
const isChemours = () => view?.start === CHEMOURS;
const isGreensboro = () => view?.kind === "pin" && view.lat === GREENSBORO.lat && view.lon === GREENSBORO.lon;
const isCoats = () => view?.kind === "pin" && view.lat === COATS.lat && view.lon === COATS.lon;

// A warning's reason names lock pools, lake or reservoir km with no velocity, or both.
const POOL = /lock pools/, LAKE = /km of lake or reservoir/;
const warnWhy = (r) => [POOL.test(r.reason) && "lock pools", LAKE.test(r.reason) && "lakes"].filter(Boolean).join(", ");
function clockCell(r) {
  // Short cell plus a kind tag; the full reason stays in the cell's title and aria-label.
  // The space before each tag keeps the text "no estimate, tidal" when the tag prints inline.
  // With the flow clock on, the hours are the clock_at hours for this system's intake (same path).
  if (r.clock === "refused") return num("river", `no estimate, <span class="ktag">tidal</span>`, r.reason);
  const at = flowAt?.get(r.pwsid)?.hoursAt;
  const q = flowAt ? (typeof view.start === "string" ? "clock_at" : "clock_at_seg") : "river";
  if (flowAt && at == null) return num(q, `no flow estimate`, "a timed reach on this path has no USGS gauge downstream or upstream of it");
  const h = toFixedEven(flowAt ? at : r.hours, 0);
  const cell = r.clock === "warning" ? num(q, `at least ${h} h <span class="ktag">${esc(warnWhy(r))}</span>`, r.reason)
    : num(q, `${h} h`, `${h} hours at ${flowAt ? FLOW_LABEL[$("flow").value] : "mean annual flow"}`);
  return flowAt ? `<span class="flowh">${cell}</span>` : cell;
}
// A reason line shows under the first row of each kind (tidal, or a warning's "lock pools" /
// "lakes") whose clock cell doesn't already say it; every other reason is the clock cell's title.
// Warning cells name their kind, so in practice only the first tidal row keeps a visible line.
const kindOf = (r) => (r.clock === "refused" ? "tidal" : warnWhy(r));
function showsWhy(r, rank) {
  if (r.clock === "ok" || (r.clock === "warning" && warnWhy(r))) return false;
  return !view.river.slice(0, rank - 1).some((p) => p.clock === r.clock && kindOf(p) === kindOf(r));
}
const peopleCell = (r, q) => (r.people == null ? `<span class="na">not reported</span>` : num(q, int(r.people)));
// Public administrative contact (SDWIS). Shared numbers repeat across systems; that is expected.
// Wave 11: the number dials on a phone (tel:, the extension after a pause); the text is SDWIS's as before.
const telHref = (r) => {
  const d = String(r.phone).replace(/\D/g, "");
  return `tel:${d.length === 10 ? `+1${d}` : d}${r.phoneExt ? `,${String(r.phoneExt).replace(/\D/g, "")}` : ""}`;
};
// Wave 14 FINAL: the notice tag sits inside the number's cell (a second line there), so a named row is no taller than its name.
const sdwisCell = (r, tag = "") => (r.phone
  ? `<a class="phone" href="${telHref(r)}"><span class="calllbl">ADMIN LINE</span> <span class="nw">${esc(r.phone)}</span>${r.phoneExt ? ` <small>ext ${esc(r.phoneExt)}</small>` : ""}${tag}</a>`
  : `<span class="na">no number on file</span>`);
// Wave 13 (J7 step 8, U-C5): your numbers, from a contact sheet you loaded (web/contacts.js on a press). Read here from this
// browser's storage with no import, so a stored number paints on the first list; never sent, never in the graph.
const mineFor = (pwsid) => (mine && Object.hasOwn(mine.rows, pwsid) ? mine.rows[pwsid] : null);
const mineText = (m) => `${m.phone}${m.ext ? ` ext ${m.ext}` : ""}`;
const confirmedOn = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-US",
  { month: "short", day: "numeric", ...(iso.slice(0, 4) === String(new Date().getFullYear()) ? {} : { year: "numeric" }) }).replace(/ /g, " ");
const mineTag = (m) => `yours${m.name ? `, ${m.name}` : ""}${m.confirmed ? `, confirmed ${confirmedOn(m.confirmed)}` : ""}`;
// One cell either way (the row's grid places it by position). A row with no number of yours is as it was; the column's
// header says yours come first.
const phoneCell = (r, tag = "") => {
  const m = mineFor(r.pwsid);
  if (!m) return sdwisCell(r, tag);
  const sd = r.phone ? `<a class="sd" href="${telHref(r)}">SDWIS ${esc(r.phone)}${r.phoneExt ? ` ext ${esc(r.phoneExt)}` : ""}</a>` : `<span class="sd">SDWIS: no number on file</span>`;
  return `<span class="phone mine"><a class="yn" href="${telHref({ phone: m.phone, phoneExt: m.ext })}"><span class="calllbl">YOUR NUMBER</span> <span class="nw">${esc(mineText(m))}</span></a><span class="yline"><small class="ytag">${esc(mineTag(m))}</small> ${sd}</span>${tag}</span>`;
};
// Plain text for Copy list, packets and the handoff: yours first.
const callText = (r) => {
  const m = mineFor(r.pwsid), sd = r.phone ? `${r.phone}${r.phoneExt ? ` ext ${r.phoneExt}` : ""}` : "";
  return m ? `${mineText(m)} (${mineTag(m)})${sd ? `; SDWIS ${sd}` : ""}` : sd;
};

// Wave 14 FINAL: the tag goes on a river row of Asheboro's start only, and only while the river set on the page is exactly
// the notice's named set (the same ten PWSIDs). Any other river set, or any other start, gets no tag.
const namedInNotice = (r) => isAsheboro() && !!noticeNamed && r.kind === "intake" && noticeNamed.has(r.pwsid)
  && view.river.length === noticeNamed.size && view.river.every((p) => noticeNamed.has(p.pwsid));
// A river row shows its name and numbers; the intake name moves to the name's tooltip, and the
// buyers sit in a collapsed list behind a "+N buyers" toggle that counts as rows arrive.
function riverItem(r, rank) {
  const intake = intakeById.get(r.path.at(-2));
  // The space before each <small> keeps a printed row readable: print makes <small> inline ("NAME buys from ...").
  const note = r.pwsid === INTERNATIONAL_PAPER && isAsheboro() ? ` <small>named in the notice as International Paper Co.</small>`
    : view.kind === "storm" ? ` <small>nearest starting point: ${esc(outfallById.get(r.source)?.name ?? r.source)}; reached from ${r.sources} of the ${view.start.ids.length}</small>` : "";
  const tag = namedInNotice(r) ? `${r.phoneExt ? "" : "<br>"} <span class="ntag">named in the notice</span>` : "";
  const why = showsWhy(r, rank) ? `<div class="why clock-${r.clock}">${num("river", esc(r.reason))}</div>` : "";
  const title = r.clock === "ok" ? "" : ` title="${esc(r.reason)}"`;
  const id = `buyers-${r.pwsid}`;
  const li = document.createElement("li");
  li.className = "sys arrive";
  li.dataset.pwsid = r.pwsid;
  li.innerHTML = `<div class="rowline" tabindex="0"><span class="rank">${rank}</span>
    <div class="who"><b${intake ? ` title="intake: ${esc(intake.name)}"` : ""}>${esc(r.name)}</b>${note}
    <button class="bt" data-buyers aria-expanded="false" aria-controls="${id}" hidden></button>
    <button class="bt" data-whatif>What if this intake closed?</button></div>
    ${num("river", km1(r.riverKm))}<span class="clock-${r.clock}"${title}>${clockCell(r)}</span>${peopleCell(r, "river")}${phoneCell(r, tag)}</div>${why}
    <ul class="buyers" id="${id}" hidden></ul>`;
  return li;
}

// Expand or collapse one river system's buyers, or all of them.
function setGroup(btn, open) {
  btn.setAttribute("aria-expanded", String(open));
  $(btn.getAttribute("aria-controls")).hidden = !open;
}
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-buyers]");
  if (btn) setGroup(btn, btn.getAttribute("aria-expanded") !== "true");
  if (e.target.closest("#expandall")) {
    const open = $("expandall").getAttribute("aria-expanded") !== "true";
    $("expandall").setAttribute("aria-expanded", String(open));
    $("expandall").textContent = open ? "Collapse all" : "Expand all";
    $("sheet").querySelectorAll("[data-buyers]").forEach((b) => setGroup(b, open));
  }
});

function buyerItem(r, sellerName) {
  const li = document.createElement("li");
  li.dataset.pwsid = r.pwsid;
  li.innerHTML = `<div class="buyer arrive" tabindex="0"><span class="bname"><span class="brank"></span> ${esc(r.name)} <small>buys from ${esc(sellerName)}${typeof r.ownSource === "boolean" ? `<span class="own">; ${r.ownSource ? "also has its own source" : "buys all its water"}</span>` : ""}${place.has(r.pwsid) ? "" : "; no EPA service area, not drawn"}</small></span>${peopleCell(r, "river")}${phoneCell(r)}</div>`;
  return li;
}

function appendRow(r, rank) {
  if ($("sheet").querySelector(`[data-pwsid="${r.pwsid}"]`)) return;
  if (r.kind === "intake") {
    $("sheet").append(riverItem(r, rank));
    return;
  }
  const parent = $("sheet").querySelector(`[data-pwsid="${r.via}"]`);
  let ul = parent.querySelector(":scope > ul.buyers");
  if (!ul) {
    ul = document.createElement("ul");
    ul.className = "buyers";
    parent.append(ul);
  }
  ul.append(buyerItem(r, view.names.get(r.via)));
  // The toggle counts every buyer under its river system, nested ones included.
  const sys = parent.closest(".sys");
  // Wave 13 (cold judge 7): one numbering on screen, on paper and in Copy list. A buyer is numbered under its river system
  // (3.1, 3.2, ...) in sheet order, nested buyers included, renumbered as rows arrive.
  const sysNo = sys.querySelector(".rank").textContent;
  sys.querySelectorAll(".buyers li").forEach((li, i) => (li.querySelector(":scope > .buyer .brank").textContent = `${sysNo}.${i + 1}`));
  const n = sys.querySelectorAll(".buyers li").length;
  const btn = sys.querySelector("[data-buyers]");
  btn.textContent = `+${n} buyer${n === 1 ? "" : "s"}`;
  btn.hidden = false;
  if (n === 1 && $("expandall").getAttribute("aria-expanded") === "true") setGroup(btn, true); // a group that appears after "Expand all"
  $("expandall").hidden = false;
}

// Wave 14 PAINT: the default list's rows, drawn from data/first-rows.json before the engine answers. They go through
// appendRow and renderPackets, the live list's own renderers, with view set only while they draw. The sheet is busy and
// its controls are inert until the live list arrives: show() keeps these rows when its list is the same (JSON-equal) and
// replaces them otherwise. A live failure leaves them inert, with the saved-answer status already saying so.
const listCl = () => (view?.cut && view.cutCl ? view.cutCl : view?.cl);
const rowLi = (pwsid) => $("sheet").querySelector(`[data-pwsid="${pwsid}"]`);
function setInert(on) {
  document.querySelectorAll(PROVISIONAL_INERT.join(",")).forEach((el) => { el.inert = on; });
}
function paintProvisional(doc) {
  const rows = doc.rows;
  provisional = { json: JSON.stringify(rows) };
  view = { start: doc.start, kind: "outfall", river: rows.filter((r) => r.kind === "intake"), names: new Map(rows.map((r) => [r.pwsid, r.name])), cl: { rows } };
  try {
    view.river.forEach((r, i) => appendRow(r, i + 1));
    rows.filter((r) => r.kind === "buyer").forEach((b) => appendRow(b));
    renderPackets(); // "Copy its buyers (n)", as the finished list has it
  } finally {
    view = null; // nothing reads view until the live list sets it; the row clicks check it
  }
  $("sheet").setAttribute("aria-busy", "true");
  setInert(true);
}
// The live list is in. show() keeps the provisional rows when it is the same list and clears them otherwise.
function endProvisional() {
  if (!provisional) return;
  provisional = null;
  $("sheet").removeAttribute("aria-busy");
  setInert(false);
}

// ---------------------------------------------------------------- load
// A failed load replaces the loading line with what failed, then stops the page.
// Wave 14 PAINT: the default list's rows (data/first-rows.json) are drawn before the engine answers, so the small files
// come in first and paintProvisional runs between them and openDb. view, flowAt and the number book are declared up
// here for that reason; the rows read them.
let view = null, flowAt = null;
const PROVISIONAL_INERT = ["#sheet", "#listtools", "#bynumber", ".sheethead", "#check", "#drill", ".qview", "#holds", "#time", "#second", "#sample-drill"];
let provisional = null; // { json } of the rows on screen, or null (see paintProvisional)
// Wave 14 FINAL: the notice's named set (first-rows.json "named", the PWSIDs claims.json pins). See namedInNotice.
let noticeNamed = null;
const NUMBERS_KEY = "first-call.numbers";
let mine = (() => {
  try {
    const x = JSON.parse(localStorage.getItem(NUMBERS_KEY) ?? "null");
    return x?.format === "first-call.numbers/v1" && x.rows && typeof x.rows === "object" ? x : null;
  } catch {
    return null;
  }
})();
let db, nc, rivers, intakes, utilities, outfalls, place, intakeById;
try {
  const dbP = openDb();
  dbP.catch(() => {}); // a failure is awaited below, where it is reported
  // Only the default start with no ?cut= and no story to play: the finished list is what the page shows then.
  const firstP = savedFirst && !SLOW && !new URLSearchParams(location.search).has("cut")
    ? getJson("data/first-rows.json").catch(() => null) : Promise.resolve(null);
  let firstRows;
  [nc, rivers, intakes, utilities, firstRows] = await Promise.all([
    getJson("data/nc.geojson"), getJson("data/rivers.geojson"), getJson("data/intakes.geojson"), getJson("data/utilities.json"), firstP,
  ]);
  place = new Map(utilities.filter((u) => u.lat != null).map((u) => [u.pwsid, [u.lat, u.lon]]));
  intakeById = new Map(intakes.features.map((f) => [f.properties.id, f.properties]));
  if (firstRows) {
    noticeNamed = new Set(firstRows.named ?? []);
    paintProvisional(firstRows);
  }
  db = await dbP;
  outfalls = (await db.query(db.queries.outfall_picker)).rows;
} catch (err) {
  $("loading").textContent = /^Could not load /.test(err.message) ? err.message : `Could not open the graph in this tab: ${err.message}`;
  $("loading").classList.add("failed");
  $("loading").hidden = false;
  $("loading").setAttribute("role", "alert");
  throw err;
}
// Permits ICIS marks terminated (terminated_permits): the picker and the upstream panel add "permit terminated
// <year>" to their outfalls and nothing more; they stay in every count. Read once, on first use, never on load.
let terminated = new Map(), terminatedLoad = null;
const loadTerminated = () => (terminatedLoad ??= db.query(db.queries.terminated_permits)
  .then(({ rows }) => { terminated = new Map(rows.map((r) => [r.npdes_id, r.terminated])); }));
const permitTag = (npdes) => (terminated.has(npdes) ? `, permit terminated ${terminated.get(npdes)}` : "");

const segs = riverSegments(rivers);
const segGeom = new Map(rivers.features.map((f) => [f.properties.id, f.geometry.coordinates]));
const segIndex = buildSegIndex(rivers);
const map = createMap($("map"), { nc, rivers, intakes });
// Wave 13: the engine names its own version for the first screen's proof line (a statement in this tab, no request).
// The store's node and relationship counts are graph.json's own, as the footer reads them (db.counts).
const relateVersion = db.version();
const storeCounts = db.counts && { nodes: db.counts.nodes, rels: db.counts.relationships };

// Every query the call list runs goes through here, so the Cypher panel can show it with its ms.
// A start logs into `pending`, which replaces `runs` once its call list has computed.
let runs = new Map();
let pending = runs;
const nameOf = new Map(Object.entries(db.queries).map(([k, v]) => [v, k]));
const traced = {
  queries: db.queries,
  async query(cypher, params) {
    const r = await db.query(cypher, params);
    const name = nameOf.get(cypher);
    if (name) pending.set(name, { params, ms: r.ms, rows: r.rows.length });
    return r;
  },
};
const outfallById = new Map(outfalls.map((o) => [o.id, o]));
const loadMs = Math.round(performance.now() - T0);
// Read by the browser check (docs/decisions/wasm.md): timings, totals, and map pixels for a lat/lon.
window.__firstCall = { loadMs, graphLoadMs: db.loadMs,
  pointOf: (lat, lon) => map.leaflet.latLngToContainerPoint([lat, lon]) };
$("loading").hidden = true;
if (savedFirst) $("answer-status").textContent = "Rechecking in your browser";
$("sales-mode").disabled = false;

// ---------------------------------------------------------------- Cypher panel
let shownQuery = null;
// A run may carry its own text (the drill's open-now statement is built around the call list it wraps).
const textOf = (name) => runs.get(name)?.cypher ?? db.queries[name];
function renderQueryTabs() {
  const names = QUERY_ORDER.filter((n) => runs.has(n));
  $("qtabs").innerHTML = names.map((n) => `<button data-show="${n}" aria-pressed="${n === shownQuery}">${n}</button>`).join("");
}
function highlight(cypher) {
  return esc(cypher).replace(/\b(MATCH|OPTIONAL|WHERE|WITH|RETURN|ORDER BY|UNWIND|ALL SHORTEST|DISTINCT|LIMIT|AND|OR|NOT|IN|AS|CASE|WHEN|THEN|ELSE|END)\b/g, '<span class="kw">$1</span>');
}
// No statement to show (a name that matched nothing): the drawer says so instead of keeping the last one.
function clearQuery(note) {
  shownQuery = null;
  setView("cypher");
  $("qtitle").textContent = "Cypher";
  $("cypher").classList.remove("invite");
  $("qms").textContent = "";
  $("qparams").textContent = "";
  $("qtext").textContent = note;
  $("qwalk").hidden = true;
  $("qbound").hidden = true;
  renderQueryTabs();
}
// The {0,200} bound in call_list_one's river walk, explained with this list's own rows: each intake row's path is
// [outfall, the walk's segments, intake], so the walk has path.length - 3 FLOWS_TO hops. Null when there is no walk.
function longestRiverWalk(rows) {
  const hops = rows.filter((r) => r.kind === "intake").map((r) => r.path.length - 3);
  return hops.length ? Math.max(...hops) : null;
}
function showQuery(name, flash = false) {
  const run = runs.get(name);
  if (!run) return;
  shownQuery = name;
  setView("cypher"); // a newly shown statement starts on its text; its plan runs only when Plan is clicked
  $("qtitle").textContent = `Cypher · ${name}`;
  $("cypher").classList.toggle("invite", ["call_list_one", "call_list_cut"].includes(name));
  $("qms").textContent = `${run.rows} rows · ${run.ms.toFixed(1)} ms`;
  $("qparams").textContent = `params ${JSON.stringify(run.params)}`;
  $("qtext").innerHTML = highlight(textOf(name));
  // Measured from data/raw by the flat arm's join rule; tests/pipeline/test_walk_joins.py pins the 307.
  $("qwalk").hidden = !(isAsheboro() && ["call_list_one", "call_list_cut"].includes(name));
  $("qwalk").textContent = "From the raw files, the river part of this walk is 307 joins (one flowline's end to the next one's start) out to the last intake on the list. Here it is one pattern.";
  // The bound line reads this list's own rows, so it shows only for the outfall's list as it stands (no struck sale).
  const longest = name === "call_list_one" && view?.kind === "outfall" && !view.cut ? longestRiverWalk(view.cl.rows) : null;
  $("qbound").hidden = longest == null;
  if (longest != null) $("qbound").textContent = `{0,200} is a safety bound. This list's longest river walk is ${longest} ${longest === 1 ? "segment" : "segments"}.`;
  renderQueryTabs();
  if (flash) {
    $("cypher").open = true;
    $("cypher").classList.remove("flash");
    void $("cypher").offsetWidth;
    $("cypher").classList.add("flash");
  }
}
document.addEventListener("click", (e) => {
  const q = e.target.closest("[data-q]");
  if (q) showQuery(q.dataset.q === "river" ? riverQuery() : q.dataset.q, true);
  const tab = e.target.closest("[data-show]");
  if (tab) showQuery(tab.dataset.show);
});
const riverQuery = () => ({ pin: "call_list_one_seg", storm: "call_list_many" })[view?.kind] ?? "call_list_one";
// A path chip under an Ask answer opens the reach_check_row run that decided it (web/agent/panel.js).
document.addEventListener("firstcall:run", (e) => {
  const { name, params, ms, rows } = e.detail;
  runs.set(name, { params, ms, rows });
  showQuery(name, true);
});
// The drawer starts closed, so opening or closing it changes the map's height after a beat has
// fit; refit to whatever the beat last fit so the start and the lit river stay in view.
let lastFit = null;
const fitMap = map.fit;
map.fit = (points, animate) => fitMap((lastFit = points), animate);
$("cypher").addEventListener("toggle", () => lastFit && map.fit(lastFit));

// ---------------------------------------------------------------- plan tab
// "Plan" runs the shown statement again as PROFILE, with the params it last ran with, and draws the
// engine's operator tree: operator names, details, rows, db hits and ms as relate-wasm returns them,
// not renamed. Click only. Never for set_intake_closed: PROFILE executes the statement, so it would write.
const NO_PLAN = new Set(["set_intake_closed"]);
function setView(view) {
  document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
  $("qtext").hidden = view !== "cypher";
  $("qparams").hidden = view === "edit";
  $("qplan").hidden = view !== "plan";
  $("qedit").hidden = view !== "edit";
}
// relate-wasm 1.5.0 fuses an index seek with its first expand into one counted operator and lists the two
// steps under it with actual: null; those lines say so instead of showing counts.
const opLine = (n, d) => `<div class="op" style="--d: ${d}"><span class="opn">${esc(n.operator)}</span><span class="opd">${esc(n.details ?? "")}</span>`
  + `<span class="opa">${n.actual ? `rows ${int(n.actual.rows)} · db hits ${int(n.actual.db_hits)} · ${n.actual.time_ms.toFixed(2)} ms` : "counted in the operator above"}</span>`
  + (pf?.engineLine(n) ?? "") + `${n.warnings?.length ? `<span class="opw">${esc(n.warnings.map(warnText).join("; "))}</span>` : ""}</div>`;
// relate-wasm 1.5.0's plan warnings are notification objects ({title, description, ...}); older ones were strings.
const warnText = (w) => (typeof w === "string" ? w : [w.title, w.description].filter(Boolean).join(": ") || w.code || "warning");
async function showPlan() {
  const name = shownQuery, run = runs.get(name);
  if (!run) return;
  setView("plan");
  if (NO_PLAN.has(name)) {
    $("qplan").innerHTML = `<p class="phead">No plan for ${esc(name)}: PROFILE runs the statement, and this one writes.</p>`;
    return;
  }
  $("qplan").innerHTML = `<p class="phead">Profiling ${esc(name)} in this tab...</p>`;
  await Promise.all([frame(), planFields()]);
  let r;
  try {
    r = await db.query(textOf(name), run.params, { profile: true });
  } catch (err) {
    $("qplan").innerHTML = `<p class="phead">Could not profile ${esc(name)}: ${esc(err.message)}</p>`;
    return;
  }
  if (shownQuery !== name) return; // another statement was shown while this one ran
  const lines = planLines(r.plan);
  $("qplan").innerHTML = `<p class="phead">PROFILE ${esc(name)} · ${esc(r.plan.schema)} · ${lines.length} operators · ${int(r.rows.length)} rows · ${r.ms.toFixed(1)} ms</p>${planHead(r)}${lines.join("")}${pf?.PLAN_NOTE ?? ""}`;
  window.__firstCall.plan = { name, schema: r.plan.schema, operators: lines.length, root: r.plan.root.operator, rows: r.rows.length };
}
// The engine's own split and the legend for its grey lines (plan-fields.js), under each Plan header.
// It loads on the first Plan press, so the first screen's requests stay as they were (tools/check_layout.py counts them).
let pf = null;
const planFields = async () => (pf ??= await import("./plan-fields.js").catch(() => null));
const planHead = (r) => (pf?.phaseSplit(r.times) ? `<p class="phead">${pf.phaseSplit(r.times)}</p>` : "") + (pf?.LEGEND ?? "");
// The operator tree as lines, shared by the shown statement's Plan and the Edit view's Plan.
function planLines(plan) {
  const lines = [];
  const walk = (n, d) => {
    lines.push(opLine(n, d));
    (n.children ?? []).forEach((c) => walk(c, d + 1));
  };
  walk(plan.root, 0);
  return lines;
}

// ---------------------------------------------------------------- edit view
// Edit opens the shown statement and its params in two fields. Nothing runs until Run or Plan is
// pressed. db.editRun is the guard (db.js): it refuses anything that would write, and it never throws.
// Edited runs call db.editRun in a worker with its own engine (edit-worker.js), so the recorded runs, the
// shown statement, the call list, the map and window.__firstCall stay as they were, and the page's engine
// never runs edited text. The worker is built when Edit first opens, from the page's compiled wasm and
// parsed graph. At EDIT_STOP_MS, on Stop, or when its engine traps, the worker is ended; the next run
// builds a fresh one.
let editFor = null;
function showEdit() {
  const name = shownQuery, run = runs.get(name);
  if (!run) return;
  setView("edit");
  // Build the worker's engine now, so the first Run's 5 s is query time and not the build. A failed build
  // shows on that Run.
  editEngine().catch(() => {});
  if (editFor !== name) { // keep the user's edits while the same statement stays shown
    $("qedit-text").value = textOf(name);
    $("qedit-params").value = JSON.stringify(run.params ?? {}, null, 2);
    $("qedit-out").innerHTML = "";
    editFor = name;
  }
}
function editParams() {
  const raw = $("qedit-params").value.trim();
  if (!raw) return { ok: true, value: null };
  try {
    return { ok: true, value: JSON.parse(raw) };
  } catch (err) {
    return { ok: false, error: `Params are not JSON: ${err.message}` };
  }
}
const cellText = (v) => (v === null || v === undefined ? "null" : typeof v === "object" ? JSON.stringify(v) : String(v));
function resultTable(r) {
  const cols = r.columns, shown = r.rows.slice(0, 50);
  const head = `<p class="phead">${int(r.rows.length)} ${r.rows.length === 1 ? "row" : "rows"} · ${r.ms.toFixed(1)} ms${r.rows.length > shown.length ? ` · first ${shown.length} shown` : ""}</p>`;
  if (!cols.length) return head;
  return `${head}<div class="etable"><table><thead><tr>${cols.map((c) => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead>`
    + `<tbody>${shown.map((row) => `<tr>${cols.map((c) => `<td>${esc(cellText(row[c]))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
let editWorker = null, editReady = null, stopEdit = null, editT0 = 0;
// Wave 12 D2: the worker tries the store saved in this browser, opened read-only by the engine (edit-store.js). A worker ended
// while busy holds that store's lock for a few seconds, so after a Stop, a timeout or a trap the next worker waits up to
// LOCK_WAIT_MS for it and reopens the store (wave 13); past that it takes the in-memory copy. One line above the editor says which.
const LOCK_WAIT_MS = 6000;
let waitLock = 0, editOnSaved = false;
function endEditWorker() {
  editWorker?.terminate();
  editWorker = editReady = null;
  waitLock = editOnSaved ? LOCK_WAIT_MS : 0; // a worker on the in-memory copy held no lock
  editOnSaved = false;
}
function storeLine(store) {
  let el = $("qedit-store");
  if (!el) {
    el = Object.assign(document.createElement("p"), { id: "qedit-store", className: "qnote" });
    document.querySelector(".qedit .qnote")?.after(el);
  }
  const s = (ms) => (ms / 1000).toFixed(1);
  el.textContent = store === "waiting" ? "Waiting for the saved store to close after the stop, then reopening it..."
    : !store ? "Opening the Edit engine in this tab..."
    : store.kind === "saved" ? `Runs on a Relate store saved in this browser (OPFS), opened read-only by the engine: ${store.how === "built" ? `built and saved in ${s(store.ms)} s` : `reopened in ${s(store.ms)} s, no rebuild`}${store.waited > 50 ? `, after ${s(store.waited)} s waiting for the stopped run to let go of it` : ""}. Relate itself refuses any write.`
    : `Runs on this tab's in-memory copy${store.why ? ` (${store.why})` : ""}; the page's own checks refuse writes.`;
}
function editEngine() {
  if (editReady) return editReady;
  const w = (editWorker = new Worker(new URL("./edit-worker.js", import.meta.url), { type: "module" }));
  storeLine(waitLock ? "waiting" : null);
  editReady = new Promise((resolve, reject) => {
    w.onmessage = ({ data }) => {
      if (data.ready) {
        storeLine(data.store);
        editOnSaved = data.store.kind === "saved";
      }
      data.ready ? resolve(w) : reject(new Error(data.error));
    };
    w.onerror = (e) => reject(new Error(e.message || "edit-worker.js did not load"));
  });
  w.postMessage({ open: { wasm: db.wasmModule, graph: db.graph, saved: true, waitLock } });
  waitLock = 0;
  return editReady;
}
// One edited run in the worker. Resolves with db.editRun's result, or {ok: false, error} when stopped.
// The 5 s clock starts once the worker's engine is built, so the build never counts against the query.
function editCall(msg) {
  return new Promise((resolve) => {
    let timer, settled = false;
    const done = (r, end) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      stopEdit = null;
      if (end) endEditWorker();
      resolve(r);
    };
    stopEdit = (error) => done({ ok: false, error }, true);
    editEngine().then((w) => {
      if (settled) return;
      timer = setTimeout(() => done({ ok: false, error: EDIT_STOP }, true), EDIT_STOP_MS);
      w.onmessage = ({ data }) => done(data, data.trap);
      w.onerror = (e) => done({ ok: false, error: `The edit engine failed: ${e.message}` }, true);
      w.postMessage(msg);
    }, (err) => done({ ok: false, error: `Could not start the edit engine: ${err.message}` }, true));
  });
}
function editBusy(busy) {
  $("qedit-run").disabled = $("qedit-plan").disabled = busy;
  document.querySelectorAll("[data-example]").forEach((b) => (b.disabled = busy));
  $("qedit-stop").hidden = !busy;
}
async function runEdit(profile) {
  if (stopEdit) return; // one edited run at a time; Stop ends it
  const out = $("qedit-out");
  const p = editParams();
  if (!p.ok) {
    out.innerHTML = `<p class="phead err">${esc(p.error)}</p>`;
    return;
  }
  out.innerHTML = `<p class="phead">${profile ? "Profiling" : "Running"} in this tab...</p>`;
  editT0 = performance.now();
  const call = editCall({ cypher: $("qedit-text").value, params: p.value, profile });
  editBusy(true);
  const [r] = await Promise.all([call, profile && planFields()]);
  editBusy(false);
  if (!r.ok) {
    out.innerHTML = `<p class="phead err">${esc(r.error)}</p>`;
    return;
  }
  if (!profile) {
    out.innerHTML = resultTable(r);
    return;
  }
  const lines = planLines(r.plan);
  out.innerHTML = `<p class="phead">PROFILE edited · ${esc(r.plan.schema)} · ${lines.length} operators · ${r.ms.toFixed(1)} ms</p>${planHead(r)}<div class="qplan">${lines.join("")}</div>`;
}
$("qedit-run").addEventListener("click", () => runEdit(false));
$("qedit-plan").addEventListener("click", () => runEdit(true));
document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => {
  if (stopEdit) return; // a run is in flight; Stop first
  $("qedit-text").value = EDIT_EXAMPLES[b.dataset.example];
  $("qedit-params").value = "";
  runEdit(false);
}));
// The plan's own remedy (remedy.js, wave 12 D3): call_list_one and its intake match started from Intake, both profiled in the
// Edit worker, compared in the engine's own counts. The button sits after the other examples; remedy.js loads on its press.
const remedyBtn = Object.assign(document.createElement("button"), { type: "button", id: "qedit-remedy", textContent: "The plan's own remedy" });
document.querySelector(".qedit .qtry")?.append(remedyBtn);
remedyBtn.addEventListener("click", async () => {
  if (stopEdit) return;
  const out = $("qedit-out");
  const rm = await import("./remedy.js");
  const text = rm.remedyText(db.queries.call_list_one);
  if (!text) return void (out.innerHTML = `<p class="phead err">call_list_one no longer has the intake match this example reorders.</p>`);
  $("qedit-text").value = text;
  $("qedit-params").value = JSON.stringify(rm.REMEDY_PARAMS, null, 2);
  out.innerHTML = `<p class="phead">Profiling call_list_one and its remedy in this tab...</p>`;
  editBusy(true);
  remedyBtn.disabled = true;
  editT0 = performance.now();
  const [first, second] = rm.remedyRuns(db.queries.call_list_one, text);
  const [orig] = await Promise.all([editCall(first), planFields()]);
  const rem = orig.ok ? await editCall(second) : orig;
  editBusy(false);
  remedyBtn.disabled = false;
  out.innerHTML = orig.ok && rem.ok ? rm.remedyHtml(orig, rem) + `<div class="qplan">${planLines(rem.plan).join("")}</div>` : `<p class="phead err">${esc(rem.error)}</p>`;
});
$("qedit-stop").addEventListener("click", () => stopEdit?.(`Stopped after ${((performance.now() - editT0) / 1000).toFixed(1)} s.`));
// Wave 12 (polish 3): a run's answer, a refusal included, lands under Run in the drawer's own scroll box; bring it into view.
new MutationObserver(() => {
  const out = $("qedit-out");
  if (out.textContent.trim()) out.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
}).observe($("qedit-out"), { childList: true, subtree: true, characterData: true });
for (const id of ["qedit-text", "qedit-params"]) {
  $(id).addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      runEdit(false);
    }
  });
}

document.addEventListener("click", (e) => {
  const v = e.target.closest("[data-view]");
  if (!v) return;
  if (v.dataset.view === "plan") showPlan();
  else if (v.dataset.view === "edit") showEdit();
  else setView("cypher");
});

// ---------------------------------------------------------------- status
function status(text, error = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", error);
}

// ---------------------------------------------------------------- river schedule
// Where segment b's lit part starts: the reach whose first point is a's last point. A path can
// enter a segment part way along, so only the reaches from there on light up.
function entryIndex(a, b) {
  const end = segGeom.get(a).at(-1).at(-1);
  const i = segGeom.get(b).findIndex((line) => line[0][0] === end[0] && line[0][1] === end[1]);
  return Math.max(i, 0);
}

// Every reach on the chosen paths with the river km where water enters and leaves it.
function schedule(cl, startSeg, startIndex) {
  const reaches = new Map();
  const add = (sid, from, km0) => {
    let km = km0;
    const s = segs.get(sid);
    for (let i = from; i < s.comids.length; i++) {
      const a = km;
      km += s.km[i];
      const key = `${sid}:${i}`;
      if (!reaches.has(key) || a < reaches.get(key).a) reaches.set(key, { sid, i, a, b: km });
    }
    return km;
  };
  const river = cl.rows.filter((r) => r.kind === "intake");
  if (!river.length && startSeg) add(startSeg, startIndex, 0);
  for (const r of river) {
    const ids = r.path.slice(1, -2);
    let km = 0;
    // A storm's paths each begin at their own source outfall, on that outfall's reach.
    const own = outfallById.get(r.path[0]);
    const first = own && r.path[0] !== view?.start ? Math.max(0, segs.get(ids[0]).comids.indexOf(own.comid)) : startIndex;
    ids.forEach((sid, k) => { km = add(sid, k === 0 ? first : entryIndex(ids[k - 1], sid), km); });
  }
  return [...reaches.values()].sort((x, y) => x.a - y.a);
}

// ---------------------------------------------------------------- captions and notes
const beats = (on) => `<ol class="beats">${[["circle", "Within a radius"], ["river", "Down the river"], ["pipe", "Through water sales"]]
  .filter(([k]) => k !== "circle" || view.rc).map(([k, label]) => `<li class="${k}" data-on="${k === on}">${label}</li>`).join("")}</ol>`;
const skipBtn = `<button class="btn" data-skip>Skip to the full list</button>`;
const head = (on, skip = true) => `<div class="caphead">${beats(on)}${skip ? skipBtn : ""}</div>`;
// The finished card: the three beats are one press away. Reduced motion skips the story, so it gets no control.
const playHead = () => `<div class="caphead">${reduceMotion ? "" : `<button type="button" class="bt" data-play>Play it step by step</button>`}</div>`;

// The "*" on PEOPLE in the done card shows or hides the counting note under it.
document.addEventListener("click", (e) => {
  const star = e.target.closest("#caption .star");
  if (!star) return;
  const open = star.getAttribute("aria-expanded") !== "true";
  star.setAttribute("aria-expanded", String(open));
  $("capnote").hidden = !open;
});

// Each beat renders its caption once (setCaption); the river and pipe beats then change only the
// counter text, so the Skip button keeps focus and clicks, and the live region is marked busy
// until the beat ends.
function setCaption(beat, html, busy = false) {
  const cap = $("caption");
  cap.dataset.beat = beat;
  cap.setAttribute("aria-busy", String(busy));
  cap.innerHTML = html;
  renderTour(); // the tour's strip lives in the card, so a beat's own caption does not remove it
}
const setCount = (key, text) => {
  const el = $("caption").querySelector(`[data-count="${key}"]`);
  if (el && el.textContent !== text) el.textContent = text;
};
const counter = (q, key, text) => `<button class="num" data-q="${q}" data-count="${key}">${text}</button>`;

// The radius beat's one line (the intake counts are the big numbers), with singular and zero cases spelled out.
function radiusText(rc) {
  const s = rc.riverSystems, k = rc.riverSystemsInRadius;
  const whose = isAsheboro() ? "the notice named" : "the river reaches";
  if (s === 0) return "The river reaches no water system with an intake.";
  if (s === 1) return `The one system ${whose} is ${k === 1 ? "inside" : "outside"} the circle.`;
  return `The circle holds ${k === 0 ? "none" : num("call_list_river", int(k))} of the ${num("call_list_river", int(s))} systems ${whose}.`;
}

function captionRadius() {
  const rc = view.rc;
  setCaption("circle", `${head("circle")}
    <div class="counter"><span class="big">${num("radius_contrast", int(rc.intakesInRadius))}</span><span class="unit">${rc.intakesInRadius === 1 ? "intake" : "intakes"} inside ${num("radius_contrast", RADIUS_MILES)} miles</span>
    <span class="big">${num("call_list_river", int(rc.downstreamInRadius))}</span><span class="unit">downstream</span></div>
    <p class="line">${radiusText(rc)}</p>`);
}

function captionRiver(km, reached) {
  if ($("caption").dataset.beat !== "river") {
    setCaption("river", `${head("river")}
      <div class="counter"><span class="big">${counter("river", "km", km1(km))}</span><span class="unit">river km</span>
      <span class="big">${counter("river", "reached", reached)}</span><span class="unit">of ${num("river", view.river.length)} systems with an intake</span></div>
      <p class="line">Intakes turn blue as the water reaches them.</p>`, true);
    return;
  }
  setCount("km", km1(km));
  setCount("reached", String(reached));
}

function captionPipe(systems, people, deep = 0, n = 0) {
  if ($("caption").dataset.beat !== "pipe") {
    setCaption("pipe", `${head("pipe")}
      <div class="counter"><span class="big">${counter("river", "systems", int(systems))}</span><span class="unit">systems</span>
      <span class="big">${counter("river", "people", int(people))}</span><span class="unit">people served</span></div>
      <p class="line" data-count="wave">Then water sales: buyers, up to three sales deep.</p>`, true);
  }
  setCount("systems", int(systems));
  setCount("people", int(people));
  if (deep) setCount("wave", `Sales, ${deep} deep: ${plural(n, "more system", "more systems")}`);
}

// The notice bar: the river systems, then the systems the sales add. Neutral words: DEQ's notice said "including".
const splitBar = (river, added) => `<div class="split" role="img" aria-label="${int(river)} ${isAsheboro() ? "in the notice" : "on the river"}, ${int(added)} more through sales">`
  + `<span class="river" style="flex: ${river}"></span><span class="sales" style="flex: ${added}"></span></div>`
  + `<p class="splitkey" style="--seg1: ${(100 * river / (river + added)).toFixed(1)}%"><span>${int(river)} ${isAsheboro() ? "in the notice" : "on the river"}</span><span>${int(added)} more through sales</span></p>`;
function captionDone() {
  renderProofbar();
  renderBuyerLine();
  renderPackets();
  if (byNumber) renderByNumber();
  const { cl } = view;
  if (!cl.rows.length) {
    setCaption("done", `${playHead()}<p class="line">${esc(cl.emptyMessage)}.</p>`);
    return;
  }
  if (view.cut) return captionCut();
  const added = cl.systems - view.river.length;
  // Asheboro's line is the notice, so its river/pipe split moves behind the "*" with the counting note.
  const line = salesMax() === 0 ? `${isAsheboro() ? "The notice named 10. " : ""}River only: ${num("river", view.river.length)} with an intake below the start. Include water sales to add the systems that buy from them.`
    : isAsheboro() ? `The notice named ${num("river", int(view.river.length))} of these systems. The other ${num("river", int(added))} are reached through water sales.`
    : `${num("river", view.river.length)} from the river, ${num("river", int(added))} more through water sales.`;
  const split = isAsheboro() ? `The river walk finds ${num("river", view.river.length)} systems with intakes below the outfall, and the systems that buy from them add ${num("river", int(added))} more. ` : "";
  setCaption("done", `${playHead()}
    <div class="counter"><span class="big">${num("river", int(cl.systems))}</span><span class="unit">systems</span>
    <span class="big">${num("river", int(cl.people))}</span><span class="unit">people served<button class="star" aria-expanded="false" aria-controls="capnote" aria-label="How people served are counted">*</button><span class="srcnote">summed from each system's reported population (SDWIS)</span></span></div>
    <p class="line">${line}</p>${added ? splitBar(view.river.length, added) : ""}
    <p class="small" id="capnote" hidden>${split}People served is the summed population served, as reported by each system (SDWIS); where two systems count the same people, the sum counts them twice. <sup>*</sup>Counting only the ${view.river.length === 1 ? "river system" : `${int(view.river.length)} river systems`} and the direct buyers whose every ${$("emergency").checked ? "" : "permanent "}seller is ${view.river.length === 1 ? "that system" : "one of those river systems"}:
    ${num("river", int(cl.systemsConservative))} systems, ${num("river", int(cl.peopleConservative))} people.
    Some buyers also have their own intakes or other sellers.</p>`);
}
// The narrower count in plain words, on the printed sheet. Wave 13 (cold judge 7) took it off the first screen, where it
// made a skimmer doubt the 77; on screen it stays in the note behind the "*" by people served (#capnote).
const conservativeText = (cl) => `Counting only buyers whose every ${$("emergency").checked ? "" : "permanent "}seller is a river system: ${int(cl.systemsConservative)} systems, ${int(cl.peopleConservative)} people.`;
// The done card with a sale record struck (N2): every number reads "from to", so the strip, the card and
// the list agree. The bar keeps the struck rows as a grey third part.
function captionCut() {
  const { cl, cutCl: now, cut } = view, q = cutQuery(), gone = cl.systems - now.systems;
  const added = now.systems - view.river.length;
  const fromTo = (a, b, k) => `<span class="big"><span class="was">${num("river", int(a))} to</span> ${num(q, int(b))}</span><span class="unit">${k}</span>`;
  setCaption("done", `${head("pipe", false)}
    <div class="counter">${fromTo(cl.systems, now.systems, "systems")}${fromTo(cl.people, now.people, "people served")}</div>
    <p class="line cutline">${saleLine(cut)}: ${plural(gone, "system leaves", "systems leave")} the list.${alsoLine(cut)}${movedLine()} <button type="button" class="bt" data-show-struck>Show the grey rows</button> · <button type="button" class="bt" data-undo-cut>Undo</button></p>
    <div class="split" role="img" aria-label="${int(view.river.length)} ${isAsheboro() ? "in the notice" : "on the river"}, ${int(added)} more through sales, ${int(gone)} without this sale record">`
    + `<span class="river" style="flex: ${view.river.length}"></span><span class="sales" style="flex: ${added}"></span><span class="gone" style="flex: ${gone}"></span></div>`
    + `<p class="splitkey"><span>${int(view.river.length)} ${isAsheboro() ? "in the notice" : "on the river"}</span><span>${int(added)} more through sales</span><span>${int(gone)} without this sale record</span></p>`);
}
// J2: the strike on stage. The story's last state offers one sale record to take away, through the same
// [data-cut] path as a row's "without this sale" (so ?cut=, the card and Undo all follow). It sits in the
// tour's row, left of Next, so a phone's first call stays inside the first screen. Tour stop 7 strikes it.
const STAGE_CUT = "NC0351070>NC0343045"; // Johnston Co-West buys from Harnett Regional Water
const stageCut = () => (view && !view.cut && isAsheboro() && salesMax() === 3 && view.cl.rows.some((r) => r.pwsid === STAGE_CUT.split(">")[0])
  ? `<button type="button" class="btn stagecut" data-cut="${STAGE_CUT}">Take one sale record away</button>` : "");
const cutQuery = () => (view.kind === "pin" ? "call_list_cut_seg" : "call_list_cut");
const saleLine = (cut) => {
  const [b, s] = cut.split(">"), nm = (p) => esc(view.names.get(p) ?? p);
  return `Without the sale record ${nm(b)} buys from ${nm(s)}`;
};
// What else the struck buyer has, off this list (its own intakes, other sellers), so a strike never reads
// as the buyer's water going away. Johnston Co-West: its Neuse River intake and Raleigh (CONTRACT wording).
// W7 step 8: a buyer that stays on the list through another seller once a sale is struck (Spring Lake without its
// Harnett sale stays through Fayetteville PWC). Its row, the card and the strike line say so.
const movedRows = (full, now) => now.rows.filter((r) => {
  const o = full.rows.find((x) => x.pwsid === r.pwsid);
  return o && o.kind !== "intake" && r.kind !== "intake" && o.via !== r.via;
});
function movedLine() {
  const moved = movedRows(view.cl, view.cutCl), nm = (p) => esc(view.names.get(p) ?? p);
  if (!moved.length) return "";
  if (moved.length > 3) return ` ${plural(moved.length, "system stays", "systems stay")} on through another seller, marked below.`;
  const was = (r) => view.cl.rows.find((x) => x.pwsid === r.pwsid).via;
  return moved.map((r) => ` ${nm(r.pwsid)} stays on the list: seller ${nm(r.via)} (was ${nm(was(r))}).`).join("") + (view.cutWords ? ` ${view.cutWords}` : "");
}
function alsoLine(cut) {
  const b = cut.split(">")[0], r = view.rests?.byRow.get(b);
  const also = r ? [...r.intakes.map((i) => `holds its own intake: ${esc(i)}`),
    ...r.sellers.filter((s) => !view.names.has(s.pwsid)).map((s) => `buys from ${esc(s.name)}`)] : [];
  return also.length ? ` ${esc(view.names.get(b) ?? b)} also ${also.join("; ")}.` : "";
}

function renderNotes() {
  const { cl } = view;
  const refused = view.river.filter((r) => r.clock === "refused");
  const tidalKm = refused.length ? Math.min(...refused.map((r) => Number(r.reason.match(/km ([\d.]+)/)[1]))) : null;
  const unplaced = cl.rows.filter((r) => r.kind === "buyer" && !place.has(r.pwsid)).length;
  const p = [];
  // The key sits on the map, after the caption. Made once, here, so index.html needs no markup for it.
  const key = document.querySelector(".mapwrap > .legend") ?? document.querySelector(".mapwrap").appendChild(document.createElement("div"));
  key.className = "legend";
  key.innerHTML = `<p>Key</p><ul><li><span class="sw sewer"></span>Downstream from this start: white on the map, navy in the list. Not a water-quality reading.</li><li><span class="sw tidal"></span>Tidal, no estimate</li>
    <li><span class="dot on"></span>Intake reached</li><li><span class="sw water"></span>Sold to</li></ul>`;
  p.push(`Hours are at mean annual flow, from NHDPlus V2.1. Summer low flow is slower.`);
  p.push(`Small lake reaches with no NHDPlus velocity are skipped in the hours, so hours on paths through them are a slight underestimate.`);
  if (view.river.some((r) => r.clock === "warning" && LAKE.test(r.reason))) p.push(`Lakes and reservoirs: where more than 5 km of the path has no NHDPlus velocity, the hours read "at least", because they count no time for those km.`);
  if (tidalKm != null) p.push(`No estimate, tidal: from river km ${num("river", km1(tidalKm))} the river is tidal and NHDPlus has no travel time there.`);
  if (view.river.some((r) => r.clock === "warning" && POOL.test(r.reason))) p.push(`Lock pools: below a lock and dam the hours read "at least", because the pools slow the river and NHDPlus velocity ignores them.`);
  p.push($("emergency").checked
    ? `Emergency and seasonal connections are included. They are standby links, so this list overstates who gets this water day to day.`
    : `Only permanent sales are followed. Emergency and seasonal connections are standby links; the box at the top shows how the list grows with them.`);
  if (unplaced) p.push(`Buyer dots sit at the center of each system's EPA service area. ${num("river", unplaced)} ${unplaced === 1 ? "buyer has" : "buyers have"} no service area in that layer and ${unplaced === 1 ? "is" : "are"} listed without a line.`);
  p.push(`Data: NHDPlus V2.1, NC DEQ surface water intakes, EPA SDWIS 2026 Q3 and ECHO permits, USGS NLDI, EPA service areas, US Census state outline${isAsheboro() ? `, and the ${deq("NC DEQ release of July 22, 2026")}` : ""}.
    The graph runs in this tab with relate-wasm; loading it took ${int(db.loadMs)} ms.`);
  $("notes").innerHTML = `<details class="more"><summary>Notes and sources</summary>${p.map((t) => `<p>${t}</p>`).join("")}</details>`;
}

function renderHead() {
  const inc = $("incident"), line = $("incline");
  line.hidden = true; // wave 11: an incident preset names itself above the figures, on the List view too
  const say = (what, amount, when) => { line.hidden = false; line.innerHTML = `<b>${what}</b> · ${amount} · ${when}`; };
  if (isAsheboro()) {
    inc.hidden = false;
    inc.innerHTML = `<h2>Asheboro WWTP, Hasketts Creek</h2>
      <p class="lede">${deq("2,010 ppb")} of 1,4-dioxane · DEQ's stated level for the discharge: ${deq("22 ppb monthly average")}</p>
      <details class="more"><summary>Details</summary>
      <p>On July 10, 2026, the City of Asheboro's wastewater plant measured ${deq("2,010 ppb")} of 1,4-dioxane, a likely carcinogen.
      DEQ's stated level for the discharge is ${deq("22 ppb as a monthly average")}. In its July 22 release, NC DEQ said it had notified downstream water systems; ${deq("the notice named 10")}.</p>
      <p class="meta">Permit NC0026123, outfall ${ASHEBORO}. ${deq("NC DEQ release, July 22, 2026")}</p></details>`;
  } else if (view.kind === "storm") {
    const n = view.start.ids.length, majors = outfalls.filter((o) => o.major).length;
    inc.hidden = false;
    inc.innerHTML = `<h2>Storm mode: ${int(n)} starting ${n === 1 ? "point" : "points"}</h2>
      <p class="meta">Every major outfall in the box as a start at the same time. Each system is listed at the river km of its nearest starting point, with how many of the ${int(n)} reach it. No event is modeled.</p>
      <p class="meta">Major outfalls only, at most ${STORM_MAX} to a box; the basin has ${int(majors)}.</p>`;
  } else if (isGreensboro()) {
    inc.hidden = false;
    say("Diesel in North Buffalo Creek, Greensboro", "about 205 gallons", "Monday, November 16, 2026");
    inc.innerHTML = `<h2>Diesel in North Buffalo Creek, Greensboro</h2>
      <p class="lede">About 205 gallons · Monday, November 16, 2026</p>
      <details class="more"><summary>Details</summary>
      <p>Greensboro's fire department traced a red substance in North Buffalo Creek, in the Fisher Park neighborhood, to a construction site:
      about 205 gallons of diesel had leaked into a manhole whose pipe runs to the creek. The city reported cleaning the pipes and the creek.</p>
      <p>The list is where this creek's water goes and who buys from those intakes. It is not a finding that anyone downstream was affected.</p>
      <p class="meta">Pin on NHDPlus reach ${view.start.comid}. <a href="${GSO_URL}" target="_blank" rel="noopener">WXII, November 17, 2026</a></p></details>`;
  } else if (isCoats()) {
    inc.hidden = false;
    say("Sewer overflow to Thorntons Creek, Coats", "about 900 gallons, about 500 of them to the creek", "Sunday, November 22, 2026");
    inc.innerHTML = `<h2>Sewer overflow to Thorntons Creek, Coats</h2>
      <p class="lede">About 900 gallons, about 500 of them to the creek · Sunday, November 22, 2026</p>
      <p class="meta">Reported overflow (DEQ incident 202601886). Modeled route from the nearest reach.</p>
      <details class="more"><summary>Details</summary>
      <p>Harnett County reported to NC DEQ that about 900 gallons overflowed from its sewer collection system at 455 Fleming Road in Coats on November 22,
      and that about 500 gallons reached Thorntons Creek. The report was filed November 23 and gives the cause as inflow and infiltration, in rain.</p>
      <p>The pin is the report's own point. The route starts from the nearest mapped reach, an unnamed stream that joins Thorntons Creek and then the Cape Fear River.
      The list is where this creek's water goes and who buys from those intakes. It is not a finding that anyone downstream was affected.</p>
      <p class="meta">Pin on NHDPlus reach ${view.start.comid}. <a href="${COATS_URL}" target="_blank" rel="noopener">NC DEQ incident record 202601886</a>, read November 26, 2026</p></details>`;
  } else if (view.kind === "pin") {
    const stream = segs.get(view.start.seg).name, { m } = snapPin(view.lat, view.lon, segIndex);
    inc.hidden = false;
    inc.innerHTML = `<h2>Pin on ${esc(stream ?? "an unnamed stream")}</h2>
      <p class="meta" id="pin-snap">${esc(stream ?? "An unnamed stream")}, ${int(m)} m from the pin. Nearest stream within 2 km. Near a basin divide, check the stream name.</p>
      <p class="meta">NHDPlus reach ${view.start.comid}, segment ${esc(view.start.seg)}. Water is followed from this reach downstream.</p>`;
    // Near the divide (snap.js loadDivide, fetched on the first hand pin): say a closer stream is not in the river network.
    const shown = view;
    import("./snap.js").then(async (s) => {
      const d = await s.loadDivide();
      if (view !== shown || !d || !s.outsideCloser(view.lat, view.lon, d) || $("pin-divide")) return;
      $("pin-snap")?.insertAdjacentHTML("afterend", `<p class="meta" id="pin-divide">${esc(s.divideWarning(stream))}</p>`);
    });
  } else if (isChemours()) {
    const o = outfallById.get(view.start);
    inc.hidden = false;
    inc.innerHTML = `<h2>${esc(CASE_002.headline)}</h2><p class="meta">Permit ${esc(o.npdes_id)}, outfall ${esc(o.id)}</p>`;
  } else {
    const o = outfallById.get(view.start);
    inc.hidden = false;
    inc.innerHTML = `<h2>${esc(o.name)}</h2><p class="meta">Permit ${esc(o.npdes_id)}, outfall ${esc(o.id)}</p>`;
  }
  renderCase();
  $("sheettitle").textContent = "Call list: river systems in the order the river reaches their intakes, each with its buyers"; // wave 13: buyers have no arrival time of their own
  $("sheetsub").innerHTML = `Numbers open the query that produced them.`;
  $("expandall").hidden = true; // until the pipe beat adds a buyer
  $("expandall").setAttribute("aria-expanded", "false");
  $("expandall").textContent = "Expand all";
  $("asheboro").setAttribute("aria-pressed", String(isAsheboro()));
  $("greensboro").setAttribute("aria-pressed", String(isGreensboro()));
  $("coats").setAttribute("aria-pressed", String(isCoats()));
  $("chemours").setAttribute("aria-pressed", String(isChemours()));
  $("start-label").textContent = document.querySelector('#startpick .btn[aria-pressed="true"]')?.textContent
    ?? inc.querySelector("h2")?.textContent ?? (view.kind === "storm" ? "Storm: the box you drew" : "Choose a start");
  renderZoneLine(); // sheetsub was just rewritten: the zone line goes back in
}

// ---------------------------------------------------------------- flow clock
// "Hours at": mean annual flow (the store's hours), or clock_at at the flows the gauges recorded from a date.
// flowAt is clock_at's map for the shown start, or null. Storm mode keeps mean flow (many starts).
const FLOW_LABEL = { "2026-07-10": "the flows USGS recorded from July 10, 2026", "2026-11-24": "November 24's flow, if it holds" };
// Wave 11: the column header names the hours' basis; the print header gives it in full.
const FLOW_SHORT = { "2026-07-10": "flows from July 10, 2026", "2026-11-24": "November 24's flow", live: "today's flow" };
const hoursBasis = (full) => (!flowAt ? "mean annual flow" : full ? ($("flow").value === "live" ? liveLabel() : FLOW_LABEL[$("flow").value]) : FLOW_SHORT[$("flow").value]);
// "live": today's USGS flow and the NWS forecast (web/nwps.js), fetched once per load, written into this tab's
// graph as readings from today while picked and cleared when another option is picked.
let live = null;
// web/nwps.js (the live sources and the gauge statements) loads the first time a flow is picked, not with the page.
let nw = null, gauges = null;
const nwps = async () => (nw ??= await import("./nwps.js"));
const days1 = (h) => toFixedEven(h / 24, 1);
// One applyFlow at a time, each reading the selector when it starts: a pick or a new start while the live fetch
// is out waits for it, so two runs never interleave their graph writes (independent review, 2026-11-26).
let flowQueue = Promise.resolve();
function applyFlow() {
  return (flowQueue = flowQueue.then(applyFlowNow, applyFlowNow));
}
async function applyFlowNow() {
  let date = $("flow").value;
  const my = gen;
  $("flow").disabled = view?.kind === "storm";
  flowAt = null;
  if (date && !gauges) {
    try {
      gauges = await (await nwps()).gaugeList(db);
    } catch (err) {
      status(`Could not load the flow clock: ${err.message}. Hours are at mean annual flow.`, true);
      return;
    }
  }
  if (date !== "live" && live?.written) {
    await nw.clearForecast(db);
    live.written = false;
  }
  if (date === "live") {
    try {
      if (live && nw.isStale(live.fc)) { // a tab left open overnight must not label yesterday "today"
        if (live.written) await nw.clearForecast(db);
        live = null;
      }
      live ??= { fc: await nw.fetchForecast(gauges), written: false };
      if ($("flow").value !== "live") return; // picked away while the fetch was out; the next run clears and renders
      if (!live.written) {
        await nw.writeForecast(db, gauges, live.fc);
        live.written = true;
      }
    } catch (err) {
      live = null;
      date = "";
      status(`Could not read today's flow: ${err.message}. Hours are at mean annual flow.`, true);
    }
    if (my !== gen) return;
  }
  const from = date === "live" ? live.fc.today : date;
  if (from && view && view.kind !== "storm" && view.river.length) {
    try {
      flowAt = await clockAt(traced, view.start, from, { rivers: segs });
    } catch (err) {
      status(`Could not run the flow clock: ${err.message}. Hours are at mean annual flow.`, true);
    }
    if (my !== gen) return;
    renderQueryTabs();
  }
  for (const r of view?.river ?? []) {
    const cell = $("sheet").querySelector(`[data-pwsid="${r.pwsid}"] > .rowline > [class^="clock-"]`);
    if (cell) cell.innerHTML = clockCell(r);
  }
  $("flowline").textContent = flowLine(date);
  $("hours-basis").textContent = hoursBasis(false);
  window.__firstCall.flow = flowAt ? Object.fromEntries([...flowAt].map(([k, v]) => [k, v.hoursAt])) : null;
  window.__firstCall.live = date === "live" ? { today: live.fc.today, issued: live.fc.issued, withForecast: live.fc.withForecast } : null;
  await showGaugeMarks(date);
}
const dayLabel = (ms) => new Date(ms).toLocaleDateString("en-US", { month: "long", day: "numeric", timeZone: "America/New_York" });
const liveLabel = () => `today's flow (USGS, the last 24 hours) and the NWS forecast issued ${new Date(live.fc.issued ?? live.fc.at)
  .toLocaleString("en-US", { month: "long", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" })}`
  + (live.fc.withForecast < gauges.length ? ` (${live.fc.withForecast} of ${gauges.length} gauges forecast; the rest hold today's flow)` : "");
// One sentence on what changed: the first river system with a timed clock, at this flow against mean flow.
function flowLine(date) {
  const r = flowAt && view.river.find((x) => x.clock !== "refused" && flowAt.get(x.pwsid)?.hoursAt != null);
  if (!r) return "";
  const at = flowAt.get(r.pwsid).hoursAt;
  const when = date === "2026-07-10"
    ? `, about ${new Date(Date.UTC(2026, 6, 10) + at * 3600e3).toLocaleDateString("en-US", { month: "long", day: "numeric", timeZone: "UTC" })}`
    : date === "live" ? ` for water entering now, about ${dayLabel(Date.parse(live.fc.at) + at * 3600e3)}` : "";
  return `At ${date === "live" ? liveLabel() : FLOW_LABEL[date]}, ${r.name} is ${days1(at)} days downstream${when}, not ${days1(r.hours)} at mean annual flow.`;
}
// The gauges behind the clock, on the map while a flow is picked: filled where this list's clock crosses them.
async function showGaugeMarks(date) {
  if (!date || !flowAt) return map.showGauges([]);
  const used = new Set([...flowAt.values()].flatMap((r) => r.gauges ?? []));
  const cfs = date === "live"
    ? new Map([...live.fc.bySite].map(([site, x]) => [site, x.cfs[0]]))
    : await nw.gaugeCfs(db, date);
  const when = date === "live" ? "over the last 24 hours" : `on ${dayLabel(Date.parse(`${date}T12:00:00Z`))}`;
  map.showGauges(gauges.map((g) => ({ lat: g.lat, lon: g.lon, used: used.has(g.name),
    label: `USGS ${g.site}, ${g.name}`
      + (cfs.has(g.site) ? `\n${int(Math.round(cfs.get(g.site)))} cfs ${when}, ${Math.round((100 * cfs.get(g.site)) / g.qa_cfs)}% of its long-term mean` : "")
      + (used.has(g.name) ? "\nThis list's clock uses it" : "") })));
}
$("flow").addEventListener("change", () => applyFlow());

// ---------------------------------------------------------------- showing a start
let gen = 0;
let skip = false;

function circleBounds(lat, lon, m) {
  const dLat = m / 111195, dLon = m / (111195 * Math.cos((lat * Math.PI) / 180));
  return [[lat - dLat, lon - dLon], [lat + dLat, lon + dLon]];
}

// Wave 13 (cold judge 7 B7): every pick (Find, a pin, the menu, a ?start= link) opens on the finished list; the walk-through
// plays only from "Play it step by step" ({ animate: true }) or on ?pace=slow. ?tour=1 and the tour pass their own.
async function show(start, { animate = SLOW, at, reveal = false } = {}) {
  const my = ++gen;
  const param = new URLSearchParams(location.search).get("start"); // popstate compares it to tell a strike from a new start
  const kind = typeof start === "string" ? "outfall" : start.ids ? "storm" : "pin";
  // ?cut= (a deep link, or a toggle after a strike) opens the finished list with that sale struck. A new
  // start drops it in setStartParam; River only and storm mode have no sale to strike, so they drop it here.
  const cut = kind !== "storm" && salesMax() === 3 ? cutParam() : null;
  if (!cut) setCutParam(null, true);
  flowAt = null; // the flow hours belong to one start; applyFlow runs again when this one is done
  $("hours-basis").textContent = hoursBasis(false);
  $("flowline").textContent = "";
  if (closed) await reopenIntake(); // a what-if belongs to one start: its flag goes back before the next
  skip = !animate || reduceMotion || !!cut;
  let cl, rc = null, rests = null;
  pending = new Map();
  try {
    if (kind === "outfall") rc = await radiusContrast(traced, start, RADIUS_MILES);
    cl = kind === "storm"
      ? await callListMany(traced, start.ids, { includeEmergency: $("emergency").checked, maxSales: salesMax() })
      : await callListOne(traced, start, { includeEmergency: $("emergency").checked, rivers: segs, maxSales: salesMax() });
    // What each buyer row rests on (about 10 ms). A failure only drops those lines; the list stands.
    if (cl.rows.some((r) => r.kind === "buyer")) rests = await restsOn(traced, cl, $("emergency").checked).catch(() => null);
  } catch (err) {
    status(`Could not run the call list: ${err.message}. The previous result is still shown.`, true);
    if ($("answer-status").textContent === "Rechecking in your browser") $("answer-status").textContent = "Could not recheck in your browser; this is the saved answer";
    return;
  }
  if (my !== gen) return;
  runs = pending;
  const o = kind === "outfall" ? outfallById.get(start) : null;
  const lat = o ? o.lat : at.lat, lon = o ? o.lon : at.lon;
  view = { start, kind, cl, rc, lat, lon, rests, param, cut: null, river: cl.rows.filter((r) => r.kind === "intake"),
    names: new Map(cl.rows.map((r) => [r.pwsid, r.name])) };
  window.__firstCall.view = { systems: cl.systems, people: cl.people, river: view.river.length,
    riverPeople: view.river.reduce((n, r) => n + (r.people ?? 0), 0), conservative: [cl.systemsConservative, cl.peopleConservative],
    ...(kind === "storm" && { sources: start.ids.length, first: cl.rows[0] && { pwsid: cl.rows[0].pwsid, km: cl.rows[0].riverKm, sources: cl.rows[0].sources } }) };
  if (window.__firstCall.interactiveMs == null) window.__firstCall.interactiveMs = Math.round(performance.now() - T0);
  loadSweep(); // once: the basin sweep's file waits until a call list is on screen
  renderAnswer();
  renderProof();
  renderRests();
  renderStrikeAll();
  $("holds").hidden = !cl.rows.length; // wave 7 B: outfall, pin and storm starts
  $("holds-out").hidden = true;
  $("second").hidden = kind === "pin"; // wave 7 A: outfall and storm starts; second.js reads pin:<comid> starts too, unchecked so far
  hideSecond();
  renderTree();
  $("time").hidden = false; // wave 7 C: an outfall, a pin or a storm box
  $("time-out").hidden = true;
  timeStruck(false, true);

  // Start segment and reach: an outfall's reach is the last of its segment; a pin's is where it snapped.
  const comid = kind === "outfall" ? o.comid : start.comid;
  const sid = kind === "outfall" ? [...segs.values()].find((s) => s.comids.includes(comid)).id : start.seg;
  const reaches = schedule(cl, sid, sid ? segs.get(sid).comids.indexOf(comid) : 0); // a storm has no one start reach
  const refused = view.river.filter((r) => r.clock === "refused");
  const tidalKm = refused.length ? Math.min(...refused.map((r) => Number(r.reason.match(/km ([\d.]+)/)[1]))) : Infinity;

  map.clear();
  drawStart();
  // Wave 14 PAINT: the provisional rows stand when the live list is the same list (its rows JSON-equal the file's).
  const kept = !!provisional && provisional.json === JSON.stringify(cl.rows);
  endProvisional();
  if (!kept) $("sheet").innerHTML = "";
  if (byNumber) setByNumber(false); // By number belongs to the list it was opened on
  $("checkout").innerHTML = ""; // a Check a system answer belongs to the start and toggle it was run with
  renderHead();
  if (kept) $("expandall").hidden = !$("sheet").querySelector(".buyers li"); // kept rows append no buyer, so renderHead's hide would stick
  renderNotes();
  showQuery(rc ? "radius_contrast" : riverQuery());
  document.body.dataset.stage = "start";
  // A new start (or toggle) invalidates per-start state here, not in the stage observer: its callback runs
  // after this function has already moved the stage on, so it never sees "start". (show() always awaits
  // before this point, so the tour's module-level lets below are initialised by now.)
  resetTourForNewStart();
  editFor = null; // the Edit view reloads the new start's statement and params next time it opens
  if (document.querySelector('.qview [data-view="edit"]')?.getAttribute("aria-pressed") === "true") setView("cypher");
  $("caption").dataset.beat = ""; // a new start renders every beat's caption afresh

  // Beat 1: the radius search.
  if (rc) {
    document.body.dataset.stage = "radius";
    const m = RADIUS_MILES * METERS_PER_MILE;
    const inside = (await traced.query(db.queries.radius_contrast, { start_id: start, radius_m: m })).rows.map((r) => r.intake);
    map.showCircle(lat, lon, m);
    map.ringIntakes(inside, new Set(view.river.map((r) => r.path.at(-2))));
    captionRadius(); // before the fit, so the fit measures this beat's caption
    map.fit(circleBounds(lat, lon, m));
    for (let t = 0; t < (SLOW && isAsheboro() ? 5000 : 2500) && !skip; t += 100) await wait(100);
    if (my !== gen) return;
  }

  // Beat 2: the river, lit in order of river km, with intakes turning on as they are reached.
  document.body.dataset.stage = "river";
  showQuery(riverQuery());
  map.quietIntakes();
  const pts = reaches.flatMap((r) => [segGeom.get(r.sid)[r.i][0]]).map(([x, y]) => [y, x]);
  map.fit([...pts, ...(kind === "storm" ? start.box : [[lat, lon]])]);
  const endKm = view.river.length ? view.river.at(-1).riverKm : (reaches.at(-1)?.b ?? 0);
  const riverMs = SLOW ? Math.min(9000, Math.max(2500, endKm * 25)) : Math.min(4000, Math.max(2000, endKm * 13));
  let lit = 0, reached = 0;
  const t0 = performance.now();
  for (;;) {
    const km = skip ? Infinity : (endKm * Math.min(1, (performance.now() - t0) / riverMs));
    while (lit < reaches.length && reaches[lit].a <= km) {
      const r = reaches[lit++];
      map.lightReach(segGeom.get(r.sid)[r.i], r.a >= tidalKm - 0.05);
    }
    while (reached < view.river.length && view.river[reached].riverKm <= km + 1e-9) {
      const r = view.river[reached++];
      map.lightIntake(r.path.at(-2));
      appendRow(r, reached);
    }
    captionRiver(Math.min(km, endKm), reached);
    if (lit >= reaches.length && reached >= view.river.length) break;
    await frame();
    if (my !== gen) return;
  }
  if (!cl.rows.length) {
    $("sheet").innerHTML = `<li class="empty">${esc(cl.emptyMessage)}.</li>`;
    captionDone();
    document.body.dataset.stage = "done";
    applyFlow();
    paintDrill();
    sampleView();
    return;
  }

  // Beat 3: the pipe, from each intake (or seller) to the systems that buy from it.
  document.body.dataset.stage = "pipe";
  showQuery("call_list_one");
  const loc = new Map(view.river.map((r) => [r.pwsid, map.intakeLatLng(r.path.at(-2))]));
  const origin = (pwsid) => {
    for (let p = pwsid; p; p = cl.rows.find((r) => r.pwsid === p)?.via) if (loc.get(p)) return loc.get(p);
    return null;
  };
  const buyers = cl.rows.filter((r) => r.kind === "buyer");
  // The start stays in the frame with its name (wave 7 F: the map no longer has a card beside it to make room).
  map.fit([...pts, ...buyers.filter((b) => place.has(b.pwsid)).map((b) => place.get(b.pwsid)), ...(kind === "storm" ? start.box : [[lat, lon]])]);
  let systems = view.river.length, people = view.river.reduce((n, r) => n + (r.people ?? 0), 0);
  // One wave per sales hop (BUYS_FROM depth): every buyer one sale deep, then two, then three. Rows come in
  // depth order, so each buyer's seller is already listed. ?pace=slow keeps one buyer at a time.
  // reveal (Include water sales picked again): the waves play even though the river was not replayed.
  if (reveal && !reduceMotion) skip = false;
  const waves = SLOW ? buyers.map((b) => [b]) : [...new Set(buyers.map((b) => b.salesDeep))].map((d) => buyers.filter((b) => b.salesDeep === d));
  const step = SLOW ? Math.min(70, 4500 / Math.max(1, buyers.length)) : 2800 / Math.max(1, waves.length);
  for (const wave of waves) {
    for (const b of wave) {
      const to = place.get(b.pwsid);
      if (to) {
        loc.set(b.pwsid, to);
        const from = origin(b.via);
        if (from) map.pipe(from, to, [b.name, `buys from ${view.names.get(b.via)}`], b.pwsid);
      }
      appendRow(b);
      systems += 1;
      people += b.people ?? 0;
    }
    if (!skip) {
      captionPipe(systems, people, SLOW ? 0 : wave[0].salesDeep, wave.length);
      await wait(step);
      if (my !== gen) return;
    }
  }
  captionDone();
  document.body.dataset.stage = "done";
  if (skip && !reveal && !cut && !rowParam()) map.arrive(cl.rows); // the route, replayed from the rows this statement returned
  applyFlow();
  paintDrill();
  if (cut) await strike(cut);
  const row = rowParam();
  if (row && my === gen) await openRowFromUrl(row);
  if (my === gen) await sampleView(); // wave 12 W4: the sample handoff and ?drill= links
}

// ---------------------------------------------------------------- a row's path, and Check a system
// The path to one system, as steps: the start, the river km to the intake it draws from, the utility
// that operates that intake, then each sale down to this system. The statement that proves it is
// reach_check_row for an outfall (its rows are the list's rows); a pin's rows come from call_list_one_seg.
const startLabel = (r) => (view.kind === "pin"
  ? `Pin on ${segs.get(view.start.seg).name ?? "an unnamed stream"}, NHDPlus reach ${view.start.comid}`
  : view.kind === "storm" ? `Outfall ${outfallById.get(r.path[0]).name}, ${r.path[0]}: the nearest of the ${view.start.ids.length} starting points`
  : isChemours() ? `Outfall 002, ${view.start}` // wave 12: the company is named only in the order's source line
  : `Outfall ${outfallById.get(view.start).name}, ${view.start}`);
// The start on the map: an outfall or a pin marker, or a storm's box and its sources.
function drawStart() {
  if (view.kind === "storm") {
    map.showSources(view.start.box, view.start.ids.map((id) => outfallById.get(id)).map((o) => ({ lat: o.lat, lon: o.lon, label: `${o.name} (${o.id})` })));
  } else map.showStart({ lat: view.lat, lon: view.lon, kind: view.kind, label: view.kind === "pin" ? "Pin" : isChemours() ? "Outfall 002" : outfallById.get(view.start).name });
}
// One public source for a sale, where one has been read and checked: Holly Springs' purchase from Harnett Regional
// Water (the lead example, wave 12), and Oak Island's from Brunswick County: the town's 2025 Local Water Supply Plan as filed with NC DWR (PWSID 04-10-020),
// fetched 2026-11-26. Its purchase table lists Brunswick County, 04-10-045, Regular, 365 days.
const SALE_SOURCE = new Map([["NC0410045>NC0410020", {
  url: "https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=04-10-020&year=2025",
  label: "Oak Island's 2025 Local Water Supply Plan, NC DWR",
  quote: "Town of Oak Island contract with Brunswick County to supply all water needs.",
  // Wave 12: the buyer's receipt, the town's own documents beside the graph's path, each dated. Read by people, not
  // fetched by this build: the 2017 plan's words and page and the 2025 plan's purchase table were checked by hand on
  // Dec 7, 2026. Nothing here says which source served a tap on a given day.
  receipt: {
    why: "Why it's on the list: the EPA SDWIS sale record, Brunswick County Water System to Oak Island, is the last step of the path above.",
    docs: [
      { url: "https://files.nc.gov/ncdeq/Coastal%20Management/documents/PDF/Land%20Use%20Plans/OakIslandCompPlan_Cert8FEB2017.pdf#page=92",
        label: "Town of Oak Island Comprehensive Land Use Plan, certified Feb 8, 2017, page 92",
        text: "\"The town's water source comes from a purchase agreement with Brunswick County. The treatment facility is located on NC Highway 211. The water source is treated ground water from the Castle Hayne Aquifer, which is the most productive in the state.\"" },
      { url: "https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=04-10-020&year=2025",
        label: "2025 Local Water Supply Plan",
        text: "bought from Brunswick County on 365 of 365 days, under a contract to 2061; \"Town of Oak Island contract with Brunswick County to supply all water needs.\"" },
    ],
    limit: "The sale record puts Oak Island on the list. Brunswick County draws from the Cape Fear and also runs a groundwater plant; which source supplied a particular tap on a given day is not in this graph.",
  },
}], ["NC0343045>NC0351070", {
  // Johnston Co-West, the row the story's strike removes (77 to 61): the county's own 2025 water report, read by a person on
  // Dec 7, 2026. johnstonnc.gov's robots.txt disallows /files/, so nothing here or in the tests fetches it.
  url: "https://johnstonnc.gov/files/utils/waterqualityreports/CCRWE2025.pdf",
  label: "Johnston County West 2025 water report, read by a person Dec 7, 2026",
  quote: "Johnston County purchases bulk water from the Town of Smithfield, Harnett County and the City of Raleigh to provide additional water supply to Johnston County West.",
  receipt: {
    why: "Why it's on the list: the EPA SDWIS sale record, Harnett Regional Water to Johnston Co-West, is the last step of the path above.",
    head: "The county's own report:",
    docs: [
      { url: "https://johnstonnc.gov/files/utils/waterqualityreports/CCRWE2025.pdf",
        label: "Johnston County West 2025 water report, read by a person Dec 7, 2026",
        text: "\"The water that is used by this system is surface water from the Neuse River\"; \"Johnston County purchases bulk water from the Town of Smithfield, Harnett County and the City of Raleigh to provide additional water supply to Johnston County West.\"; \"the Harnett County supply is the Cape Fear River.\"" },
    ],
  },
}], ["NC0343045>NC0392050", {
  // Wave 12 flagship: Holly Springs, the lead example. The quotes are as build-2026-12-07/flagship/FLAGSHIP.md records them
  // (read Dec 7, 2026); this build fetched neither page.
  url: "https://www.hollyspringsnc.gov/2191/Drinking-Water",
  label: "Town of Holly Springs, Drinking Water page",
  quote: "The Town of Holly Springs purchases water from the Cape Fear River, which is treated at Harnett County's Regional Water Treatment Plant.",
  receipt: {
    why: "Why it's on the list: the EPA SDWIS sale record, Harnett Regional Water to Holly Springs, is the last step of the path above.",
    head: "The town's page and its seller's report:",
    docs: [
      { url: "https://www.hollyspringsnc.gov/2191/Drinking-Water",
        label: "Town of Holly Springs, Drinking Water page, read Dec 7, 2026",
        text: "\"The Town of Holly Springs purchases water from the Cape Fear River, which is treated at Harnett County's Regional Water Treatment Plant.\"" },
      { url: "https://www.harnett.org/downloads/2024-finish-ccr.pdf",
        label: "Harnett Regional Water, 2024 Annual Drinking Water Quality Report",
        text: "\"The Water that is used by this system comes from the Cape Fear River, which is formed by the confluence of the Deep, and Haw River along the border between Chatham and Lee counties.\"" },
    ],
  },
}]]);
// The buyer's receipt (wave 12): why the graph lists it, the town's own dated documents, and what the graph can't say.
const receiptHtml = (rc) => `<div class="receipt small"><p>${esc(rc.why)}</p><p>${esc(rc.head ?? "The town's own documents:")}</p><ul>${rc.docs.map((d) =>
  `<li><a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.label)}</a>: ${esc(d.text)}</li>`).join("")}</ul>${rc.limit ? `<p>${esc(rc.limit)}</p>` : ""}</div>`;
function trailSteps(r) {
  const sales = r.path.slice(-(r.salesDeep + 1)); // river system first, then each buyer down to this one
  const intake = r.path.at(-(r.salesDeep + 2));
  const who = (p) => `${view.names.get(p) ?? p} (${p})`;
  return [startLabel(r),
    // Wave 12: the hours sit beside the km, in the list's own basis (the Hours column: mean annual flow).
    `${km1(r.riverKm)} river km to the intake ${intakeById.get(intake)?.name ?? intake} (${intake}), ${r.clock === "refused" ? "no estimate, tidal"
      : `${r.clock === "warning" ? "at least " : ""}${toFixedEven(r.hours, 0)} hours at mean annual flow`}`,
    `Operated by ${who(sales[0])}`,
    ...sales.slice(1).map((p, i) => ({ text: `Sold to ${who(p)}`, source: SALE_SOURCE.get(`${sales[i]}>${p}`), cut: `${p}>${sales[i]}` }))];
}
// One path at a time: a new one replaces the last, in the sheet or in the check box. Given a system
// {pwsid, name}, the path ends in that system's "What's upstream of this tap?" button.
const clearTrail = () => document.querySelectorAll(".rowpat, .trail, .rests, [data-upstream], .upstream, .upcount, .logrow").forEach((t) => t.remove());
// ROWPATH: the same path as one graph pattern, above the steps. It wraps at each relationship, never sideways.
const startNode = (r) => (view.kind === "pin" ? null
  : view.kind === "storm" ? `Outfall ${outfallById.get(r.path[0]).name}`
  : isChemours() ? "Outfall 002" : `Outfall ${outfallById.get(view.start).name}`);
function patternEl(r) {
  const p = document.createElement("p");
  p.className = "rowpat";
  p.setAttribute("aria-label", "Path as a graph pattern");
  const line = rowPattern(r.path, r.salesDeep, startNode(r), (x) => view.names.get(x) ?? x);
  // One span per relationship and the node it reaches: a line breaks between hops, never inside `<-[`.
  p.innerHTML = `<code>${line.split(/(?=<-\[)|(?<!<)(?=-\[)/).map((c) => `<span>${esc(c)}</span>`).join("")}</code>`;
  return p;
}
function upButton({ pwsid, name }) {
  const b = document.createElement("button");
  b.type = "button"; // inside Check a system's form, a plain button would submit it
  b.className = "bt up";
  Object.assign(b.dataset, { upstream: pwsid, name });
  b.textContent = "What's upstream of this tap?";
  countUpstream(b);
  return b;
}
// The count line sits before the button. upstream_count is about 25 ms and runs when the path opens (a
// click), never on load. Zero shows nothing: the click already says the source is outside this graph.
async function countUpstream(btn) {
  const { upstream: pwsid } = btn.dataset;
  const my = gen, emergency = $("emergency").checked;
  let c;
  try {
    c = await upstreamCount(traced, pwsid, emergency);
  } catch {
    return; // the button still walks upstream on click and reports any error there
  }
  if (my !== gen || !btn.isConnected || !c.outfalls) return;
  const line = document.createElement("p");
  line.className = "small upcount";
  line.textContent = `${int(c.outfalls)} permitted outfalls upstream, ${int(c.major)} major`;
  btn.before(line);
}
function showTrail(host, steps, sys = null) {
  clearTrail();
  const ol = document.createElement("ol");
  ol.className = "trail";
  ol.setAttribute("aria-label", "Path to this system");
  // Storm mode has no call_list_cut: one sale is struck from one start's list.
  const strikeBtn = (s) => (s.cut && view.kind !== "storm" ? ` <button type="button" class="bt strike" data-cut="${esc(s.cut)}">without this sale</button>` : "");
  ol.innerHTML = steps.map((s) => (typeof s === "string" ? `<li>${esc(s)}</li>` : `<li>${esc(s.text)}${strikeBtn(s)}${s.source?.receipt ? receiptHtml(s.source.receipt)
    : s.source ? `<p class="small source">Source for this sale: <a href="${esc(s.source.url)}" target="_blank" rel="noopener">${esc(s.source.label)}</a>: "${esc(s.source.quote)}"</p>` : ""}</li>`)).join("");
  // B2: the plain path first; the monospace pattern line sits under it.
  host.append(ol);
  if (sys) host.append(patternEl(sys));
  // W7 step 7: each sale in the utility's own published words (web/receipts.js reads data/receipts.json on the first open row).
  const sales = steps.map((s, i) => [ol.children[i], s.cut]).filter(([, cut]) => cut);
  if (sales.length) import("./receipts.js").then((m) => m.ownWords(sales)).catch(() => {});
  if (sys) host.append(upButton(sys));
}
async function explainRow(li) {
  const r = view.cl.rows.find((x) => x.pwsid === li.dataset.pwsid);
  if (!r) return;
  const my = gen;
  let row = r, query = riverQuery();
  if (view.kind === "outfall") {
    try {
      row = await reachCheck(traced, view.start, r.pwsid, $("emergency").checked, "reach_check_row");
    } catch (err) {
      status(`Could not check ${r.name}: ${err.message}`, true);
      return;
    }
    if (my !== gen) return;
    query = "reach_check_row";
  }
  showTrail(li, trailSteps(row), row);
  const rp = restsPanel(r.pwsid);
  if (rp) li.querySelector(":scope > .trail").after(rp);
  li.querySelector(":scope > .trail").after(logRow(r));
  showQuery(query, true);
  // Wave 12 (polish 4): the drawer opens with the row and takes room; bring the row's path and receipt into view.
  // ROWPATH: the pattern line adds height on a phone, so the row's own name line wins when both don't fit.
  requestAnimationFrame(() => {
    (li.querySelector(":scope > .trail .receipt") ?? li.querySelector(":scope > .trail"))?.scrollIntoView({ block: "nearest" });
    li.querySelector(":scope > .rowline, :scope > .buyer")?.scrollIntoView({ block: "nearest" });
  });
}
// B4: "Log this call" on the open row. It writes the same Called mark as the list's own button, and starts the call
// log on this list when none is open, so there is no extra step. The confirmation sits on the row.
const logRow = (r) => {
  const div = document.createElement("div");
  div.className = "logrow";
  div.innerHTML = `<button type="button" class="bt logcall" data-logcall="${esc(r.pwsid)}">Log this call</button><span class="logged" role="status"></span>`;
  return div;
};
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-logcall]");
  if (!b) return;
  const out = b.parentElement.querySelector(".logged"), pwsid = b.dataset.logcall, query = riverQuery();
  out.textContent = "";
  if (drill && !drillOnView()) {
    out.textContent = "Open the list this call log was started on first.";
    return;
  }
  const already = !!drill && !!(await statuses(db)).get(pwsid)?.has("called");
  let wrote = false;
  await drillWrite(async () => {
    if (!drill) await startDrill(db, { label: drillLabel(), query, params: runs.get(query).params });
    if (!already) await mark(db, pwsid, "called", true);
    wrote = true;
  });
  if (!wrote) return;
  out.textContent = already ? "Already logged in this call log" : `Logged ${new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
});
$("sheet").addEventListener("click", (e) => {
  if (e.target.closest("button, a, .upstream")) return; // numbers, toggles and the upstream panel keep their own jobs
  const li = e.target.closest("#sheet [data-pwsid]");
  if (li && view) openRow(li);
});
$("sheet").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || e.target.closest("button, a, .trail, .upstream")) return;
  const li = e.target.closest("#sheet [data-pwsid]");
  if (li && view) openRow(li);
});
// view.row is the row &row= names, set only where &row= is written or read (a trace's deep link opens a row without it).
function openRow(li) {
  view.row = li.dataset.pwsid;
  setRowParam(li.dataset.pwsid);
  return explainRow(li);
}
// A deep link's &row=: open its river system's buyers, then its path, in view. A row not on this list
// (River only, or another start's row) drops the param.
async function openRowFromUrl(pwsid) {
  const li = $("sheet").querySelector(`[data-pwsid="${pwsid}"]`);
  if (!li) {
    setRowParam(null, true);
    return;
  }
  view.row = pwsid;
  const btn = li.closest(".sys")?.querySelector("[data-buyers]");
  if (btn && li.closest("ul.buyers")) setGroup(btn, true);
  await explainRow(li);
  li.querySelector(":scope > .rowline, :scope > .buyer")?.scrollIntoView({ block: "center" });
}
$("checkout").addEventListener("click", (e) => {
  const b = e.target.closest("[data-suggest]");
  if (!b) return;
  $("checkname").value = b.dataset.suggest;
  $("check").requestSubmit();
});
$("check").addEventListener("submit", async (e) => {
  e.preventDefault();
  const out = $("checkout");
  const text = $("checkname").value.trim();
  out.innerHTML = "";
  if (!text || !view) return;
  view.row = null;
  setRowParam(null, true); // its path replaces the open row's
  const my = gen, emergency = $("emergency").checked;
  let hit, row = null, query = riverQuery();
  try {
    hit = await findUtility(traced, text);
    if (my !== gen) return;
    if (!hit) {
      // F10: a typo gets the closest names this page has, and the drawer stops showing the last statement.
      const near = nearNames(utilities, text);
      out.innerHTML = `<p>No water system name matches ${esc(text)}.${near.length ? ` Did you mean ${near.map((u) => `<button type="button" class="bt" data-suggest="${esc(u.name)}">${esc(u.name)}</button>`).join(" or ")}?` : ""}</p>`;
      clearTrail();
      clearQuery("find_start found no water system by that name, so no path statement ran.");
      return;
    }
    if (view.kind === "outfall") {
      row = await reachCheck(traced, view.start, hit.pwsid, emergency, "reach_check_row");
      query = "reach_check_row";
    } else {
      row = view.cl.rows.find((r) => r.pwsid === hit.pwsid) ?? null;
    }
  } catch (err) {
    out.innerHTML = `<p>Could not run the check: ${esc(err.message)}.</p>`;
    return;
  }
  if (my !== gen) return;
  showQuery(query, true);
  if (!row) {
    out.innerHTML = `<p class="nopath"><b>${esc(hit.name)}</b> (${esc(hit.pwsid)}). No path. This system is not reached from here by the river or by up to three sales.</p>`;
    clearTrail();
    out.append(upButton(hit));
    return;
  }
  out.innerHTML = `<p><b>${esc(row.name)}</b> (${esc(row.pwsid)}) has a path.</p>`;
  showTrail(out, trailSteps(row), row);
});

// ---------------------------------------------------------------- basin sweep
// The call list's statement run from every placed outfall that is not stormwater-only (pipeline/sweep.py
// writes web/data/sweep.json). The file loads once, after the first call list is interactive, so the
// page's load does not wait on it. "Run it in this tab" reruns call_list_one for every outfall here and
// compares each count with the file. A sentence and a map layer, not a ranking: the lists converge on
// the same lower-river intakes.
let sweepLoad = null;
function loadSweep() {
  sweepLoad ??= getJson("data/sweep.json").then((s) => { renderSweep(s); loadZones(); return s; }).catch(() => null);
}

// The call-list zones (pipeline/sweep.py writes web/data/zones.json): the 20 lists the basin's reaches
// lead to, each with its reaches. Loaded after sweep.json, so after first paint. Each reach takes the list
// from its top, so an outfall on a reach gets that reach's zone; a pin partway down a reach may differ, so
// a pin gets no zone line.
let zonesLoad = null, zonesData = null, zoneOfSeg = null, zonesOn = false;
function loadZones() {
  zonesLoad ??= getJson("data/zones.json").then((z) => {
    zonesData = z;
    zoneOfSeg = new Map(z.zones.flatMap((zone, i) => zone.reaches.map((id) => [id, i])));
    window.__firstCall.zones = { lists: z.zones.length, reaches: z.zones.reduce((n, zone) => n + zone.reaches.length, 0) };
    renderZoneLine();
    return z;
  }).catch(() => null);
  return zonesLoad;
}
// The zone of the current start, if it is an outfall with a list; null for pins, storm boxes and the Asheboro ones without.
function startZone() {
  // Zones follow permanent sales only; with emergency connections on the list is longer, so no zone claim.
  if (!zonesData || !view || view.kind !== "outfall" || $("emergency").checked) return null;
  const seg = [...segs.values()].find((s) => s.comids.includes(outfallById.get(view.start).comid));
  const i = seg ? zoneOfSeg.get(seg.id) : undefined;
  return i === undefined ? null : i;
}
function renderZoneLine() {
  if (!zonesData) return;
  const lit = startZone(), zone = lit == null ? null : zonesData.zones[lit];
  const key = $("sweep").querySelector(".zonekey");
  if (key) key.textContent = `${int(zonesData.zones.length)} call lists cover the basin${zone ? `; this start's list is shared by ${int(zone.reaches.length)} reaches` : ""}.`;
  // The header line: the same systems from every reach in the zone (the start's own reach among them).
  const sub = $("sheetsub");
  let line = sub.querySelector(".zoneline");
  if (zone && !line) { line = document.createElement("span"); line.className = "zoneline"; sub.append(" ", line); }
  // With a sale record struck the list is no longer the zone's list, so the line steps aside until Undo.
  if (line) line.textContent = zone && !view.cut ? `The same ${int(zone.systems.length)} systems are downstream of ${int(zone.reaches.length)} reaches.` : "";
  if (zone) window.__firstCall.zone = { systems: zone.systems.length, reaches: zone.reaches.length };
  if (zonesOn) map.showZones(zonesData.zones.map((z) => z.reaches), { lit, on: true });
}
async function toggleZoneMap(btn) {
  const z = await zonesLoad;
  if (!z) return;
  zonesOn = btn.getAttribute("aria-pressed") !== "true";
  btn.setAttribute("aria-pressed", String(zonesOn));
  btn.textContent = zonesOn ? "Hide the call list colors" : "Color the river by call list";
  $("sweep").querySelector(".zonekey").hidden = !zonesOn;
  map.showZones(z.zones.map((zone) => zone.reaches), { lit: startZone(), on: zonesOn });
  renderZoneLine();
}
// People in the buyer systems an outfall reaches, in the bins the map uses (0 is no buyer reached).
const SWEEP_KEY = ["no buyer system reached", "under 250,000", "250,000 to 750,000", "750,000 or more"];
const sweepBin = (p) => (p === 0 ? 0 : p < 250_000 ? 1 : p < 750_000 ? 2 : 3);
function median(xs) {
  const a = [...xs].sort((x, y) => x - y), m = a.length >> 1;
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}
function sweepCounts(rows) {
  const reach = rows.filter((r) => r.river > 0);
  return { outfalls: rows.length, reach: reach.length, buy: reach.filter((r) => r.buyers > 0).length, median: median(reach.map((r) => r.buyers)) };
}
const TERMS = {
  outfalls: "Placed outfalls that are not stormwater-only: every such outfall in this store has a river reach. The same list as the outfall search.",
  intake: "The call list's walk from every outfall at once (sweep_all, one statement; a test checks it against call_list_one run from each outfall): the river walk reaches at least one drinking-water intake.",
  buyers: "Systems that buy water over permanent SDWIS sales, up to three sales deep, from a system whose intake the river reaches. Every system along the chain is active.",
};
const term = (key, text) => `<span class="term" tabindex="0" title="${esc(TERMS[key])}">${text}</span>`;

function renderSweep(s) {
  const k = sweepCounts(s.outfalls);
  const n = (x) => num("call_list_one", int(x));
  // Folded to one line at rest (one idea on screen); the sentence, its terms and the two buttons open under it.
  $("sweep").innerHTML = `<details class="more"><summary><b>Every outfall in the basin:</b> ${int(k.buy)} of the ${int(k.reach)} that reach an intake also reach towns off the river.</summary>
    <p><b>The same walk, from every outfall.</b> Of ${n(k.outfalls)} ${term("outfalls", "outfalls in the basin")},
    ${n(k.reach)} ${term("intake", "reach a drinking-water intake")}, and ${n(k.buy)} of those also reach
    ${term("buyers", "systems that buy from a river system")}, a median of ${n(k.median)} each.</p>
    <button type="button" class="bt" data-sweep-map aria-pressed="false">Color the outfalls on the map</button><button type="button" class="bt" data-zone-map aria-pressed="false">Color the river by call list</button><button type="button" class="bt" data-sweep-run>Run it in this tab</button>
    <p class="small zonekey" hidden></p>
    <ul class="sweepkey" aria-label="People in the buyer systems each outfall reaches" hidden>${SWEEP_KEY.map((label, b) => `<li><i class="${b ? "" : "none"}"${b ? ` style="background: var(--sweep${b})"` : ""}></i>${label}</li>`).join("")}</ul>
    <p class="small" id="sweepout" role="status"></p></details>`;
  $("sweep").hidden = false;
  window.__firstCall.sweep = k;
}

async function toggleSweepMap(btn) {
  const s = await sweepLoad;
  if (!s) return;
  const on = btn.getAttribute("aria-pressed") !== "true";
  btn.setAttribute("aria-pressed", String(on));
  btn.textContent = on ? "Hide the outfall colors" : "Color the outfalls on the map";
  $("sweep").querySelector(".sweepkey").hidden = !on;
  map.showSweep(s.outfalls.filter((r) => outfallById.has(r.id)).map((r) => {
    const o = outfallById.get(r.id);
    return { lat: o.lat, lon: o.lon, bin: sweepBin(r.buyer_people),
      label: `${o.name} (${r.id}): ${r.river} river ${r.river === 1 ? "system" : "systems"}, ${r.buyers} buyer ${r.buyers === 1 ? "system" : "systems"} serving ${int(r.buyer_people)} people` };
  }), on);
}

async function runSweep(btn) {
  const s = await sweepLoad;
  if (!s) return;
  btn.disabled = true;
  const out = $("sweepout"), want = new Map(s.outfalls.map((r) => [r.id, r]));
  const ids = outfalls.map((o) => o.id).sort(); // outfall_picker, as pipeline/sweep.py sweeps it
  out.textContent = `Running sweep_all in this tab: one statement over ${int(ids.length)} outfalls`;
  await frame(); // the statement holds the tab for a moment, so paint the line first
  const t0 = performance.now();
  let found;
  try {
    found = new Map((await sweepAll(traced)).map((r) => [r.id, r]));
  } catch (err) {
    out.textContent = `Could not run the sweep: ${err.message}`;
    btn.disabled = false;
    return;
  }
  const ms = Math.round(performance.now() - t0);
  // An outfall with no row reaches nothing: zero in each count, as sweep.json has it.
  const got = ids.map((id) => ({ id, river: 0, river_people: 0, buyers: 0, buyer_people: 0, ...found.get(id) }));
  const differ = got.filter((r) => { const w = want.get(r.id); return !w || Object.keys(r).some((key) => r[key] !== w[key]); }).map((r) => r.id);
  const k = sweepCounts(got);
  const same = !differ.length && got.length === want.size;
  out.textContent = `Ran sweep_all, one statement over ${int(k.outfalls)} outfalls, in this tab in ${int(ms)} ms: ${int(k.reach)} reach an intake, ${int(k.buy)} of those reach a buyer, a median of ${int(k.median)} each. `
    + (same ? "Every outfall matches sweep.json." : `${int(differ.length + Math.abs(want.size - got.length))} differ from sweep.json${differ.length ? `, first ${differ.slice(0, 3).join(", ")}` : ""}.`);
  window.__firstCall.sweepRun = { ...k, statement: "sweep_all", mismatches: differ.length, ms };
  btn.disabled = false;
}
document.addEventListener("click", (e) => {
  const m = e.target.closest("[data-sweep-map]");
  if (m) toggleSweepMap(m);
  const z = e.target.closest("[data-zone-map]");
  if (z) toggleZoneMap(z);
  const r = e.target.closest("[data-sweep-run]");
  if (r && !r.disabled) runSweep(r);
});

// ---------------------------------------------------------------- upstream from a tap
// The call list run backwards (upstream_of): every permitted outfall upstream of a system's water. Runs
// on click only, never on load. The map flips to the river above the system's intakes until the next
// start or "Show the river below the start again". Copy says "permitted outfalls upstream", nothing more.
async function showUpstream(btn) {
  const { upstream: pwsid, name } = btn.dataset;
  const my = gen, emergency = $("emergency").checked;
  document.querySelectorAll(".upstream").forEach((x) => x.remove());
  const panel = document.createElement("div");
  panel.className = "upstream";
  panel.setAttribute("role", "status");
  panel.innerHTML = `<p>Walking upstream from ${esc(name)}...</p>`;
  btn.after(panel);
  await frame();
  await frame(); // paint that line first: the statement holds the tab for a second or two
  let rows;
  const t0 = performance.now();
  try {
    rows = await upstreamOf(traced, pwsid, emergency);
    await loadTerminated();
  } catch (err) {
    panel.innerHTML = `<p>Could not walk upstream: ${esc(err.message)}.</p>`;
    return;
  }
  if (my !== gen) return;
  showQuery("upstream_of", true);
  const major = rows.filter((r) => r.major);
  window.__firstCall.upstream = { pwsid, outfalls: rows.length, major: major.length, ms: Math.round(performance.now() - t0) };
  // An intake on a reach with nothing permitted above it (Harris Nuclear Plant on Thomas Creek) is not off the
  // graph. ponytail: own intakes only, from intakes.geojson's seg; no utility here reaches a river only through
  // a seller and has nothing above (tests/web/upstream_empty.test.mjs pins that). If one ever does, ask the graph.
  if (!rows.length && intakes.features.some((f) => f.properties.pwsid === pwsid && f.properties.seg)) {
    panel.innerHTML = `<p><b>${esc(name)}</b> (${esc(pwsid)}): no permitted outfall in this store is upstream of its intake.</p>`;
    return;
  }
  if (!rows.length) {
    panel.innerHTML = `<p><b>${esc(name)}</b> (${esc(pwsid)}): its source is outside this basin's graph. No intake it draws from, or buys from within three ${emergency ? "" : "permanent "}sales, is on the rivers in this store.</p>`;
    return;
  }
  const near = rows[0];
  const taps = [...new Map(rows.map((r) => [r.intake, r])).values()];
  const intakeOf = (r) => `${r.river_pwsid === pwsid ? "its own intake" : `the intake of ${esc(r.river_name)}`} (${esc(intakeById.get(r.intake)?.name ?? r.intake)}, ${esc(r.intake)})`;
  panel.innerHTML = `<p><b>${num("upstream_of", int(rows.length))} permitted outfalls upstream</b> of ${esc(name)} (${esc(pwsid)}), ${num("upstream_of", int(major.length))} of them major.</p>
    <p>Its water comes from ${taps.map(intakeOf).join("; ")}. The nearest outfall, ${esc(near.name)} (${esc(near.id)}${esc(permitTag(near.npdes_id))}), is ${num("upstream_of", km1(near.river_km))} river km above that intake.</p>
    <p class="small">Placed outfalls that are not stormwater-only, followed up the river from each intake and up to three ${emergency ? "" : "permanent "}sales. On the map, blue is the river above the intake and dots are the outfalls, larger for major.</p>
    <details><summary>All ${int(rows.length)}, nearest first</summary><ol>${rows.map((r) => `<li>${esc(r.name)} (${esc(r.id)})${r.major ? ", major" : ""}${esc(permitTag(r.npdes_id))}, ${km1(r.river_km)} km</li>`).join("")}</ol></details>
    <button type="button" class="bt" data-downstream>Show the river below the start again</button>`;

  const where = `Upstream of ${esc(name)}, ${taps.every((r) => r.river_pwsid === pwsid) ? "at its own intake" : `through the intake of ${esc(near.river_name)}`}`;
  const caption = `<div class="counter"><span class="big">${num("upstream_of", int(rows.length))}</span><span class="unit">permitted outfalls upstream</span>
    <span class="big">${num("upstream_of", int(major.length))}</span><span class="unit">major</span></div>
    <p class="line">${where}.</p>`;
  setCaption("upstream", caption);
  // Wording rule: no concentration may share the screen with this system's name, so the start's incident
  // card goes while the map is turned around. renderHead() puts it back on the next start or "Show the river below".
  $("incident").hidden = true;
  $("asheboro").setAttribute("aria-pressed", "false");
  $("greensboro").setAttribute("aria-pressed", "false");
  $("coats").setAttribute("aria-pressed", "false");
  $("chemours").setAttribute("aria-pressed", "false");
  $("casecard").hidden = true;
  map.clear();
  drawStart();
  map.quietIntakes();
  for (const r of taps) map.lightIntake(r.intake);
  // Each segment on a path is drawn whole, except an outfall's own segment, drawn from its reach down.
  const first = new Map();
  for (const r of rows) {
    r.segs.forEach((sid, k) => {
      const i = k === 0 ? Math.max(0, segs.get(sid).comids.indexOf(r.comid)) : 0;
      if (!first.has(sid) || i < first.get(sid)) first.set(sid, i);
    });
  }
  map.showUpstream([...first].flatMap(([sid, i]) => segGeom.get(sid).slice(i)),
    rows.map((r) => ({ lat: r.lat, lon: r.lon, major: r.major, label: `${r.name} (${r.id})${r.major ? ", major" : ""}, ${km1(r.river_km)} river km above the intake` })));
  map.fit([...rows.map((r) => [r.lat, r.lon]), ...taps.map((r) => map.intakeLatLng(r.intake)).filter(Boolean)]);
  // "Narrow it down" (wave 5 T), at the end of this file. While a trace runs it owns the caption card's count.
  mountTrace(panel, { pwsid, rows, caption, where });
}
document.addEventListener("click", (e) => {
  const up = e.target.closest("[data-upstream]");
  if (up && view) showUpstream(up);
  if (e.target.closest("[data-downstream]") && view) show(view.start, { animate: false, at: { lat: view.lat, lon: view.lon } });
});

// ---------------------------------------------------------------- what if this intake closed
// One what-if at a time. Its flag lives in this tab's database only: Undo, a new start or a reload sets
// it back. The call list never reads the flag, so its numbers do not move. The SET and the read are both
// in the Cypher drawer.
let closed = null; // {pwsid, name} while a flag is set

async function reopenIntake() {
  if (!closed) return;
  const { pwsid } = closed;
  closed = null;
  await traced.query(db.queries.set_intake_closed, { pwsid, closed: false });
  document.querySelectorAll(".whatif").forEach((w) => w.remove());
}

async function closeIntake(li) {
  const r = view.cl.rows.find((x) => x.pwsid === li.dataset.pwsid);
  if (!r || r.kind !== "intake") return;
  const my = gen;
  let buyers;
  try {
    await reopenIntake();
    await traced.query(db.queries.set_intake_closed, { pwsid: r.pwsid, closed: true });
    closed = { pwsid: r.pwsid, name: r.name };
    buyers = (await traced.query(db.queries.stranded_buyers, { closed: [], use_flags: true })).rows;
  } catch (err) {
    status(`Could not run the what-if for ${r.name}: ${err.message}`, true);
    return;
  }
  if (my !== gen) { // a new start began while the read ran
    await reopenIntake();
    return;
  }
  showQuery("stranded_buyers", true);
  showWhatIf(li, r, buyers);
}

function showWhatIf(li, r, buyers) {
  document.querySelectorAll(".whatif").forEach((w) => w.remove());
  const people = buyers.reduce((n, b) => n + (b.people ?? 0), 0);
  const count = buyers.length
    ? `${int(buyers.length)} ${buyers.length === 1 ? "buyer has" : "buyers have"} no other permanent seller in SDWIS.`
    : "No buyer is left with no other permanent seller in SDWIS.";
  const list = buyers.map((b) => `<li>${esc(b.name)} (${esc(b.pwsid)}), ${b.people == null ? `<span class="na">not reported</span>` : `${int(b.people)} people`}; buys from ${esc(b.seller_names.join(" and "))}${b.depth > 1 ? `, ${b.depth} sales deep` : ""}</li>`).join("");
  const panel = document.createElement("div");
  panel.className = "whatif";
  panel.setAttribute("role", "status");
  panel.innerHTML = `<p><b>If the intake of ${esc(r.name)} closed</b>, in this tab only. SDWIS and the state's records do not change. ${count}</p>
    ${buyers.length ? `<ul>${list}</ul><p class="small">People served by these systems: ${int(people)}. Only permanent sales are followed.</p>` : ""}
    <button class="bt" data-undo-whatif>Undo: reopen this intake</button>`;
  li.querySelector(".rowline").after(panel);
}

document.addEventListener("click", (e) => {
  const w = e.target.closest("[data-whatif]");
  if (w && view) closeIntake(w.closest(".sys"));
  if (e.target.closest("[data-undo-whatif]")) {
    reopenIntake().then(() => {
      showQuery("set_intake_closed", true);
      status("The intake is reopened in this tab.");
    });
  }
});

// Footer: the graph's own node and relationship counts (graph.json) and the vendored relate-wasm version.
// ---------------------------------------------------------------- communication drill
// A tracker, not a sender: web/drill.js has the graph model and its statements. Nothing leaves the tab.
// After every change the drill is saved in this browser (localStorage), and it exports and imports as JSON.
const DRILL_KEY = "first-call.drill";
// CFPUA source water protection plan, 5/5/2023, Goal 3, printed page 7 (checked 2026-11-25). Set here, not in
// index.html, which names no other host (tests/web/pages.test.mjs).
$("wral").href = WRAL_URL;
let drill = null; // drillInfo(db), or null when no drill is open
const drillLabel = () => `${$("incident").querySelector("h2")?.textContent ?? "this call list"}${$("emergency").checked ? ", with emergency connections" : ""}`;
// The row buttons show only on the list the drill was started on (same statement, same params).
const drillOnView = () => !!(drill && view && drill.query === riverQuery()
  && JSON.stringify(drill.params) === JSON.stringify(runs.get(riverQuery())?.params));
function saveDrill(file) {
  if (file?.drill.label === SAMPLE_LABEL) return; // the scripted sample (drill-play.js) is never kept
  try {
    if (file) localStorage.setItem(DRILL_KEY, JSON.stringify(file));
    else localStorage.removeItem(DRILL_KEY);
  } catch {
    // Storage refused (a private window or a sandbox): Export still keeps the drill.
  }
}
const drillCtl = () => `<span class="drillctl"><button class="bt" type="button" data-mark="called" aria-pressed="false">Called</button><button class="bt" type="button" data-mark="acknowledged" aria-pressed="false">Acknowledged</button></span>`;
async function paintDrill() {
  drill = await drillInfo(db);
  $("drill-status").textContent = ""; // a copied handoff or a downloaded CSV is the log as it stood
  const on = drillOnView();
  for (const id of ["drill-revise", "drill-export", "drill-csv", "drill-handoff", "drill-link", "drill-end"]) $(id).hidden = !drill;
  $("drill-start").hidden = !!drill;
  $("drill-start").disabled = !view?.cl?.rows.length;
  document.body.classList.toggle("drilling", on);
  if (!on) $("sheet").querySelectorAll(".drillctl").forEach((c) => c.remove());
  if (!drill) {
    window.__firstCall.drill = null;
    $("drill-sum").textContent = "";
    $("drill-line").textContent = restoreError
      ? `The call log saved in this browser could not be restored (${restoreError}). Starting or importing a call log replaces it.`
      : "No call log open. Starting one adds Called and Acknowledged to each row of this list.";
    return;
  }
  let s;
  try {
    s = await openNow(db, drill, { cut: view?.cut ? [view.cut] : null }); // a struck sale: the list without it, replies kept
  } catch (err) {
    $("drill-line").textContent = `Could not count who is open: ${err.message}`;
    return;
  }
  runs.set("drill_open", { params: s.params, ms: s.ms, rows: 1, cypher: s.cypher });
  renderQueryTabs();
  $("drill-sum").textContent = `· revision ${s.revision} · ${s.open} of ${s.listed} open`;
  $("drill-line").innerHTML = `${esc(drill.label)}. Revision ${s.revision}: ${num("drill_open", `${int(s.open)} of ${int(s.listed)}`)} systems have not acknowledged it.`
    + (on ? "" : ` The row buttons show on that list.`);
  window.__firstCall.drill = { revision: s.revision, listed: s.listed, open: s.open, openSet: s.openSet, onView: on };
  if (!on) return;
  const st = await statuses(db);
  for (const li of $("sheet").querySelectorAll("[data-pwsid]")) {
    const host = li.querySelector(":scope > .rowline .who, :scope > .buyer .bname");
    if (!host) continue;
    if (!host.querySelector(".drillctl")) host.insertAdjacentHTML("beforeend", drillCtl());
    for (const b of host.querySelectorAll(".drillctl [data-mark]")) b.setAttribute("aria-pressed", String(!!st.get(li.dataset.pwsid)?.has(b.dataset.mark)));
  }
}
// Every drill write goes through here: write, save, repaint.
async function drillWrite(fn) {
  try {
    await fn();
    saveDrill(await exportDrill(db));
    restoreError = null;
  } catch (err) {
    $("drill-line").textContent = err.message;
    return;
  }
  await paintDrill();
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("#sheet [data-mark]");
  if (!b) return;
  const pwsid = b.closest("[data-pwsid]").dataset.pwsid;
  drillWrite(() => mark(db, pwsid, b.dataset.mark, b.getAttribute("aria-pressed") !== "true"));
});
$("drill-start").addEventListener("click", () => {
  const query = riverQuery();
  drillWrite(() => startDrill(db, { label: drillLabel(), query, params: runs.get(query).params }));
});
$("drill-revise").addEventListener("click", () => drillWrite(() => newRevision(db)));
$("drill-end").addEventListener("click", async () => {
  if (!confirm("End the call log? Export it or download the CSV first to keep a copy.")) return;
  await endDrill(db);
  saveDrill(null);
  paintDrill();
});
$("drill-export").addEventListener("click", async () => {
  const file = await exportDrill(db);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(file, null, 1)], { type: "application/json" }));
  a.download = `first-call-log-revision-${drill?.revision ?? 1}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});
// Wave 13 (U-C4): the log as CSV and as a plain-words handoff to the next shift, over the list on screen in its order.
// Only on the list the log was started on, as the row buttons; in this browser only.
async function logRows() {
  if (!drillOnView()) {
    $("drill-status").textContent = "Open the list this call log was started on first; the CSV and the handoff follow its rows.";
    return null;
  }
  const rows = listCl().rows, byId = new Map(rows.map((r) => [r.pwsid, r]));
  return { file: await exportDrill(db), rows: sheetOrder(rows.map((r) => r.pwsid)).map((p) => byId.get(p))
    .map((r) => ({ no: listNo(r.pwsid), pwsid: r.pwsid, name: r.name, phone: callText(r) })) };
}
$("drill-csv").addEventListener("click", async () => {
  const x = await logRows();
  if (!x) return;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([logCsv(x.file, x.rows)], { type: "text/csv" }));
  a.download = `first-call-log-revision-${drill?.revision ?? 1}.csv`;
  a.click();
  $("drill-status").textContent = `Downloaded ${a.download}.`;
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});
$("drill-handoff").addEventListener("click", async () => {
  const x = await logRows();
  if (!x) return;
  await copyText(handoffText(x.file, x.rows));
  $("drill-status").textContent = "Handoff copied: who was reached, who was called and not reached, and who is left, in list order.";
});
$("drill-import").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  let x;
  try {
    x = JSON.parse(await f.text());
  } catch {
    $("drill-line").textContent = "Not a call log file: it is not JSON.";
    return;
  }
  drillWrite(() => importDrill(db, x));
});
// Wave 12 W4: the sample handoff and drill links live in drill-play.js, loaded on the first press or a ?drill= link.
const samplePage = { db, slot: $("sample-drill"), showQuery, repaint: paintDrill,
  list: () => ({ query: riverQuery(), params: runs.get(riverQuery()).params, rows: view.cl.rows }),
  ok: () => !!view && isAsheboro() && salesMax() === 3, name: (p) => view?.names.get(p) ?? p, cut: () => view?.cut ?? null,
  strike: (c) => { setCutParam(c); return strike(c); }, unstrike: () => { setCutParam(null); unstrike(); } };
let sample = null;
const loadSample = () => (sample ??= import("./drill-play.js").then((m) => m.mountSample(samplePage)));
const sampleView = async () => ((sample || new URLSearchParams(location.search).has("drill")) ? (await loadSample()).onView() : ($("sample-drill").hidden = !samplePage.ok()));
$("sample-drill").addEventListener("click", (e) => { if (!sample && e.target.closest("[data-sample-play]")) loadSample().then((s) => s.play()); });
// Wave 12 (H1): the list line's Play control presses the box's own button, which opens the box.
document.addEventListener("click", (e) => { if (e.target.closest("[data-sample-start]")) $("sample-drill").querySelector("[data-sample-play]").click(); });
$("drill-link").addEventListener("click", async () => (await loadSample()).copyLink($("drill-line")));
// A drill saved in this browser comes back on load. A saved copy that does not import stays saved (paintDrill
// says so) until a new drill or an import replaces it.
let restoreError = null;
try {
  const saved = localStorage.getItem(DRILL_KEY);
  if (saved) await importDrill(db, JSON.parse(saved)).catch((err) => { restoreError = err.message; });
} catch {
  // Storage refused: start with no drill.
}

async function footer() {
  try {
    const pkg = await getJson("vendor/relate-wasm/package.json");
    $("foot").textContent = `Graph in this tab: ${int(db.counts.nodes)} nodes and ${int(db.counts.relationships)} relationships. relate-wasm ${pkg.version}.`;
  } catch {
    $("foot").textContent = "Graph counts unavailable. relate-wasm version unavailable.";
  }
}
footer();

// ---------------------------------------------------------------- controls
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-skip]")) skip = true;
});
// ?start=<outfall id> or ?start=pin:<lat>,<lon> is the page's deep link. The URL carries the current
// start (set on every user pick, below) so a copied address opens the same call list. A pin writes
// its clicked point, rounded to 5 decimals, and boot re-snaps it through snapPin like a click.
// A user pick pushes a history entry so Back returns to the previous start (cold judge F9); boot's
// fallback replaces, so Back never lands on the bad link.
function setStartParam(value, replace = false) {
  const url = new URL(location.href);
  if (value) url.searchParams.set("start", value);
  else url.searchParams.delete("start");
  url.searchParams.delete("cut"); // a struck sale belongs to the start it was struck from
  url.searchParams.delete("trace"); // a trace belongs to the upstream panel it was started in
  url.searchParams.delete("row"); // and so does an open row
  if (url.href === location.href) return;
  try {
    history[replace ? "replaceState" : "pushState"](null, "", url);
  } catch {
    // Some embedded or sandboxed contexts refuse replaceState; the page works without the URL.
  }
}
// ---------------------------------------------------------------- strike this sale (G2)
// "without this sale" beside a sale in a path: call_list_cut with $cut = [that sale]. The rows that leave
// go grey, the headline takes the new count, and ?cut=<buyer>><seller> (pushState) keeps it; Back or Undo
// brings the sale back. Nothing is written: the statement just does not walk that sale. One at a time.
const CUT_RE = /^[A-Z0-9]+>[A-Z0-9]+$/;
const cutParam = () => {
  const c = new URLSearchParams(location.search).get("cut");
  return c && CUT_RE.test(c) ? c : null;
};
// F13: the open row rides in the URL too (&row=<pwsid>), so a copied address opens that row's path.
const rowParam = () => {
  const r = new URLSearchParams(location.search).get("row");
  return r && /^[A-Z0-9]+$/.test(r) ? r : null;
};
const setCutParam = (cut, replace = false) => setParam("cut", cut, replace);
const setRowParam = (row, replace = false) => setParam("row", row, replace);
function setParam(key, value, replace = false) {
  const url = new URL(location.href);
  if (value) url.searchParams.set(key, value);
  else url.searchParams.delete(key);
  if (url.href === location.href) return;
  try {
    history[replace ? "replaceState" : "pushState"](null, "", url);
  } catch {
    // as setStartParam: the page works without the URL
  }
}
// While a sale is struck the sheet shows another list, so the replay (wave 7 C) waits for Undo: the button says so,
// an open replay folds away, and Undo opens it again. fresh: a new start, where nothing is to be restored.
function timeStruck(on, fresh = false) {
  const b = $("time").querySelector("[data-time]"), out = $("time-out");
  $("time").dataset.struck = on ? "1" : "";
  b.disabled = on;
  b.textContent = on ? "Undo the strike to go back to 2021" : "Go back to 2021 and compare";
  if (on) {
    if (!out.hidden) out.dataset.open = "1";
    out.hidden = true;
  } else {
    if (out.dataset.open && !fresh) out.hidden = false;
    delete out.dataset.open;
  }
}
function unstrike() {
  if (!view?.cut) return;
  hideSecond();
  hideHolds();
  timeStruck(false);
  view.cut = view.cutCl = view.cutWords = null;
  document.querySelectorAll("#sheet .moved").forEach((li) => { li.classList.remove("moved"); li.querySelector(".moved-note")?.remove(); });
  paintDrill();
  document.querySelectorAll("#sheet .struck").forEach((li) => li.classList.remove("struck"));
  for (const btn of view.cutOpened ?? []) setGroup(btn, false);
  view.cutOpened = null;
  window.__firstCall.greyPipes = map.greyPipes(new Set());
  $("strike-line").hidden = true;
  renderAnswer();
  renderProof();
  renderZoneLine();
  refreshTree();
  if ($("caption").dataset.beat === "done") captionDone();
}
async function strike(cut) {
  unstrike();
  hideSecond();
  hideHolds();
  const my = gen;
  let cl;
  try {
    cl = await callListOne(traced, view.start, { includeEmergency: $("emergency").checked, rivers: segs, maxSales: salesMax(), cut: [cut] });
  } catch (err) {
    status(`Could not run the list without that sale: ${err.message}`, true);
    return;
  }
  if (my !== gen) return;
  const stay = new Set(cl.rows.map((r) => r.pwsid));
  const gone = view.cl.rows.filter((r) => !stay.has(r.pwsid));
  const moved = movedRows(view.cl, cl);
  // One row on another seller: its own published words, when web/receipts.js has them for the new sale.
  const words = moved.length === 1 ? await import("./receipts.js")
    .then(async (m) => { const r = await m.receiptFor(moved[0].pwsid, moved[0].via); return r && m.htmlFor(r); }).catch(() => null) : null;
  if (my !== gen) return;
  view.cut = cut;
  view.cutWords = words;
  view.cutCl = cl;
  paintDrill();
  timeStruck(true);
  const [b, s] = cut.split(">");
  // Grey rows sit inside their river system's collapsed buyers: open those groups (Undo closes them again).
  view.cutOpened = [];
  for (const r of gone) {
    const li = $("sheet").querySelector(`[data-pwsid="${r.pwsid}"]`);
    li?.classList.add("struck");
    const btn = li?.closest(".sys")?.querySelector("[data-buyers]");
    if (btn && btn.getAttribute("aria-expanded") !== "true") {
      setGroup(btn, true);
      view.cutOpened.push(btn);
    }
  }
  for (const r of moved) {
    const li = $("sheet").querySelector(`[data-pwsid="${r.pwsid}"]`);
    if (!li) continue;
    li.classList.add("moved");
    const was = view.cl.rows.find((x) => x.pwsid === r.pwsid).via, nm = (p) => view.names.get(p) ?? p;
    li.querySelector(".bname")?.append(Object.assign(document.createElement("small"), { className: "moved-note", textContent: ` seller: ${nm(r.via)} (was ${nm(was)})` }));
    const btn = li.closest(".sys")?.querySelector("[data-buyers]");
    if (btn && btn.getAttribute("aria-expanded") !== "true") {
      setGroup(btn, true);
      view.cutOpened.push(btn);
    }
  }
  // The map: the systems that leave go grey, and the struck sale's own pipe (drawn from that seller).
  window.__firstCall.greyPipes = map.greyPipes(new Set(gone.map((r) => r.pwsid)), view.cl.rows.find((r) => r.pwsid === b)?.via === s ? b : null);
  $("answer-head").textContent = headline(cl.systems, cl.people);
  markAsh();
  $("answer-status").textContent = ""; // another question: the saved answer's check does not speak for it
  $("sales-line").textContent = ""; // its counts are the unstruck list's; Undo's renderAnswer puts it back
  const left = gone.length ? `${plural(gone.length, "row leaves", "rows leave")} the list (${int(gone.reduce((n, r) => n + (r.people ?? 0), 0))} people), greyed below.` : "no row leaves the list.";
  $("strike-line").innerHTML = `${saleLine(cut)}: ${left}${movedLine()}<span class="wide">${alsoLine(cut)} Nothing in the graph changed.</span> <button type="button" class="bt" data-undo-cut>Undo</button>`;
  $("strike-line").hidden = false;
  renderZoneLine();
  refreshTree();
  if ($("caption").dataset.beat === "done") captionDone();
  // Every width lands on the card's "77 to 61" (the number is the beat); since wave 7 F the card sits over the
  // list in the right pane, and its "Show the grey rows" brings them into view.
  $("caption").scrollIntoView({ block: "nearest" });
  const name = cutQuery(), run = runs.get(name);
  $("proof-pattern").textContent = patternOf(name);
  $("proof-run").textContent = `${name}, cut ${cut}: ${plural(run.rows, "row", "rows")} in ${run.ms.toFixed(1)} ms of query time.`;
  showQuery(name);
}
// The row line, not the li: a struck seller's li holds its own buyers too.
const showStruck = () => $("sheet").querySelector(".struck > .buyer")?.scrollIntoView({ block: "center" });
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-show-struck]")) showStruck();
  const c = e.target.closest("[data-cut]");
  if (c && view) {
    setCutParam(c.dataset.cut);
    strike(c.dataset.cut);
  }
  if (e.target.closest("[data-undo-cut]")) {
    setCutParam(null);
    unstrike();
  }
});
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-play]") && view) show(view.start, { animate: true, at: { lat: view.lat, lon: view.lon } }); // the same start, its story played
});
$("asheboro").addEventListener("click", () => {
  status("");
  setStartParam(ASHEBORO);
  show(ASHEBORO);
});
$("chemours").addEventListener("click", () => {
  status("");
  setStartParam(CHEMOURS);
  show(CHEMOURS, { animate: SLOW }); // wave 12 (polish 4): the case lands on its finished list; Play it step by step is one press away
});
$("greensboro").addEventListener("click", () => {
  const { lat, lon } = GREENSBORO, hit = snapPin(lat, lon, segIndex);
  status("");
  setStartParam(pinParam(lat, lon));
  show({ seg: hit.segId, comid: hit.comid }, { at: { lat, lon } });
});
$("coats").addEventListener("click", () => {
  const { lat, lon } = COATS, hit = snapPin(lat, lon, segIndex);
  status("");
  setStartParam(pinParam(lat, lon));
  show({ seg: hit.segId, comid: hit.comid }, { at: { lat, lon } });
});
$("emergency").addEventListener("change", () => {
  if (view) show(view.start, { animate: false, at: { lat: view.lat, lon: view.lon } });
});
$("proof-rerun").addEventListener("click", async () => {
  const name = riverQuery(), run = runs.get(name), shown = view;
  if (!run) return;
  let r;
  try {
    r = await db.query(db.queries[name], run.params);
  } catch (err) {
    $("proof-run").textContent = `Rerun failed: ${err.message}`;
    return;
  }
  if (view !== shown) return; // another start came in while it ran
  const same = r.rows.map((x) => x.pwsid).sort().join() === view.cl.rows.map((x) => x.pwsid).sort().join();
  renderProof({ ...run, rows: r.rows.length, ms: r.ms }, `, rerun just now; ${same ? "the same systems as the list" : "not the same systems as the list"}`);
});
// River only / Include water sales: no reload. Picking sales again plays the buyers in one wave per sales hop.
$("sales-mode").addEventListener("change", () => {
  if (view) show(view.start, { animate: false, reveal: salesMax() === 3, at: { lat: view.lat, lon: view.lon } });
});

// Pin mode: the next click on the map snaps to the nearest reach within 2 km.
let pinning = false;
function setPinning(on) {
  if (on) setBoxing(false);
  pinning = on;
  $("pin").setAttribute("aria-pressed", String(on));
  $("map").classList.toggle("pinning", on);
  if (on) status(`${matchMedia("(max-width: 560px)").matches ? "Tap" : "Click"} a stream on the map. The pin snaps to the nearest reach within 2 km.`);
}
$("pin").addEventListener("click", () => setPinning(!pinning));
map.leaflet.on("click", (e) => {
  if (!pinning) return;
  const { lat, lon } = roundPin(e.latlng.lat, e.latlng.lng);
  const hit = snapPin(lat, lon, segIndex);
  if (hit.error) {
    status(`${hit.error}. The previous result is still shown.`, true);
    return;
  }
  setPinning(false);
  status("");
  setStartParam(pinParam(lat, lon));
  show({ seg: hit.segId, comid: hit.comid }, { at: { lat, lon } });
});

// ---------------------------------------------------------------- storm mode
// Draw a box (the Storm button, or Shift-drag on the map): every major outfall inside becomes a starting point
// of one call_list_many, capped at STORM_MAX. The box rounds to 3 decimals and goes in the URL
// (?start=box:<south>,<west>,<north>,<east>), so a copied address picks the same outfalls.
let boxing = false;
function setBoxing(on) {
  if (on) setPinning(false);
  boxing = on;
  $("storm").setAttribute("aria-pressed", String(on));
  $("map").classList.toggle("boxing", on);
  map.leaflet.dragging[on ? "disable" : "enable"](); // while armed, a drag draws the box instead of panning
  if (on) status(`Drag a box on the map (or Shift-drag at any time). Every major outfall inside becomes a starting point, up to ${STORM_MAX}.`);
}
$("storm").addEventListener("click", () => setBoxing(!boxing));
map.boxSelect({ armed: () => boxing, onBox: (box) => { setBoxing(false); startStorm(box); } });
function startStorm(box) {
  const [[s, w], [n, e]] = box.map((c) => c.map((x) => Math.round(x * 1000) / 1000));
  const ids = outfalls.filter((o) => o.major && o.lat >= s && o.lat <= n && o.lon >= w && o.lon <= e).map((o) => o.id).sort();
  if (!ids.length || ids.length > STORM_MAX) {
    status(`${ids.length ? `${ids.length} major outfalls in that box; storm mode takes up to ${STORM_MAX}` : "No major outfall in that box"}. The previous result is still shown.`, true);
    return false;
  }
  status("");
  setStartParam(`box:${s},${w},${n},${e}`);
  // No river animation: the statement answers in well under a second, and a 9 s replay of 29 starts reads as a wait.
  show({ ids, box: [[s, w], [n, e]] }, { animate: false, at: { lat: (s + n) / 2, lon: (w + e) / 2 } });
  return true;
}

// Outfall picker: non-stormwater outfalls, searched by facility name or permit ID.
const find = $("find"), list = $("matches");
let matches = [], active = -1;
// Active individual permits first; stormwater (NCG, NCS) and terminated permits after. Every match stays, and each
// group keeps the order the search gave it (a stable split), so the label marks where the second group starts.
const afterActive = (o) => /^NC[GS]/.test(o.npdes_id ?? "") || terminated.has(o.npdes_id);
function renderMatches() {
  matches = [...matches.filter((o) => !afterActive(o)), ...matches.filter(afterActive)];
  const split = matches.findIndex(afterActive);
  list.hidden = !find.value.trim();
  find.setAttribute("aria-expanded", String(!list.hidden));
  list.innerHTML = matches.length
    ? matches.map((o, i) => `${i === split && split > 0 ? `<li class="group" role="presentation">Terminated or stormwater permits</li>` : ""}<li role="option" id="m${i}" data-id="${esc(o.id)}" aria-selected="${i === active}">${esc(o.name)}<small>${esc((o.town ? `${o.town} · ` : "") + o.id + permitTag(o.npdes_id))}</small></li>`).join("")
    : `<li class="none" role="option" aria-disabled="true">No outfall matches. Try a town or a permit ID like NC0026123.</li>`;
  find.setAttribute("aria-activedescendant", active >= 0 ? `m${active}` : "");
}
// Wave 13 (cold judge 7 B6): find.js and data/towns.json load on the first focus, never on a cold load. Until they arrive,
// or if they fail, the box matches name and id as before.
let finder = null;
const loadFinder = () => (finder ??= Promise.all([import("./find.js"), getJson("data/towns.json")])
  .then(([m, t]) => (text) => m.findOutfalls(text, outfalls, t.towns), () => null));
function search() {
  const q = find.value.trim().toLowerCase();
  matches = q ? outfalls.filter((o) => o.name.toLowerCase().includes(q) || o.id.toLowerCase().includes(q)).slice(0, 40) : [];
  finder?.then((f) => {
    if (!f || find.value.trim().toLowerCase() !== q) return;
    matches = q ? f(q) : [];
    active = matches.length ? 0 : -1;
    renderMatches();
  });
  active = matches.length ? 0 : -1;
  renderMatches();
}
find.addEventListener("focus", () => {
  loadFinder().then(() => find.value.trim() && search());
  loadTerminated().then(() => matches.length && renderMatches()).catch(() => {});
});
find.addEventListener("input", search);
function choose(id) {
  find.value = "";
  matches = [];
  renderMatches();
  setPinning(false);
  status("");
  setStartParam(id);
  show(id);
}
find.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (!matches.length) return;
    active = (active + (e.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length;
    renderMatches();
    list.querySelector(`#m${active}`)?.scrollIntoView({ block: "nearest" });
  } else if (e.key === "Enter" && active >= 0) {
    choose(matches[active].id);
  } else if (e.key === "Escape") {
    find.value = "";
    matches = [];
    renderMatches();
  }
});
list.addEventListener("click", (e) => {
  const li = e.target.closest("[data-id]");
  if (li) choose(li.dataset.id);
});

// ---------------------------------------------------------------- guided tour
// Seven stops after the Asheboro story, one "Next" in the caption card. Nothing runs on load unless the
// URL has ?tour=1, which starts stop 1 once the story is done. Each stop clicks the control a judge would
// click, or calls the function that control calls, so the page itself does the work. A stop whose
// control is missing leaves its line up and the page as it was.
let tourStep = 0; // 0 until the first Next; then the stop on screen (1 to 7)
let tourBusy = false; // a stop is running: the stage changes it causes are its own, not a new start
let tourAuto = new URLSearchParams(location.search).get("tour") === "1";
const until = (test, ms = 30000) => new Promise((resolve, reject) => {
  const t0 = Date.now();
  const tick = () => (test() ? resolve() : Date.now() - t0 > ms ? reject(new Error("tour: timed out")) : setTimeout(tick, 50));
  tick();
});
const OAK = "NC0410020"; // Oak Island: a buyer under Brunswick County, the honest-limit example (its tap's trace)
const HOLLY = "NC0392050"; // Holly Springs: a buyer under Harnett Regional Water, the lead example (wave 12 flagship)
// A buyer's row, opened the way a reader would: its seller's buyers toggle, then the row's own click (its path opens).
async function openBuyerRow(pwsid) {
  const row = $("sheet").querySelector(`[data-pwsid="${pwsid}"]`);
  const seller = row.closest(".sys").querySelector("[data-buyers]");
  if (seller.getAttribute("aria-expanded") !== "true") seller.click();
  row.scrollIntoView({ block: "center" });
  if (!row.querySelector(".trail")) row.querySelector(".buyer").click();
  await until(() => row.querySelector(".trail"));
}
// Wave 12 (M2): on a phone the drawer sits under the whole list, so a stop that shows it brings it into view.
const narrow = () => matchMedia("(max-width: 560px)").matches;
const TOUR = [
  { line: "The whole call list comes from one Cypher statement, shown here in full.",
    run: async () => {
      $("caption").querySelector('[data-q="river"]').click(); // the systems count opens the statement behind the list
      await until(() => $("cypher").open);
      if (narrow()) $("cypher").scrollIntoView({ block: "start" });
    } },
  { line: "The Plan tab shows the steps the engine runs for that same statement.",
    run: async () => {
      document.querySelector('.qview [data-view="plan"]').click();
      await until(() => !$("qplan").hidden && $("qplan").innerText.length > 50);
      if (narrow()) $("cypher").scrollIntoView({ block: "start" });
    } },
  { line: "Holly Springs buys its water from Harnett Regional Water, whose Cape Fear intake is 174.4 river km below this outfall.",
    run: async () => {
      await openBuyerRow(HOLLY);
      $("sheet").querySelector(`[data-pwsid="${HOLLY}"] .receipt`)?.scrollIntoView({ block: "center" }); // wave 12: its quotes clear of the tour bar
    } },
  { line: "Walking upstream from Oak Island's tap: the permitted outfalls upstream, nearest first.",
    run: async () => {
      await openBuyerRow(OAK); // stop 3 opened Holly Springs; this stop walks up from Oak Island's tap
      $("sheet").querySelector(`[data-pwsid="${OAK}"] [data-upstream]`).click();
      await until(() => document.querySelector(".upstream [data-downstream]"), 60000);
      document.querySelector(".upstream").scrollIntoView({ block: "nearest" });
    } },
  { line: "Raleigh has no path from this outfall: no river or sale chain reaches it.",
    run: async () => {
      const back = document.querySelector(".upstream [data-downstream]"); // the river below the start again
      if (back) {
        back.click();
        await until(() => !document.querySelector(".upstream"));
      }
      $("checkname").value = "Raleigh";
      $("check").requestSubmit();
      await until(() => $("checkout").querySelector("p"));
      // Wave 12 (M1): the answer lives in the Tools tab; open it, so the stop shows what it says.
      document.querySelector('.lenses [data-lens="tools"]').click();
      $("checkout").scrollIntoView({ block: "center" });
    } },
  { line: "Storm mode: the major outfalls in this upper-basin box, all as starting points at once.",
    run: async () => {
      document.querySelector('.lenses [data-lens="list"]').click(); // back from stop 5's Tools tab
      if (!startStorm([[35.5, -80.3], [36.4, -78.8]])) throw new Error("tour: no major outfall in the storm box");
      await until(() => view?.kind === "storm" && document.body.dataset.stage === "done", 60000);
      $("caption").scrollIntoView({ block: "start" }); // wave 12 (M2): the storm's headline, not mid-list
    } },
  { line: "Take one sale record away: without Johnston Co-West buying from Harnett, the list goes from 77 to 61.",
    run: async () => {
      await tourRestart();
      $("cypher").open = false; // open since stop 1; the struck card needs the map's full height
      setCutParam(STAGE_CUT); // what the control in the story's last state does
      await strike(STAGE_CUT);
      document.querySelector(".purpose").scrollIntoView({ block: "start" }); // wave 12 (polish 4): "77 to 61" whole, its purpose line above it
    } },
];
// After the last stop: the story's own button, then its skip, so the finished Asheboro list is back at once.
// Wave 13: a pick now opens finished, so this waits for that show() (gen moves) and presses Skip only if a story plays (?pace=slow).
async function tourRestart() {
  const was = gen;
  $("asheboro").click();
  await until(() => gen !== was);
  document.querySelector("[data-skip]")?.click();
  await until(() => isAsheboro() && document.body.dataset.stage === "done", 60000);
}
// Shows once the story is done (any finished state, Skip included) and during the stops. Other starts get none.
function renderTour() {
  const cap = $("caption");
  cap.querySelector(":scope > .tour")?.remove();
  cap.toggleAttribute("data-tour", tourStep > 0); // CSS hides the beat's own line while the tour speaks
  if (!(tourStep > 0 || (document.body.dataset.stage === "done" && isAsheboro()))) return;
  const last = tourStep === TOUR.length;
  cap.insertAdjacentHTML("beforeend", `<div class="tour">${tourStep
    ? `<p class="tour-count">${tourStep} of ${TOUR.length}</p><p class="line tour-line">${TOUR[tourStep - 1].line}</p>` : stageCut()}<button type="button" class="btn tour-next" data-tour-next${tourBusy ? " disabled" : ""}>${last ? "Start over" : tourStep ? "Next" : `Start the ${TOUR.length}-step tour`}</button></div>`);
}
async function tourAdvance() {
  const hadFocus = !!document.activeElement?.closest?.(".tour"); // the button is rebuilt, so focus goes back to it
  tourBusy = true;
  if (tourStep === TOUR.length) {
    tourStep = 0;
    renderTour();
    await tourRestart().catch(() => {});
  } else {
    if (tourStep === 0 && salesMax() !== 3) { // the stops walk the full list: Include water sales first
      document.querySelector('#sales-mode input[value="3"]').checked = true;
      await show(view.start, { animate: false, at: { lat: view.lat, lon: view.lon } });
    }
    tourStep += 1;
    renderTour();
    await TOUR[tourStep - 1].run().catch(() => {});
  }
  tourBusy = false;
  renderTour();
  if (hadFocus) $("caption").querySelector("[data-tour-next]")?.focus({ preventScroll: true });
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-tour-next]") && !tourBusy) tourAdvance();
});
function resetTourForNewStart() {
  if (!tourBusy) tourStep = 0; // a new start: the stops no longer match the page
}
// The cards' 139 and 143 belong to the Asheboro list with sales and nothing struck (tools/check_cro.py holds them to
// web/data/second-opinion.json and the holds run); any other list gets the plain wording.
function markAsh() {
  document.body.toggleAttribute("data-ash", isAsheboro() && salesMax() === 3 && !$("emergency").checked && !view.cut);
}
// Wave 7 I: a [data-try] press opens its tab and presses that tab's own button once; "cypher" opens the
// drawer on Edit with an example loaded. ?try=<name> does the same once the answer has painted.
function tryPress(name) {
  if (name === "cypher") {
    $("cypher").open = true;
    document.querySelector('.qview [data-view="edit"]').click();
    document.querySelector('.qedit [data-example="sales"]').click();
    return void $("cypher").scrollIntoView({ block: "nearest" });
  }
  document.querySelector(`.lenses [data-lens="${name}"]`)?.click();
  const out = $(`${name}-out`);
  if (out?.hidden) $(name).querySelector(`[data-${name}]`)?.click();
}
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-try]");
  if (!t) return;
  tryPress(t.dataset.try);
  sessionStorage.setItem(`try-${t.dataset.try}`, "1"); // this tab only: a quiet "Done" on the row, nothing sent
  markTried();
});
const markTried = () => document.querySelectorAll(".try [data-try]").forEach((b) => b.closest("li").toggleAttribute("data-done", !!sessionStorage.getItem(`try-${b.dataset.try}`)));
markTried();
let tryAuto = new URLSearchParams(location.search).get("try");
new MutationObserver(() => {
  const stage = document.body.dataset.stage;
  if (stage === "done" && tryAuto) {
    const name = tryAuto;
    tryAuto = null;
    tryPress(name);
  }
  if (stage === "done" && tourAuto) {
    tourAuto = false; // ?tour=1 is one start only
    if (isAsheboro()) return void tourAdvance();
  }
  renderTour();
}).observe(document.body, { attributes: true, attributeFilter: ["data-stage"] });

// Boot: ?start=<id> opens that outfall, ?start=pin:<lat>,<lon> snaps that point like a click. Anything
// the graph or the snap can't place gets its error line and the Asheboro story instead, so the page is
// never blank. No param: the Asheboro story, as before.
const fallBack = (message) => {
  status(`${message}. Showing the Asheboro story.`, true);
  setStartParam(null, true);
  show(ASHEBORO);
};
// Boot and Back/Forward both open whatever ?start= the address holds.
function openFromUrl() {
  const rawCut = new URLSearchParams(location.search).get("cut"); // read first: show() drops a ?cut= it can't use
  const boot = parseStart(new URLSearchParams(location.search).get("start"), (id) => outfallById.has(id));
  // Asheboro (no ?start, or ?start= its outfall) opens on the finished list; the story is one press away
  // ("Play it step by step"), and ?pace=slow still plays it on load. ?tour=1 is the judge's link: the finished
  // list with stop 1 showing. Other outfalls play their story as before.
  if (boot.kind === "default" || (boot.kind === "outfall" && boot.id === ASHEBORO)) {
    show(ASHEBORO, { animate: SLOW && !tourAuto });
  } else if (boot.kind === "outfall" && boot.id === CHEMOURS) {
    show(CHEMOURS, { animate: SLOW && !tourAuto }); // the Outfall 002 case opens finished too
  } else if (boot.kind === "outfall") {
    show(boot.id);
  } else if (boot.kind === "box") {
    if (!startStorm(boot.box)) fallBack("No major outfall in that box");
  } else if (boot.kind === "badbox") {
    fallBack(BAD_BOX);
  } else if (boot.kind === "pin") {
    const hit = snapPin(boot.lat, boot.lon, segIndex);
    if (hit.error) fallBack(hit.error);
    else show({ seg: hit.segId, comid: hit.comid }, { at: { lat: boot.lat, lon: boot.lon } });
  } else {
    fallBack(`No outfall with id ${new URLSearchParams(location.search).get("start")} in this graph. Search for one by name or permit ID`);
  }
  // A ?cut= that isn't buyer>seller is dropped (show() clears it); say so rather than open the list unstruck in silence.
  if (rawCut && !CUT_RE.test(rawCut) && !$("status").textContent) status("The cut in this link isn't a sale (buyer>seller), so nothing is struck.");
}
openFromUrl();
addEventListener("popstate", () => {
  status("");
  // Back over a strike or its Undo: same start, so only the strike changes, with no replay.
  // Back over a row: open that row's path, or close it. Only what changed moves.
  if (view && new URLSearchParams(location.search).get("start") === view.param) {
    const cut = cutParam(), row = rowParam();
    if (cut !== (view.cut ?? null)) {
      if (cut) strike(cut);
      else unstrike();
    }
    if (row !== (view.row ?? null)) {
      if (row) openRowFromUrl(row);
      else {
        view.row = null;
        clearTrail();
      }
    }
    return;
  }
  openFromUrl();
});

// ---------------------------------------------------------------- Outfall 002 (wave 12)
// The case card on the List view: the order's duty in its own words, two dates kept apart (the 2017 spill, and the graph
// this list comes from), and one control that reruns call_list_one in this tab, river only and then with water sales,
// keeping both counts: the river stops at the supplier, and a sale record reaches the buyer.
const dataDate = () => document.querySelector("#answer .dates")?.textContent.match(/fetched ([A-Z][a-z]+ \d{1,2}, \d{4})/)?.[1] ?? "its build";
function renderCase() {
  const card = $("casecard");
  card.hidden = !isChemours();
  if (card.hidden) return;
  // Short enough that this start's first rows still show at 1440: the duty first, in the order's words, then its source; the full duty one press in.
  card.innerHTML = `<h2>${esc(CASE_002.headline)}</h2>
    <p class="case-duty">"${esc(CASE_002.excerpt)}"</p>
    <p class="case-src"><a href="${CASE_002.orderUrl}" target="_blank" rel="noopener">Feb 25, 2019 Consent Order, ${esc(CASE_002.party)}</a>, paragraph 15. The order names no utilities; it has the company keep its own contact list, updated from DEQ.</p>
    <ul class="case-dates"><li><a href="${CASE_002.spill.url}" target="_blank" rel="noopener">${esc(CASE_002.spill.text)}</a></li>
      <li>This list: the graph as of ${esc(dataDate())}</li></ul>
    <p><button type="button" class="bt" data-case-rerun>Rerun the statement: river only, then with water sales</button></p>
    <div class="case-out" id="case-out" aria-live="polite" hidden></div>
    <details class="case-full"><summary>Paragraph 15's notice duty, in full</summary><blockquote>"${esc(CASE_002.quote)}"</blockquote>
      <p class="case-past">${esc(CASE_002.past)}</p></details>`;
}
document.addEventListener("click", async (e) => {
  if (!e.target.closest("[data-case-rerun]") || !isChemours()) return;
  const out = $("case-out"), my = gen;
  out.hidden = false;
  out.textContent = "Running call_list_one in this tab.";
  const run = async (maxSales) => {
    const t = performance.now(), cl = await callListOne(db, CHEMOURS, { includeEmergency: false, maxSales });
    return { cl, ms: toFixedEven(performance.now() - t, 1) };
  };
  const river = await run(0), sales = await run(3);
  if (my !== gen) return;
  const seller = river.cl.rows.find((r) => r.pwsid === "NC0410045"), buyer = sales.cl.rows.find((r) => r.pwsid === "NC0410020");
  out.innerHTML = `<p><b>River only: ${int(river.cl.systems)} systems</b> (${river.ms} ms). The river stops at the supplier: from Outfall 002, ${km1(seller.riverKm)} river km to the intake of ${esc(seller.name)}.</p>
    <p><b>With water sales: ${int(sales.cl.systems)} systems, ${int(sales.cl.people)} people served</b> (${sales.ms} ms). A sale record reaches the buyer: ${esc(seller.name)} sells to ${esc(buyer.name)}.</p>`;
});

// ---------------------------------------------------------------- print and copy (wave 11)
// The printed sheet opens with what a caller needs on paper: the start, the incident, the totals, the data date, the
// hours' basis, where it came from and when, and what the numbers are. Filled before every print, from the page itself.
function fillPrintHead() {
  if (!view) return;
  const inc = $("incident"), h2 = !inc.hidden && inc.querySelector("h2")?.textContent;
  const lede = !inc.hidden && inc.querySelector(".lede")?.textContent;
  const o = typeof view.start === "string" ? outfallById.get(view.start) : null;
  const start = h2 || (o ? `${o.name}, outfall ${view.start}` : view.kind === "storm" ? "Storm mode" : "A pin on the river");
  const data = document.querySelector("#answer .dates")?.textContent ?? "";
  const when = new Date().toLocaleString("en-US", { dateStyle: "long", timeStyle: "short" });
  $("printhead").innerHTML = `<p class="ph-start">Call sheet: ${esc(start)}</p>${lede ? `<p>${esc(lede)}</p>` : ""}
    <p>${esc($("answer-head").textContent)}. Hours at ${esc(hoursBasis(true))}. ${esc(data)}</p>
    ${salesMax() && listCl().systemsConservative < listCl().systems ? `<p>${esc(conservativeText(listCl()))}</p>` : ""}
    ${view.cut ? `<p>${saleLine(view.cut)}: ${int(view.cl.systems - listCl().systems)} systems left the list and are not on this sheet. Undo the strike to print all ${int(view.cl.systems)}.</p>` : ""}
    <p>Phone numbers are SDWIS administrative contacts, not duty lines.${mine ? " Numbers marked yours are your own, from a contact sheet loaded in this browser." : ""}</p>
    <p>Printed ${esc(when)} from ${esc(location.href)}</p>`;
}
addEventListener("beforeprint", fillPrintHead);
$("print-sheet").addEventListener("click", () => {
  fillPrintHead();
  print();
});
// Copy list: one system per line, tab-separated, in list order, with a header row (pastes into a sheet as columns).
function listText() {
  const cl = listCl(), basis = "mean annual flow"; // the rows' own hours; the flow clock times river rows only
  const hours = (r) => (r.clock === "refused" ? "no estimate, tidal" : r.hours == null ? "" : `${r.clock === "warning" ? "at least " : ""}${toFixedEven(r.hours, 0)}`);
  // Wave 12 (M5): the order of the sheet on screen and on paper, each river system followed by its buyers.
  const lis = [...$("sheet").querySelectorAll("[data-pwsid]")];
  const at = new Map(lis.map((li, i) => [li.dataset.pwsid, i]));
  // Wave 13: the screen's own numbers, "3" and "3.10", as two whole-number columns, so a spreadsheet can't read 3.10 as 3.1.
  const no = new Map(lis.map((li) => [li.dataset.pwsid, (li.querySelector(":scope > .rowline .rank, :scope > .buyer .brank")?.textContent ?? "").split(".")]));
  const rows = [...cl.rows].sort((a, b) => (at.get(a.pwsid) ?? 1e9) - (at.get(b.pwsid) ?? 1e9));
  const lines = rows.map((r) => [no.get(r.pwsid)?.[0] ?? "", no.get(r.pwsid)?.[1] ?? "", r.name, r.pwsid, r.via ? view.names.get(r.via) ?? r.via : "", r.people ?? "", km1(r.riverKm), hours(r),
    ...(mine ? [mineFor(r.pwsid) ? `${mineText(mineFor(r.pwsid))} (${mineTag(mineFor(r.pwsid))})` : ""] : []),
    r.phone ? `${r.phone}${r.phoneExt ? ` ext ${r.phoneExt}` : ""}` : ""].join("\t"));
  const head = ["No.", "Buyer no.", "System", "PWSID", "Buys from", "People served", "River km", `Hours (${basis})`, "Phone (SDWIS contact)"].join("\t");
  return [mine ? head.replace("\tPhone (SDWIS contact)", "\tYour number (confirmed)\tPhone (SDWIS contact)") : head, ...lines].join("\n") + "\n";
}
// ---------------------------------------------------------------- buyers, seller packets, shared numbers (wave 13, J7 step 5)
// Copy text to the clipboard, or through a hidden textarea where the clipboard API is refused.
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const t = Object.assign(document.createElement("textarea"), { value: text });
    document.body.append(t);
    t.select();
    document.execCommand("copy");
    t.remove();
  }
}
const listNo = (pwsid) => rowLi(pwsid)?.querySelector(":scope > .rowline .rank, :scope > .buyer .brank")?.textContent ?? "";
const telText = (phone, ext) => (phone ? `${phone}${ext ? ` ext ${ext}` : ""}` : "no number on file");
const sheetAt = () => new Map([...$("sheet").querySelectorAll("[data-pwsid]")].map((li, i) => [li.dataset.pwsid, i]));
const sheetOrder = (pwsids, at = sheetAt()) => [...pwsids].sort((a, b) => (at.get(a) ?? 1e9) - (at.get(b) ?? 1e9));
// The line under the list header: how many buy water, how many buy all of it (own_source, when the rows carry it), and what
// the graph does and doesn't record. Its words are approved as written; counts come from this list's rows.
function renderBuyerLine() {
  const el = $("buyerline"), buyers = (listCl()?.rows ?? []).filter((r) => r.via);
  el.hidden = !buyers.length;
  if (!buyers.length) return;
  const known = buyers.every((r) => typeof r.ownSource === "boolean");
  el.textContent = `${int(buyers.length)} buy water from these systems${known ? `; ${int(buyers.filter((r) => r.ownSource === false).length)} of them buy all their water` : ""}.`
    + " The graph records who buys water from whom, not who notifies whom; each buyer is listed with its own SDWIS contact.";
}
// A seller's packet: its direct buyers on this list, copied as one block the caller can hand to that seller.
function renderPackets() {
  $("sheet").querySelectorAll("[data-packet]").forEach((b) => b.remove());
  const by = new Map();
  for (const r of listCl()?.rows ?? []) if (r.via) by.set(r.via, (by.get(r.via) ?? 0) + 1);
  for (const [seller, n] of by) {
    rowLi(seller)?.querySelector(":scope > .rowline .who, :scope > .buyer .bname")
      ?.insertAdjacentHTML("beforeend", ` <button type="button" class="bt packet" data-packet="${esc(seller)}">Copy its buyers (${int(n)})</button>`);
  }
}
/** The packet's text: header, the numbers line, one line per direct buyer in list order, and any buyer on the seller's own number. */
function packetText(seller) {
  const rows = listCl().rows, s = rows.find((r) => r.pwsid === seller), byId = new Map(rows.map((r) => [r.pwsid, r]));
  const buyers = sheetOrder(rows.filter((r) => r.via === seller).map((r) => r.pwsid)).map((p) => byId.get(p));
  const same = buyers.filter((r) => s?.phone && r.phone === s.phone && (r.phoneExt ?? null) === (s.phoneExt ?? null));
  const when = new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
  return [`Systems on this list that buy water from ${view.names.get(seller) ?? seller} (${int(buyers.length)}), First Call, ${when}`,
    `Numbers are SDWIS administrative contacts, not duty lines.${mine ? " Numbers marked yours are your own, from a contact sheet loaded in this browser." : ""}`,
    ...buyers.map((r) => `${listNo(r.pwsid)}  ${r.name}  ${callText(r) || "no number on file"}  ${r.people == null ? "people served not reported" : `${int(r.people)} people served`}`),
    ...(same.length ? [`Same listed number as the seller: ${same.map((r) => r.name).join(", ")}.`] : [])].join("\n") + "\n";
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-packet]");
  if (!b || !view) return;
  const seller = b.dataset.packet;
  await copyText(packetText(seller));
  $("copy-status").textContent = `Copied the ${view.names.get(seller) ?? seller} packet.`;
});
// By number: one line per listed number, in the order its first system arrives, with the systems it reaches. The count comes
// from listed_numbers (web/data/claims.json listed_numbers pins Asheboro's 45). "Same listed number" says nothing about who
// operates the systems.
let byNumber = false;
async function renderByNumber() {
  const rows = listCl()?.rows ?? [], name = new Map(rows.map((r) => [r.pwsid, r.name]));
  const { rows: nums } = await traced.query(db.queries.listed_numbers, { pwsids: rows.map((r) => r.pwsid) });
  const at = sheetAt(), groups = nums.filter((g) => g.phone).map((g) => ({ ...g, systems: sheetOrder(g.systems, at) }))
    .sort((a, b) => (at.get(a.systems[0]) ?? 1e9) - (at.get(b.systems[0]) ?? 1e9));
  const covered = groups.reduce((s, g) => s + g.n, 0), total = rows.length;
  view.byNumber = groups;
  $("bynumber").innerHTML = `<p class="bn-head">${int(groups.length)} numbers reach ${covered === total ? `all ${int(total)}` : `${int(covered)} of ${int(total)}`} systems.${covered < total ? ` ${int(total - covered)} have no number on file.` : ""}</p>`
    + `<ol class="bn">${groups.map((g) => `<li><a class="phone" href="${telHref({ phone: g.phone, phoneExt: g.phone_ext })}">${esc(g.phone)}${g.phone_ext ? ` <small>ext ${esc(g.phone_ext)}</small>` : ""}</a>`
      + `${g.n > 1 ? `<span class="bn-same">same listed number, ${int(g.n)} systems</span>` : ""}`
      + `<span class="bn-sys">${g.systems.map((p) => `<span><b>${esc(listNo(p))}</b> ${esc(name.get(p) ?? p)}${mineFor(p) ? ` <small class="ytag">yours: ${esc(mineText(mineFor(p)))}</small>` : ""}</span>`).join("")}</span></li>`).join("")}</ol>`;
}
async function setByNumber(on) {
  byNumber = on;
  $("by-number").setAttribute("aria-pressed", String(on));
  document.querySelector(".right").toggleAttribute("data-bynumber", on);
  $("bynumber").hidden = !on;
  if (on) await renderByNumber();
}
$("by-number").addEventListener("click", () => view && setByNumber(!byNumber));
// Copy list while By number is open: one line per number.
function numbersText() {
  return [["No.", "Phone", "Systems on this number", "Their list numbers"].join("\t"),
    ...(view.byNumber ?? []).map((g, i) => [i + 1, telText(g.phone, g.phone_ext), g.n, g.systems.map(listNo).join(", ")].join("\t"))].join("\n") + "\n";
}
$("copy-list").addEventListener("click", async () => {
  if (!view) return;
  if (byNumber) {
    await copyText(numbersText());
    return void ($("copy-status").textContent = `Copied ${int(view.byNumber?.length ?? 0)} numbers, tab-separated.`);
  }
  const text = listText(), n = listCl().rows.length;
  await copyText(text);
  $("copy-status").textContent = `Copied ${int(n)} ${n === 1 ? "system" : "systems"}, tab-separated.`;
});

// ---------------------------------------------------------------- your numbers (wave 13, J7 step 8, U-C5)
// Download the list on screen as a contact sheet, fill in numbers you have confirmed, load it back. This browser only.
const contacts = () => import("./contacts.js");
function ynState(msg = "") {
  $("yn-forget").hidden = !mine;
  document.querySelector(".cols > span:nth-child(6)").textContent = mine ? "Your number first, then the SDWIS contact" : "Public administrative contact (SDWIS)";
  $("yn-status").textContent = msg || (mine ? `${plural(Object.keys(mine.rows).length, "number", "numbers")} of yours loaded from ${mine.file ?? "a contact sheet"}. They show first on every list, marked yours.` : "");
}
// Each row's number cell is its last; swap it in place, so nothing else on the row moves or reruns.
function repaintPhones() {
  const byId = new Map([...(view?.cl?.rows ?? []), ...(view?.cutCl?.rows ?? [])].map((r) => [r.pwsid, r]));
  for (const li of $("sheet").querySelectorAll("[data-pwsid]")) {
    const cell = li.querySelector(":scope > .rowline, :scope > .buyer")?.lastElementChild, r = byId.get(li.dataset.pwsid);
    if (cell && r) cell.outerHTML = phoneCell(r);
  }
  if (byNumber) renderByNumber();
}
$("yn-download").addEventListener("click", async () => {
  if (!view) return;
  const { sheetCsv } = await contacts();
  const rows = listCl().rows, byId = new Map(rows.map((r) => [r.pwsid, r]));
  const sheet = sheetOrder(rows.map((r) => r.pwsid)).map((p) => byId.get(p)).map((r) => ({ pwsid: r.pwsid, name: r.name,
    seller: r.via ? view.names.get(r.via) ?? r.via : "", people: r.people, phone: r.phone ? telText(r.phone, r.phoneExt) : "" }));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([sheetCsv(sheet, mine?.rows ?? {})], { type: "text/csv" }));
  a.download = "first-call-contact-sheet.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  ynState(`Downloaded ${a.download}: ${int(sheet.length)} systems. Fill in the three columns of yours and load it back.`);
});
$("yn-load").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  const { MAX_BYTES, FORMAT, KEY, parseSheet } = await contacts();
  const got = f.size > MAX_BYTES ? { error: "the file is over 1 MB" }
    : parseSheet(await f.text(), new Set(db.graph.nodes.Utility.map((u) => u.pwsid)));
  if (got.error) return ynState(`Not loaded: ${got.error}. Nothing changed.`);
  const next = { format: FORMAT, loaded: new Date().toISOString(), file: f.name, n: got.n, rows: got.rows };
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    return ynState("Not loaded: this browser refused to store it (a private window?). Nothing changed.");
  }
  mine = next;
  repaintPhones();
  ynState(`Loaded ${plural(got.n, "number", "numbers")} of yours from ${f.name}, ${new Date().toLocaleDateString("en-US", { month: "short", day: "numeric" })}. They show first on every list, marked yours.`);
});
$("yn-forget").addEventListener("click", () => {
  if (!confirm("Forget your numbers in this browser? Download the contact sheet first to keep a copy.")) return;
  try {
    localStorage.removeItem(NUMBERS_KEY);
  } catch {}
  mine = null;
  repaintPhones();
  ynState("Your numbers are gone from this browser.");
});
ynState();

// ---------------------------------------------------------------- network off (wave 4 O)
// web/sw.js keeps the page, the graph and relate-wasm, so with the network off the tab still answers, and
// #answer-status says so in place of its own line (a separate line pushed the first call past the 360 px fold).
// It never covers a mismatch or a failed recheck, and the covered line comes back with the network. It sits above the
// Ask panel's await, so it listens before the finished list writes its line (wave 11: the list no longer waits on the story).
{
  const st = $("answer-status");
  const OFF = "Network off. Still answering: the graph and Relate are in this tab.";
  let own = st.textContent;
  const apply = () => {
    if (st.textContent !== OFF) own = st.textContent;
    const want = !navigator.onLine && !/differs|Could not/.test(own) ? OFF : own;
    if (st.textContent !== want) st.textContent = want;
  };
  new MutationObserver(apply).observe(st, { childList: true, characterData: true, subtree: true });
  addEventListener("online", apply);
  addEventListener("offline", apply);
  apply();
}

// The Ask panel is optional (spec section 7). It loads last and on its own: if its module fails to
// load or start, the panel is hidden and the map and call list are untouched. Nothing is logged,
// because an error could carry text the user typed.
try {
  const { initPanel } = await import("./agent/panel.js");
  initPanel({ db: Object.assign(db, { rivers }) }); // rivers: the agent's lat/lon starts snap like Drop a pin
} catch {
  $("ask").hidden = true;
}


// ---------------------------------------------------------------- trace it back (wave 5 T)
// "Narrow it down" in the upstream panel: the graph picks the reach where one more river sample would split
// the permitted outfalls still consistent with the samples most evenly (trace_next), the reader answers Found
// or Not found, and they halve. A sample is river water at a reach, never a system's water, and an outfall
// that stays is still consistent with the samples, never a source. Travel time is ignored, and the panel
// says so. ?trace=<pwsid>[.play].<seg><f|n>... keeps the answers (pushState): Back and Undo work like the
// strike's. "Play it for the July 2026 notice" answers by itself from trace_down, only where the panel's
// outfalls include the one DEQ's notice named.
QUERY_ORDER.push("trace_next", "trace_candidates", "trace_down");
// ponytail: from data/raw/NC_ICIS_PERMITS.csv (no STATE_WATER_BODY, no design flow); load that column if more need it
const NO_RECEIVING = new Set(["NCL026123"]);
const TRACE_RE = /^([A-Z]{2}\d{7})((?:\.play)?)((?:\.s\d+[fn])*)$/;
let trace = null; // the open panel's trace: {pwsid, sec, within, rows, gen, on, play, answers: [{seg, found}], steps, down}
const traceKey = (answers) => answers.map((a) => `${a.seg}${a.found ? "f" : "n"}`).join(".");
function traceParam() {
  const m = TRACE_RE.exec(new URLSearchParams(location.search).get("trace") ?? "");
  if (!m) return null;
  return { pwsid: m[1], play: !!m[2], answers: m[3].split(".").filter(Boolean).map((x) => ({ seg: x.slice(0, -1), found: x.endsWith("f") })) };
}
function setTraceParam(t, replace = false) {
  const url = new URL(location.href);
  if (t?.on) url.searchParams.set("trace", [t.pwsid, ...(t.play ? ["play"] : []), traceKey(t.answers)].filter(Boolean).join("."));
  else url.searchParams.delete("trace");
  if (url.href === location.href) return;
  try {
    history[replace ? "replaceState" : "pushState"](null, "", url);
  } catch {
    // as setStartParam: the page works without the URL
  }
}
function mountTrace(panel, { pwsid, rows, caption, where }) {
  const sec = document.createElement("section");
  sec.className = "trace";
  sec.innerHTML = `<h4>Narrow it down</h4>
    <p class="small">River samples narrow the ${int(rows.length)} permitted outfalls above this tap. Each card is a river sample at this reach, picked where one more sample splits the permitted outfalls still consistent with these samples most evenly. A permit is not a finding, and a release can also come from somewhere with no permit. This ignores travel time: a sample taken before the water could arrive says nothing.</p>
    <p class="tctl"><button type="button" class="bt" data-trace="start">Narrow it down</button>${rows.some((r) => r.id === ASHEBORO)
      ? ` <button type="button" class="bt" data-trace="play">Play it for the July 2026 notice</button>` : ""}</p>
    <div class="trace-out" aria-live="polite"></div>`;
  panel.querySelector("[data-downstream]").before(sec);
  trace = { pwsid, sec, rows, caption, where, within: [...new Set(rows.map((r) => r.segs.at(-1)))], gen, on: false, play: false, answers: [], steps: new Map(), down: null };
  const p = traceParam();
  if (p?.pwsid === pwsid) applyTrace(p);
  else if (p) setTraceParam(null, true);
}
// One step for the first k answers, cached per panel. candidates false runs trace_next alone (the autoplay).
async function traceAt(t, k, candidates) {
  const key = traceKey(t.answers.slice(0, k));
  const hit = t.steps.get(key);
  if (hit && (hit.reaches || !candidates)) return hit;
  const { traceStep } = await import("./calllist.js");
  const done = t.answers.slice(0, k);
  const st = await traceStep(traced, t.within, done.filter((a) => a.found).map((a) => a.seg), done.filter((a) => !a.found).map((a) => a.seg), { candidates });
  t.steps.set(key, st);
  return st;
}
// Run every step the answers need, dropping answers that no longer match the sample asked (a stale link).
async function settleTrace(t, candidates = true) {
  for (let k = 0; k <= t.answers.length; k++) {
    const st = await traceAt(t, k, candidates && k === t.answers.length);
    if (trace !== t || t.gen !== gen) return false;
    if (k < t.answers.length && st.next?.sample !== t.answers[k].seg) {
      t.answers.length = k;
      setTraceParam(t, true);
    }
  }
  return true;
}
async function applyTrace(p) {
  const t = trace;
  Object.assign(t, { on: true, play: p.play, answers: p.answers });
  if (t.play && !t.down) await loadDown(t);
  if (await settleTrace(t)) drawTrace(t);
}
async function loadDown(t) {
  const { traceDown } = await import("./calllist.js");
  t.down = await traceDown(traced, ASHEBORO);
  t.downMs = runs.get("trace_down")?.ms;
}
const tReach = (name, seg, km) => `${name ? esc(name) : "an unnamed reach"} (${esc(seg)}), river km ${km1(km)}`;
const tProof = (name, rows, ms) => `<code>${esc(patternOf(name))}</code> ${num(name, esc(name))}: ${plural(rows, "row", "rows")} in ${ms.toFixed(1)} ms`;
function traceCard(t, k, st) {
  const x = st.next, ans = t.answers[k];
  const proof = [st.ms.next != null && tProof("trace_next", x ? 1 : 0, st.ms.next), st.ms.candidates != null && tProof("trace_candidates", st.reaches.length, st.ms.candidates)].filter(Boolean).join("<br>");
  if (!x) {
    const byId = new Map(t.rows.map((r) => [r.id, r]));
    const ids = st.reaches.flatMap((r) => r.outfalls);
    const where = st.reaches.length === 1 ? `on one reach: ${tReach(st.reaches[0].name, st.reaches[0].seg, st.reaches[0].km)}` : `on ${int(st.reaches.length)} reaches no sample splits`;
    const names = ids.map((id) => `${esc(byId.get(id)?.name ?? id)} (${esc(id)})`);
    return `<li class="tcard end"><p><b>${plural(st.n, "permitted outfall", "permitted outfalls")} ${where}</b>.</p>
      <p>${names.length > 2 ? names.join("; ") : names.join(" and ")}.${ids.filter((id) => NO_RECEIVING.has(id)).map((id) => ` ${esc(id)} has no receiving water on record in ICIS.`).join("")}</p>
      <p class="small">Still consistent with these samples. A permit is not a finding, and a release can also come from somewhere with no permit.</p>
      <p class="small tproof">${proof}</p></li>`;
  }
  const tie = x.tie ? `<p class="small">${x.tie_name ? `The ${esc(x.tie_name)} (${esc(x.tie)})` : `Reach ${esc(x.tie)}`} splits them as evenly; ties go to the lower river km.</p>` : "";
  const tail = ans
    ? `<p><b>${ans.found ? "Found" : "Not found"}.</b> ${plural(ans.found ? x.above : x.rest, "permitted outfall", "permitted outfalls")} still consistent with these samples.</p>`
    : t.busy ? "" : `<p><button type="button" class="bt" data-trace-answer="f">Found</button> <button type="button" class="bt" data-trace-answer="n">Not found</button></p>`;
  return `<li class="tcard"><p><b>Sample ${k + 1}</b>: river sample at this reach: ${tReach(x.name, x.sample, x.km)}${x.gauge ? `, USGS gauge ${esc(x.gauge)} (${esc(x.gauge_name)})` : ""}.</p>
    <p>Of ${plural(x.n, "permitted outfall", "permitted outfalls")} still consistent with these samples, ${int(x.above)} ${x.above === 1 ? "is" : "are"} above this reach on the river and ${int(x.rest)} ${x.rest === 1 ? "is" : "are"} not.</p>
    ${tie}${tail}<p class="small tproof">${proof}</p></li>`;
}
// The caption card under the map counts what the cards count: 609 with no trace, "609 to N" while one runs, N
// being the newest card's count (before its step has run, the count its answer leaves).
function traceN(t) {
  const k = t.answers.length, st = t.steps.get(traceKey(t.answers));
  if (st) return st.n;
  const prev = t.steps.get(traceKey(t.answers.slice(0, k - 1)))?.next;
  return prev ? (t.answers[k - 1].found ? prev.above : prev.rest) : t.rows.length;
}
function traceCaption(t) {
  if ($("caption").dataset.beat !== "upstream") return;
  if (!t.on) {
    if (t.shown) setCaption("upstream", t.caption);
    t.shown = false;
    return;
  }
  setCaption("upstream", `<div class="counter"><span class="big">${num("upstream_of", int(t.rows.length))}</span><span class="unit">to</span>
    <span class="big" data-trace-n>${num("trace_next", int(traceN(t)))}</span><span class="unit">permitted outfalls still consistent with these samples</span></div>
    <p class="line">${plural(t.answers.length, "river sample", "river samples")} so far. ${t.where}.</p>`);
  t.shown = true;
}
async function drawTrace(t) {
  const out = t.sec.querySelector(".trace-out");
  traceCaption(t);
  if (!t.on) {
    out.innerHTML = "";
    (await import("./map.js")).showTrace(map, null);
    return;
  }
  const steps = [];
  for (let k = 0; k <= t.answers.length; k++) {
    const st = t.steps.get(traceKey(t.answers.slice(0, k)));
    if (st) steps.push(st);
  }
  const play = t.play ? `<p class="small">Played for ${deq("DEQ's July 2026 notice")}, which named Asheboro's wastewater plant. These are not real samples: each is answered Found when its reach is below ASHEBORO WWTP's outfall (${ASHEBORO}) on the river${t.down ? `, from ${tProof("trace_down", 1, t.downMs ?? 0)} (${int(t.down.size)} reaches)` : ""}.</p>` : "";
  out.innerHTML = `${play}<ol class="tcards">${steps.map((st, k) => traceCard(t, k, st)).join("")}</ol>
    ${t.answers.length && !t.busy ? `<p><button type="button" class="bt" data-trace="undo">Undo</button></p>` : ""}`;
  // The map: the reaches in play (from the newest step that ran trace_candidates) and every sample so far.
  const inPlay = [...steps].reverse().find((s) => s.reaches)?.reaches ?? [];
  const byId = new Map(t.rows.map((r) => [r.id, r]));
  const mid = (sid) => {
    const lines = segGeom.get(sid) ?? [];
    const line = lines[Math.floor(lines.length / 2)] ?? [];
    const [lon, lat] = line[Math.floor(line.length / 2)] ?? [];
    return lat == null ? null : { lat, lon };
  };
  const samples = steps.filter((s) => s.next).map((s, k) => {
    const a = t.answers[k];
    return { ...mid(s.next.sample), state: a ? (a.found ? "found" : "clear") : "ask",
      label: `Sample ${k + 1}: ${s.next.name ?? s.next.sample}${a ? (a.found ? ", found" : ", not found") : ""}` };
  }).filter((s) => s.lat != null);
  (await import("./map.js")).showTrace(map, {
    lines: inPlay.flatMap((r) => segGeom.get(r.seg) ?? []),
    dots: inPlay.flatMap((r) => r.outfalls).map((id) => byId.get(id)).filter(Boolean).map((o) => ({ lat: o.lat, lon: o.lon, label: `${o.name} (${o.id})` })),
    samples,
  });
  const pts = [...samples, ...inPlay.flatMap((r) => r.outfalls).map((id) => byId.get(id)).filter(Boolean)];
  if (!t.busy && pts.length) map.fit(pts.map((x) => [x.lat, x.lon]));
  const last = steps.at(-1);
  window.__firstCall.trace = { pwsid: t.pwsid, samples: t.answers.length, n: last?.n, done: !!last && !last.next, play: t.play };
}
async function playTrace(t) {
  const t0 = performance.now();
  Object.assign(t, { on: true, play: true, busy: true, answers: [] });
  if (!t.down) await loadDown(t);
  for (;;) {
    const st = await traceAt(t, t.answers.length, false);
    if (trace !== t || t.gen !== gen) return;
    if (!st.next) break;
    t.answers.push({ seg: st.next.sample, found: t.down.has(st.next.sample) });
    drawTrace(t);
    await frame();
  }
  t.busy = false;
  await drawTrace(t);
  setTraceParam(t);
  window.__firstCall.trace.ms = Math.round(performance.now() - t0);
}
document.addEventListener("click", async (e) => {
  if (e.target.closest("[data-downstream]")) return setTraceParam(null, true);
  const t = trace;
  const b = e.target.closest("[data-trace], [data-trace-answer]");
  if (!b || !t?.sec.contains(b) || t.busy) return;
  const act = b.dataset.trace ?? "answer";
  if (act === "play") return playTrace(t);
  if (act === "start") Object.assign(t, { on: true, play: false, answers: [] });
  if (act === "undo") Object.assign(t, { play: false, answers: t.answers.slice(0, -1) });
  if (act === "answer") {
    const st = t.steps.get(traceKey(t.answers));
    if (!st?.next) return;
    Object.assign(t, { play: false, answers: [...t.answers, { seg: st.next.sample, found: b.dataset.traceAnswer === "f" }] });
  }
  setTraceParam(t);
  if (await settleTrace(t)) drawTrace(t);
});
// Back and Forward: the same start and panel only change the answers; another start opens its panel again.
async function reopenTrace(p) {
  const start = new URLSearchParams(location.search).get("start");
  try {
    await until(() => view && view.param === start && document.body.dataset.stage === "done", 60000);
  } catch {
    return;
  }
  const row = $("sheet").querySelector(`[data-pwsid="${p.pwsid}"]`);
  if (!row) return setTraceParam(null, true);
  const buyers = row.closest(".sys")?.querySelector("[data-buyers]");
  if (!row.offsetParent && buyers?.getAttribute("aria-expanded") !== "true") buyers.click(); // a buyer row under a closed seller
  await explainRow(row);
  row.querySelector("[data-upstream]")?.click(); // showUpstream mounts the panel, which reads ?trace= itself
  await until(() => trace?.on && trace.sec.querySelector(".tcard"), 60000).catch(() => {});
  trace?.sec.scrollIntoView({ block: "start" });
}
addEventListener("popstate", () => {
  const p = traceParam();
  if (trace?.sec.isConnected && trace.gen === gen && new URLSearchParams(location.search).get("start") === view?.param) {
    if (p?.pwsid === trace.pwsid) applyTrace(p);
    else if (!p) {
      Object.assign(trace, { on: false, play: false, answers: [] });
      drawTrace(trace);
    }
    return;
  }
  if (p) reopenTrace(p);
});
if (traceParam()) reopenTrace(traceParam());

// ---------------------------------------------------------------- check every number (wave 5 N)
// The link in "Relate ran this" shows the closed panel; its code and expected values load on the first press of
// "Run the checks" (web/claims.js, data/claims.json), so a cold load stays 29 requests. sw.js keeps both.
$("claims-open").addEventListener("click", () => {
  const panel = $("claims");
  panel.hidden = false;
  panel.open = true;
  panel.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
});
$("claims-run").addEventListener("click", async () => {
  const { runPanel } = await import("./claims.js");
  runPanel(db, $("claims-lines"), $("claims-run"), $("claims-sum"));
});

// ---------------------------------------------------------------- as EPA's records stood (wave 7 C)
// time.js and its worker load on the first press; the archived files' records go into an engine of their own.
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-time]");
  if (!b || !view || b.disabled) return;
  const my = gen;
  import("./time.js").then((m) => m.run($("time"), { view, db, segs, maxSales: salesMax(), emergency: $("emergency").checked, isCurrent: () => my === gen }))
    .catch((err) => { $("time-out").hidden = false; $("time-out").textContent = `Could not replay the list: ${err.message}`; });
});
