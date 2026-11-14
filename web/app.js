// First Call page: the Asheboro story, the outfall picker and dropped pins.
// Every number on the page comes from a query against the graph in this tab (the Cypher panel
// shows which) or from the dated NC DEQ release.
import { openDb } from "./db.js";
import { callList, radiusContrast, riverSegments, toFixedEven } from "./calllist.js";
import { esc } from "./esc.js";
import { buildSegIndex, snapPin } from "./snap.js";
import { createMap } from "./map.js";

const T0 = performance.now();
const ASHEBORO = "NC0026123001";
const INTERNATIONAL_PAPER = "NC0424820"; // SDWIS: GLOBAL CELLULOSE FIBER-RIEGELWOOD
const DEQ_URL = "https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater";
const RADIUS_MILES = 50;
const METERS_PER_MILE = 1609.344;
const QUERY_ORDER = ["radius_contrast", "call_list_river", "call_list_river_seg", "call_list_buyers"];
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

const $ = (id) => document.getElementById(id);
const int = (n) => n.toLocaleString("en-US");
const km1 = (x) => toFixedEven(x, 1);
const num = (q, text, label = "") => `<button class="num" data-q="${q}"${label ? ` aria-label="${esc(label)}"` : ""}>${text}</button>`;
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

// ---------------------------------------------------------------- load
// A failed load replaces the loading line with what failed, then stops the page.
let db, nc, rivers, intakes, utilities, outfalls;
try {
  [db, nc, rivers, intakes, utilities] = await Promise.all([
    openDb(), getJson("data/nc.geojson"), getJson("data/rivers.geojson"), getJson("data/intakes.geojson"), getJson("data/utilities.json"),
  ]);
  outfalls = (await db.query(db.queries.outfall_picker)).rows;
} catch (err) {
  $("loading").textContent = /^Could not load /.test(err.message) ? err.message : `Could not open the graph in this tab: ${err.message}`;
  $("loading").classList.add("failed");
  $("loading").setAttribute("role", "alert");
  throw err;
}
const segs = riverSegments(rivers);
const segGeom = new Map(rivers.features.map((f) => [f.properties.id, f.geometry.coordinates]));
const segIndex = buildSegIndex(rivers);
const place = new Map(utilities.filter((u) => u.lat != null).map((u) => [u.pwsid, [u.lat, u.lon]]));
const intakeById = new Map(intakes.features.map((f) => [f.properties.id, f.properties]));
const map = createMap($("map"), { nc, rivers, intakes });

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

// ---------------------------------------------------------------- Cypher panel
let shownQuery = null;
function renderQueryTabs() {
  const names = QUERY_ORDER.filter((n) => runs.has(n));
  $("qtabs").innerHTML = names.map((n) => `<button data-show="${n}" aria-pressed="${n === shownQuery}">${n}</button>`).join("");
}
function highlight(cypher) {
  return esc(cypher).replace(/\b(MATCH|OPTIONAL|WHERE|WITH|RETURN|ORDER BY|UNWIND|ALL SHORTEST|DISTINCT|LIMIT|AND|OR|NOT|IN|AS|CASE|WHEN|THEN|ELSE|END)\b/g, '<span class="kw">$1</span>');
}
function showQuery(name, flash = false) {
  const run = runs.get(name);
  if (!run) return;
  shownQuery = name;
  $("qtitle").textContent = `Cypher · ${name}`;
  $("qms").textContent = `${run.rows} rows · ${run.ms.toFixed(1)} ms`;
  $("qparams").textContent = `params ${JSON.stringify(run.params)}`;
  $("qtext").innerHTML = highlight(db.queries[name]);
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
const riverQuery = () => (runs.has("call_list_river_seg") && view?.kind === "pin" ? "call_list_river_seg" : "call_list_river");
// The drawer starts closed, so opening or closing it changes the map's height after a beat has
// fit; refit to whatever the beat last fit so the start and the lit river stay in view.
let lastFit = null;
const fitMap = map.fit;
map.fit = (points, animate) => fitMap((lastFit = points), animate);
$("cypher").addEventListener("toggle", () => lastFit && map.fit(lastFit));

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
  if (!river.length) add(startSeg, startIndex, 0);
  for (const r of river) {
    const ids = r.path.slice(1, -2);
    let km = 0;
    ids.forEach((sid, k) => { km = add(sid, k === 0 ? startIndex : entryIndex(ids[k - 1], sid), km); });
  }
  return [...reaches.values()].sort((x, y) => x.a - y.a);
}

