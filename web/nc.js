// web/nc.html: the statewide graph (web/data/nc/, tools/nc_build.py) in the tab. Nothing here loads on the main page.
import { openDb } from "./db.js";
import { callListOne, riverSegments, toFixedEven, EMPTY_MESSAGE } from "./calllist.js";
import { buildSegIndex, parseStart, pinParam, roundPin, snapPin } from "./snap.js";
import { esc } from "./esc.js";
import { ncList, PLACED, sourcesByBasin, sourceText, stateLineText } from "./nc-list.js";

const $ = (id) => document.getElementById(id);
const fmt = (n) => (n ?? 0).toLocaleString("en-US");
const status = (t) => { if (!$("status").dataset.failed) $("status").textContent = t; }; // a failure line stays
// A failed load (a 503, the network gone) says so, with a Retry that loads the page and its data again, instead of
// leaving "Loading" on screen. Every load below goes through json() or openDb, so this is the one place it stops.
function failed(err) {
  if (!$("status").dataset.failed) {
    $("status").textContent = `The statewide graph didn't load: ${err.message}. `;
    $("status").dataset.failed = "true";
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = "Retry";
    b.addEventListener("click", () => location.reload());
    $("status").append(b);
  }
  throw err;
}
const json = (p) => fetch(new URL(p, import.meta.url))
  .then((r) => { if (!r.ok) throw new Error(`${p} answered ${r.status}`); return r.json(); })
  .catch(failed);

const t0 = performance.now();
const graphP = json("data/nc/graph.json");
graphP.catch(() => {});
const [geo, outline, intakes] = await Promise.all([json("data/nc/rivers.geojson"), json("data/nc.geojson"), json("data/nc/intakes.geojson")]);

// ---- the map: Leaflet on a canvas, no tiles, every river in one polyline (as on the main page)
const L = globalThis.L;
const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const ll = ([x, y]) => [y, x];
const renderer = L.canvas({ padding: 0.3 });
const map = L.map("map", { renderer, preferCanvas: true, zoomSnap: 0.25, attributionControl: false, minZoom: 6, maxZoom: 14 });
const ncLayer = L.geoJSON(outline, { renderer, interactive: false, style: { color: css("--tidal"), weight: 1.2, fillColor: css("--land"), fillOpacity: 1 } }).addTo(map);
map.fitBounds(ncLayer.getBounds());
const lines = new Map(geo.features.map((f) => [f.properties.id, f.geometry.coordinates.map((l) => l.map(ll))]));
L.polyline([...lines.values()].flat(), { renderer, interactive: false, color: css("--hydro"), weight: 0.7, opacity: 0.45 }).addTo(map);
for (const f of intakes.features) {
  L.circleMarker(ll(f.geometry.coordinates), { renderer, radius: 2.5, weight: 1, color: css("--sewer"), fillColor: css("--paper"), fillOpacity: 1 })
    .bindTooltip(esc(`${f.properties.utility} intake`)).addTo(map);
}
const lit = L.layerGroup().addTo(map);
const segIndex = buildSegIndex(geo);
const rivers = riverSegments(geo);
status("Map ready. Loading the statewide graph into the tab");

// ---- the graph
const graph = await graphP;
const outfalls = new Map(graph.nodes.Outfall.map((o) => [o.id, o]));
const picker = graph.nodes.Outfall.filter((o) => !o.stormwater);
$("outfalls").innerHTML = picker.map((o) => `<option value="${esc(o.id)}">${esc(o.name)}</option>`).join("");
const db = await openDb({ graph }).catch(failed);
const seconds = ((performance.now() - t0) / 1000).toFixed(1);
const n = Object.fromEntries(Object.entries(graph.nodes).map(([k, v]) => [k, v.length]));
status(`Statewide graph ready in ${seconds} s: ${fmt(n.Seg)} river segments in the tab.`);
$("graph-size").textContent = `This graph: ${fmt(graph.counts.nodes)} nodes and ${fmt(graph.counts.relationships)} relationships, `
  + `${fmt(n.Seg)} river segments, ${fmt(n.Outfall)} outfalls, ${fmt(n.Intake)} intakes, ${fmt(n.Utility)} water systems.`;

// Asserted, not typed: the main page's headline, run again here on the statewide graph.
const ash = await callListOne(db, "NC0026123001");
const same = ash.systems === 77 && ash.people === 1322885;
$("asheboro").textContent = `Asheboro WWTP on this graph: ${ash.systems} water systems, ${fmt(ash.people)} people served`
  + (same ? ", the same as the Cape Fear page." : ". The Cape Fear page reads 77 and 1,322,885.");
$("asheboro").dataset.same = same;

// ---- two rivers (B4): one statement from graph.json, run on press
$("two-cypher").textContent = graph.queries.two_rivers;
$("two-run").disabled = false;
$("two-run").addEventListener("click", async () => {
  $("two-run").disabled = true;
  const r = await db.query(graph.queries.two_rivers);
  $("two-rows").innerHTML = r.rows.map((x) => `<tr data-pwsid="${esc(x.pwsid)}"><td>${esc(x.name)}</td>`
    + `<td class="people" data-label="People served">${fmt(x.people)}</td>`
    + `<td data-label="Water from"><ul>${sourcesByBasin(x.feeds).map((s) => `<li>${esc(sourceText(s))}</li>`).join("")}</ul></td></tr>`).join("");
  $("two-table").hidden = false;
  $("two-sum").textContent = `${r.rows.length} water systems, ${fmt(r.rows.reduce((n, x) => n + (x.people ?? 0), 0))} people served. `
    + `${Math.round(r.ms)} ms in the tab.`;
  $("two-run").disabled = false;
});

// ---- a start
async function show(start, { label, sub, placed = null, at }) {
  const t = performance.now();
  const r = await ncList(db, graph.queries, start, rivers);
  const ms = Math.round(performance.now() - t);
  $("answer").hidden = false;
  $("head").textContent = r.rows.length ? `${r.systems} water systems · ${fmt(r.people)} people served` : EMPTY_MESSAGE;
  $("start").innerHTML = `<strong>${esc(label)}</strong>. ${esc(sub)} <span class="muted">(${ms} ms in the tab)</span>`;
  $("placed").hidden = !placed;
  $("placed").textContent = placed ?? "";
  const names = new Map(r.rows.map((x) => [x.pwsid, x.name]));
  const line = r.stateLine && `<tr class="state-line"><td class="km" data-label="River km">${toFixedEven(r.stateLine.river_km, 1)}</td>`
    + `<td colspan="4">${esc(stateLineText(r.stateLine, toFixedEven(r.stateLine.river_km, 0)))}</td></tr>`;
  let html = "", placedLine = false;
  for (const x of r.rows) {
    if (line && !placedLine && x.riverKm > r.stateLine.river_km) [html, placedLine] = [html + line, true];
    const how = x.kind === "intake" ? "Draws from the river" : `Buys water from ${names.get(x.via) ?? x.via}`;
    const phone = x.phone ? `${x.phone}${x.phoneExt ? ` ext. ${x.phoneExt}` : ""}` : "";
    html += `<tr data-pwsid="${esc(x.pwsid)}"><td class="km" data-label="River km">${toFixedEven(x.riverKm, 1)}</td><td>${esc(x.name)}</td>`
      + `<td data-label="How">${esc(how)}</td><td class="people" data-label="People served">${fmt(x.people)}</td>`
      + `<td class="phone" data-label="Phone">${esc(phone)}</td></tr>`;
  }
  if (line && !placedLine) html += line;
  $("rows").innerHTML = html;

  lit.clearLayers();
  const segs = new Set([...r.rows.flatMap((x) => x.path), ...(r.stateLine?.segs ?? [])].filter((id) => lines.has(id)));
  const litLines = [...segs].flatMap((id) => lines.get(id));
  if (litLines.length) L.polyline(litLines, { renderer, interactive: false, color: css("--water"), weight: 3, opacity: 0.9 }).addTo(lit);
  L.marker(at, { icon: L.divIcon({ className: "", html: '<div class="pin-icon"></div>', iconSize: [14, 14], iconAnchor: [7, 7] }), keyboard: false })
    .bindTooltip(esc(label)).addTo(lit);
  map.fitBounds(L.latLngBounds([at, ...litLines.flat()]).pad(0.1), { maxZoom: 10 });
}

async function go(value) {
  const s = parseStart(value, (id) => outfalls.has(id));
  if (s.kind === "default") return;
  history.replaceState(null, "", `?start=${value}`);
  if (s.kind === "outfall") {
    const o = outfalls.get(s.id);
    await show(s.id, { label: o.name, sub: `Permit ${o.npdes_id}, outfall ${o.id}.`, placed: PLACED[o.placed], at: [o.lat, o.lon] });
  } else if (s.kind === "pin") {
    const p = snapPin(s.lat, s.lon, segIndex);
    if (p.error) {
      $("answer").hidden = false;
      $("head").textContent = p.error;
      $("start").textContent = $("placed").textContent = $("rows").innerHTML = "";
      lit.clearLayers();
      return;
    }
    const name = rivers.get(p.segId).name;
    await show({ seg: p.segId, comid: p.comid }, { label: `Pin on ${name ?? "an unnamed stream"}`,
      sub: `${name ?? "An unnamed stream"}, ${fmt(p.m)} m from the pin. Water is followed from this reach downstream.`, at: [s.lat, s.lon] });
  } else status(`Not a start this page reads: ${value}`);
}

map.on("click", (e) => {
  const p = roundPin(e.latlng.lat, e.latlng.lng);
  go(pinParam(p.lat, p.lon));
});
$("q").addEventListener("change", () => {
  const v = $("q").value.trim();
  if (!v) return; // an empty or blank search does nothing (every name includes "")
  const text = v.toUpperCase();
  const o = outfalls.get(v) ?? outfalls.get(text) ?? picker.find((x) => x.name.toUpperCase().includes(text));
  if (o) go(o.id);
  else status(`No outfall matches "${v}".`);
});
await go(new URLSearchParams(location.search).get("start"));

// Offline after one visit: sw.js precaches the main page's files (db.js, the wasm, Leaflet) and answers from any
// cache when the network fails, but it does not control this first visit, so this page's own files go in a cache
// of their own here. The browser's HTTP cache usually serves these requests.
const OWN = ["nc.html", "nc.js", "nc-list.js", "data/nc/graph.json", "data/nc/rivers.geojson", "data/nc/intakes.geojson"];
globalThis.caches?.open("first-call-nc").then((c) => c.addAll(OWN)).catch(() => {});