// ---------------------------------------------------------------- call sheet
const isAsheboro = () => view?.start === ASHEBORO;

// A warning's reason names lock pools, lake or reservoir km with no velocity, or both.
const POOL = /lock pools/, LAKE = /km of lake or reservoir/;
const warnWhy = (r) => [POOL.test(r.reason) && "lock pools", LAKE.test(r.reason) && "lakes"].filter(Boolean).join(", ");
function clockCell(r) {
  // Short cell plus a kind tag; the full reason stays in the cell's title and aria-label.
  if (r.clock === "refused") return num("river", `no estimate,<span class="ktag">tidal</span>`, r.reason);
  const h = toFixedEven(r.hours, 0);
  if (r.clock === "warning") return num("river", `at least ${h} h<span class="ktag">${esc(warnWhy(r))}</span>`, r.reason);
  return num("river", `${h} h`, `${h} hours at mean annual flow`);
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

// A river row shows its name and numbers; the intake name moves to the name's tooltip, and the
// buyers sit in a collapsed list behind a "+N buyers" toggle that counts as rows arrive.
function riverItem(r, rank) {
  const intake = intakeById.get(r.path.at(-2));
  const note = r.pwsid === INTERNATIONAL_PAPER && isAsheboro() ? `<small>named in the notice as International Paper Co.</small>` : "";
  const why = showsWhy(r, rank) ? `<div class="why clock-${r.clock}">${num("river", esc(r.reason))}</div>` : "";
  const title = r.clock === "ok" ? "" : ` title="${esc(r.reason)}"`;
  const id = `buyers-${r.pwsid}`;
  const li = document.createElement("li");
  li.className = "sys arrive";
  li.dataset.pwsid = r.pwsid;
  li.innerHTML = `<div class="rowline"><span class="rank">${rank}</span>
    <div class="who"><b${intake ? ` title="intake: ${esc(intake.name)}"` : ""}>${esc(r.name)}</b>${note}
    <button class="bt" data-buyers aria-expanded="false" aria-controls="${id}" hidden></button></div>
    ${num("river", km1(r.riverKm))}<span class="clock-${r.clock}"${title}>${clockCell(r)}</span>${peopleCell(r, "river")}</div>${why}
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
  li.innerHTML = `<div class="buyer arrive"><span class="bname">${esc(r.name)}<small>buys from ${esc(sellerName)}${place.has(r.pwsid) ? "" : "; no EPA service area, not drawn"}</small></span>${peopleCell(r, "call_list_buyers")}</div>`;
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
  const n = sys.querySelectorAll(".buyers li").length;
  const btn = sys.querySelector("[data-buyers]");
  btn.textContent = `+${n} buyer${n === 1 ? "" : "s"}`;
  btn.hidden = false;
  if (n === 1 && $("expandall").getAttribute("aria-expanded") === "true") setGroup(btn, true); // a group that appears after "Expand all"
  $("expandall").hidden = false;
}

// ---------------------------------------------------------------- captions and notes
const beats = (on) => `<ol class="beats">${[["circle", "Radius search"], ["river", "River"], ["pipe", "Pipe"]]
  .filter(([k]) => k !== "circle" || view.rc).map(([k, label]) => `<li class="${k}" data-on="${k === on}">${label}</li>`).join("")}</ol>`;
const skipBtn = `<button class="btn" data-skip>Skip to the full list</button>`;
const head = (on, skip = true) => `<div class="caphead">${beats(on)}${skip ? skipBtn : ""}</div>`;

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
}
const setCount = (key, text) => {
  const el = $("caption").querySelector(`[data-count="${key}"]`);
  if (el && el.textContent !== text) el.textContent = text;
};
const counter = (q, key, text) => `<button class="num" data-q="${q}" data-count="${key}">${text}</button>`;

// The radius beat's one line (the intake counts are the big numbers), with singular and zero cases spelled out.
function radiusText(rc) {
  const s = rc.riverSystems, k = rc.riverSystemsInRadius;
  const whose = isAsheboro() ? "the notice names" : "the river reaches";
  if (s === 0) return "The river reaches no water system with an intake.";
  if (s === 1) return `The one system ${whose} is ${k === 1 ? "inside" : "outside"} the circle.`;
  return `The circle holds ${k === 0 ? "none" : num("river", int(k))} of the ${num("river", int(s))} systems ${whose}.`;
}

function captionRadius() {
  const rc = view.rc;
  setCaption("circle", `${head("circle")}
    <div class="counter"><span class="big">${num("radius_contrast", int(rc.intakesInRadius))}</span><span class="unit">${rc.intakesInRadius === 1 ? "intake" : "intakes"} inside ${num("radius_contrast", RADIUS_MILES)} miles</span>
    <span class="big">${num("river", int(rc.downstreamInRadius))}</span><span class="unit">downstream</span></div>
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

function captionPipe(systems, people) {
  if ($("caption").dataset.beat !== "pipe") {
    setCaption("pipe", `${head("pipe")}
      <div class="counter"><span class="big">${counter("call_list_buyers", "systems", int(systems))}</span><span class="unit">systems</span>
      <span class="big">${counter("call_list_buyers", "people", int(people))}</span><span class="unit">people</span></div>
      <p class="line">Then the pipe: buyers, up to three sales deep.</p>`, true);
    return;
  }
  setCount("systems", int(systems));
  setCount("people", int(people));
}

function captionDone() {
  const { cl } = view;
  if (!cl.rows.length) {
    setCaption("done", `${head("river", false)}<p class="line">${esc(cl.emptyMessage)}.</p>`);
    return;
  }
  const added = cl.systems - view.river.length;
  // Asheboro's line is the notice, so its river/pipe split moves behind the "*" with the counting note.
  const line = isAsheboro() ? deq("The notice names ten.")
    : `${num("river", view.river.length)} from the river, ${num("call_list_buyers", int(added))} more through the pipe.`;
  const split = isAsheboro() ? `The river walk finds ${num("river", view.river.length)} systems with intakes below the outfall, and the systems that buy from them add ${num("call_list_buyers", int(added))} more. ` : "";
  setCaption("done", `${head("pipe", false)}
    <div class="counter"><span class="big">${num("call_list_buyers", int(cl.systems))}</span><span class="unit">systems</span>
    <span class="big">${num("call_list_buyers", int(cl.people))}</span><span class="unit">people<button class="star" aria-expanded="false" aria-controls="capnote" aria-label="How people are counted">*</button></span></div>
    <p class="line">${line}</p>
    <p class="small" id="capnote" hidden>${split}<sup>*</sup>Counting only the ${view.river.length === 1 ? "river system" : `${int(view.river.length)} river systems`} and the direct buyers whose every ${$("emergency").checked ? "" : "permanent "}seller is ${view.river.length === 1 ? "that system" : "one of those river systems"}:
    ${num("call_list_buyers", int(cl.systemsConservative))} systems, ${num("call_list_buyers", int(cl.peopleConservative))} people.
    Some buyers also have their own intakes or other sellers.</p>`);
}

function renderNotes() {
  const { cl } = view;
  const refused = view.river.filter((r) => r.clock === "refused");
  const tidalKm = refused.length ? Math.min(...refused.map((r) => Number(r.reason.match(/km ([\d.]+)/)[1]))) : null;
  const unplaced = cl.rows.filter((r) => r.kind === "buyer" && !place.has(r.pwsid)).length;
  const p = [];
  p.push(`<ul class="legend"><li><span class="sw sewer"></span>river below the start</li><li><span class="sw tidal"></span>tidal, no estimate</li>
    <li><span class="dot on"></span>intake reached</li><li><span class="sw water"></span>sold to</li></ul>`);
  p.push(`Hours are at mean annual flow, from NHDPlus V2.1. Summer low flow is slower.`);
  p.push(`Small lake reaches with no NHDPlus velocity are skipped in the hours, so hours on paths through them are a slight underestimate.`);
  if (view.river.some((r) => r.clock === "warning" && LAKE.test(r.reason))) p.push(`Lakes and reservoirs: where more than 5 km of the path has no NHDPlus velocity, the hours read "at least", because they count no time for those km.`);
  if (tidalKm != null) p.push(`No estimate, tidal: from river km ${num("river", km1(tidalKm))} the river is tidal and NHDPlus has no travel time there.`);
  if (view.river.some((r) => r.clock === "warning" && POOL.test(r.reason))) p.push(`Lock pools: below a lock and dam the hours read "at least", because the pools slow the river and NHDPlus velocity ignores them.`);
  p.push($("emergency").checked
    ? `Emergency and seasonal connections are included. They are standby links, so this list overstates who gets this water day to day.`
    : `Only permanent sales are followed. Emergency and seasonal connections are standby links; the box at the top shows how the list grows with them.`);
  if (unplaced) p.push(`Buyer dots sit at the center of each system's EPA service area. ${num("call_list_buyers", unplaced)} ${unplaced === 1 ? "buyer has" : "buyers have"} no service area in that layer and ${unplaced === 1 ? "is" : "are"} listed without a line.`);
  p.push(`Data: NHDPlus V2.1, NC DEQ surface water intakes, EPA SDWIS 2026 Q3 and ECHO permits, USGS NLDI, EPA service areas, US Census state outline${isAsheboro() ? `, and the ${deq("NC DEQ release of July 22, 2026")}` : ""}.
    The graph runs in this tab with relate-wasm; loading it took ${int(db.loadMs)} ms.`);
  const [legend, ...text] = p;
  $("notes").innerHTML = `${legend}<details class="more"><summary>Notes and sources</summary>${text.map((t) => `<p>${t}</p>`).join("")}</details>`;
}

function renderHead() {
  const inc = $("incident");
  if (isAsheboro()) {
    inc.hidden = false;
    inc.innerHTML = `<h2>Asheboro WWTP, Hasketts Creek</h2>
      <p class="lede">${deq("2,010 ppb")} of 1,4-dioxane · safe level ${deq("22 ppb")}</p>
      <details class="more"><summary>Details</summary>
      <p>On July 10, 2026, the City of Asheboro's wastewater plant measured ${deq("2,010 ppb")} of 1,4-dioxane, a likely carcinogen.
      The safe level downstream is ${deq("22 ppb")}. NC DEQ notified downstream water systems on July 22; ${deq("the notice names ten")}.</p>
      <p class="meta">Permit NC0026123, outfall ${ASHEBORO}. ${deq("NC DEQ release, July 22, 2026")}</p></details>`;
  } else if (view.kind === "pin") {
    inc.hidden = false;
    inc.innerHTML = `<h2>Pin on ${esc(segs.get(view.start.seg).name ?? "an unnamed stream")}</h2>
      <p class="meta">NHDPlus reach ${view.start.comid}, segment ${esc(view.start.seg)}. Water is followed from this reach downstream.</p>`;
  } else {
    const o = outfallById.get(view.start);
    inc.hidden = false;
    inc.innerHTML = `<h2>${esc(o.name)}</h2><p class="meta">Permit ${esc(o.npdes_id)}, outfall ${esc(o.id)}</p>`;
  }
  $("sheettitle").textContent = "Call list, in arrival order";
  $("sheetsub").innerHTML = `Numbers open the query that produced them.`;
  $("expandall").hidden = true; // until the pipe beat adds a buyer
  $("expandall").setAttribute("aria-expanded", "false");
  $("expandall").textContent = "Expand all";
  $("asheboro").setAttribute("aria-pressed", String(isAsheboro()));
}

// ---------------------------------------------------------------- showing a start
let view = null;
let gen = 0;
let skip = false;

function circleBounds(lat, lon, m) {
  const dLat = m / 111195, dLon = m / (111195 * Math.cos((lat * Math.PI) / 180));
  return [[lat - dLat, lon - dLon], [lat + dLat, lon + dLon]];
}

async function show(start, { animate = true, at } = {}) {
  const my = ++gen;
  skip = !animate || reduceMotion;
  const kind = typeof start === "string" ? "outfall" : "pin";
  let cl, rc = null;
  pending = new Map();
  try {
    if (kind === "outfall") rc = await radiusContrast(traced, start, RADIUS_MILES);
    cl = await callList(traced, start, { includeEmergency: $("emergency").checked, rivers: segs });
  } catch (err) {
    status(`Could not run the call list: ${err.message}. The previous result is still shown.`, true);
    return;
  }
  if (my !== gen) return;
  runs = pending;
  const o = kind === "outfall" ? outfallById.get(start) : null;
  const lat = o ? o.lat : at.lat, lon = o ? o.lon : at.lon;
  view = { start, kind, cl, rc, lat, lon, river: cl.rows.filter((r) => r.kind === "intake"),
    names: new Map(cl.rows.map((r) => [r.pwsid, r.name])) };
  window.__firstCall.view = { systems: cl.systems, people: cl.people, river: view.river.length,
    riverPeople: view.river.reduce((n, r) => n + (r.people ?? 0), 0), conservative: [cl.systemsConservative, cl.peopleConservative] };
  if (window.__firstCall.interactiveMs == null) window.__firstCall.interactiveMs = Math.round(performance.now() - T0);

  // Start segment and reach: an outfall's reach is the last of its segment; a pin's is where it snapped.
  const comid = kind === "outfall" ? o.comid : start.comid;
  const sid = kind === "outfall" ? [...segs.values()].find((s) => s.comids.includes(comid)).id : start.seg;
  const reaches = schedule(cl, sid, segs.get(sid).comids.indexOf(comid));
  const refused = view.river.filter((r) => r.clock === "refused");
  const tidalKm = refused.length ? Math.min(...refused.map((r) => Number(r.reason.match(/km ([\d.]+)/)[1]))) : Infinity;

  map.clear();
  map.showStart({ lat, lon, kind, label: kind === "pin" ? "Pin" : o.name });
  $("sheet").innerHTML = "";
  renderHead();
  renderNotes();
  showQuery(rc ? "radius_contrast" : riverQuery());
  document.body.dataset.stage = "start";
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
    for (let t = 0; t < (isAsheboro() ? 5000 : 2500) && !skip; t += 100) await wait(100);
    if (my !== gen) return;
  }

  // Beat 2: the river, lit in order of river km, with intakes turning on as they are reached.
  document.body.dataset.stage = "river";
  showQuery(riverQuery());
  map.quietIntakes();
  const pts = reaches.flatMap((r) => [segGeom.get(r.sid)[r.i][0]]).map(([x, y]) => [y, x]);
  map.fit([...pts, [lat, lon]]);
  const endKm = view.river.length ? view.river.at(-1).riverKm : (reaches.at(-1)?.b ?? 0);
  const riverMs = Math.min(9000, Math.max(2500, endKm * 25));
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
    return;
  }

  // Beat 3: the pipe, from each intake (or seller) to the systems that buy from it.
  document.body.dataset.stage = "pipe";
  showQuery("call_list_buyers");
  const loc = new Map(view.river.map((r) => [r.pwsid, map.intakeLatLng(r.path.at(-2))]));
  const origin = (pwsid) => {
    for (let p = pwsid; p; p = cl.rows.find((r) => r.pwsid === p)?.via) if (loc.get(p)) return loc.get(p);
    return null;
  };
  const buyers = cl.rows.filter((r) => r.kind === "buyer");
  map.fit([...pts, ...buyers.filter((b) => place.has(b.pwsid)).map((b) => place.get(b.pwsid))]);
  let systems = view.river.length, people = view.river.reduce((n, r) => n + (r.people ?? 0), 0);
  const step = Math.min(70, 4500 / Math.max(1, buyers.length));
  for (const b of buyers) {
    const to = place.get(b.pwsid);
    if (to) {
      loc.set(b.pwsid, to);
      const from = origin(b.via);
      if (from) map.pipe(from, to, [b.name, `buys from ${view.names.get(b.via)}`]);
    }
    appendRow(b);
    systems += 1;
    people += b.people ?? 0;
    if (!skip) {
      captionPipe(systems, people);
      await wait(step);
      if (my !== gen) return;
    }
  }
  captionDone();
  document.body.dataset.stage = "done";
}

// ---------------------------------------------------------------- controls
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-skip]")) skip = true;
});
$("asheboro").addEventListener("click", () => {
  status("");
  show(ASHEBORO);
});
$("emergency").addEventListener("change", () => {
  if (view) show(view.start, { animate: false, at: { lat: view.lat, lon: view.lon } });
});

// Pin mode: the next click on the map snaps to the nearest reach within 2 km.
let pinning = false;
function setPinning(on) {
  pinning = on;
  $("pin").setAttribute("aria-pressed", String(on));
  $("map").classList.toggle("pinning", on);
  if (on) status("Click a stream on the map. The pin snaps to the nearest reach within 2 km.");
}
$("pin").addEventListener("click", () => setPinning(!pinning));
map.leaflet.on("click", (e) => {
  if (!pinning) return;
  const { lat, lng } = e.latlng;
  const hit = snapPin(lat, lng, segIndex);
  if (hit.error) {
    status(`${hit.error}. The previous result is still shown.`, true);
    return;
  }
  setPinning(false);
  status("");
  show({ seg: hit.segId, comid: hit.comid }, { at: { lat, lon: lng } });
});

// Outfall picker: non-stormwater outfalls, searched by facility name or permit ID.
const find = $("find"), list = $("matches");
let matches = [], active = -1;
function renderMatches() {
  list.hidden = !find.value.trim();
  find.setAttribute("aria-expanded", String(!list.hidden));
  list.innerHTML = matches.length
    ? matches.map((o, i) => `<li role="option" id="m${i}" data-id="${esc(o.id)}" aria-selected="${i === active}">${esc(o.name)}<small>${esc(o.id)}</small></li>`).join("")
    : `<li class="none" role="option" aria-disabled="true">No outfall matches. Try a town or a permit ID like NC0026123.</li>`;
  find.setAttribute("aria-activedescendant", active >= 0 ? `m${active}` : "");
}
find.addEventListener("input", () => {
  const q = find.value.trim().toLowerCase();
  matches = q ? outfalls.filter((o) => o.name.toLowerCase().includes(q) || o.id.toLowerCase().includes(q)).slice(0, 40) : [];
  active = matches.length ? 0 : -1;
  renderMatches();
});
function choose(id) {
  find.value = "";
  matches = [];
  renderMatches();
  setPinning(false);
  status("");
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

show(ASHEBORO);

// The Ask panel is optional (spec section 7). It loads last and on its own: if its module fails to
// load or start, the panel is hidden and the map and call list are untouched. Nothing is logged,
// because an error could carry text the user typed.
try {
  const { initPanel } = await import("./agent/panel.js");
  initPanel({ db: Object.assign(db, { rivers }) }); // rivers: the agent's lat/lon starts snap like Drop a pin
} catch {
  $("ask").hidden = true;
}
