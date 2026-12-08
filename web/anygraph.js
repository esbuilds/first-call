// The any-graph page: a built-in example (or the reader's own graph.json + profile.json) opened in relate-wasm in
// this tab, walked by web/engine.js from the profile. Nothing here knows a domain: every word comes from the
// profile or the example's about.json, every number from reach() or removeOne() in this load.
//
// about.json (contract shape) plus four optional fields this page reads:
//   noun: { one, many }            what the target is called ("water system")
//   listed: "text with {vars}"     the list's size wherever a sentence gives it, when one target can take more than one
//                                  row (Relate: "{crates} crates on {total} rows"); else "{total} <noun.many>"
//   nounCount: "var"               the var that counts noun.many itself, for the Supporting records card ("crates")
//   weight: "people served"        the target's weight column heading
//   figures: [{ v, unit }]         the two big figures, by variable name
//   headline: "text with {vars}"   the sentence under them
//   headlineUnnamed: "text"        the sentence instead, for a start the notice names nothing from (NC's other outfalls)
//   caveatUnnamed: "one sentence"  the caveat for such a start, when the example's caveat names the notice's own start
//   floor: "one sentence"          what the count leaves out, under the caveat; with floorShort, the short line
//   floorShort: "one sentence"     goes under the caveat and floor opens from "What this leaves out" (FDA)
//   step, from: "text"             the plate key's "Each column is one more <step> away from <from>.": step
//                                  defaults to the target-to-target carry's words.one, from to "the start"
//   depth0: "label"                the plate's first column ("0 hops" when absent): rows with no target-to-target hop
//   depthN: { one, many }          the other columns, {n} for the hop count (else the carry's words, else "N hops")
//   starts: [{ key, title }]       other starts this example offers (FDA: one per recall); titles only on screen,
//                                  since any count in it was typed, and the page shows counts from its own run
//   counts: { name: { kind?, where?, hops?, minHops?, only?, distinct? } }   named counts over the rows:
//     kind "named"|"reached", where {prop: value} (the target's own properties), hops n (via.length === n) and
//     minHops n (via.length >= n) pick rows; distinct "prop" counts distinct values of prop
//     (else rows); only {prop: value} counts the distinct values all of whose picked rows match. The properties
//     come from one query over the row keys. Relate: {"crates": {"distinct": "crate"}, "testsOnly": {"distinct":
//     "crate", "only": {"tests": true}}} for the crates that reach rustls only through their own test builds.
//     Or { count: "Label", where? }: the nodes of that label in graph.json whose properties match (no run needed).
// Variables, each counted from the reach() rows of this load: {named} {reached} {total} {weight} (sum of weights),
// {depth:N} (rows at depth N), {via:TYPE} (rows whose path has a TYPE hop), {count:Label} (nodes in graph.json),
// and each name in counts.
// Each shows as <span data-v="name">; tools/check_anygraph.py recomputes every one in Node and compares.
import { openDb } from "./db.js";
import { loadProfile } from "./profile.js";
import { reach, removeOne, noticeChain, sourceCheck, pastRecords, sharedKey } from "./engine.js";
import { runStatement, compare, runCut, withRelKeys, atLeast } from "./statement.js";
import { esc } from "./esc.js";

// The only graphs ?graph= opens. NC reuses the main page's graph.json and its cache.
export const EXAMPLES = {
  "nc-water": { title: "NC water", graph: "data/graph.json" },
  "relate-cargo": { title: "Relate's Cargo workspace" },
  "neo4j-npm": { title: "Neo4j's npm packages" },
  "fda-predicates": { title: "FDA predicate lineage" },
};
const DEFAULT = "nc-water";
const MAX_BYTES = 50 * 1024 * 1024;
const $ = (id) => document.getElementById(id);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const fmt = (n) => Number(n).toLocaleString("en-US");
let wasmModule; // compiled once, reused when a second graph opens in this tab

// A fetch that never reached a server (the network is off and the file isn't cached) is marked offline, so the page
// can say the file needs the network once instead of printing the browser's "Failed to fetch".
// The vendored engine's version, for the foot line; fetched once.
const ENGINE = getJson("vendor/relate-wasm/package.json").then((v) => v.version, () => "");

async function getJson(path) {
  let r;
  try {
    r = await fetch(path);
  } catch {
    throw Object.assign(new Error(`${path} needs the network once.`), { offline: true });
  }
  if (!r.ok) throw new Error(`${path}: ${r.status} ${r.statusText}`);
  return r.json();
}

function say(text) {
  $("msg").textContent = text ?? "";
  $("msg").hidden = !text;
}

const PLAIN = /^[A-Za-z_][A-Za-z0-9_]*$/;
/** The target properties about.counts reads, for every row, in one statement. */
async function rowProps(db, p, about, rows) {
  const props = new Set();
  for (const g of Object.values(about.counts ?? {})) {
    if (g.count) continue;
    if (g.distinct) props.add(g.distinct);
    for (const k of Object.keys({ ...g.where, ...g.only })) props.add(k);
  }
  for (const k of props) if (!PLAIN.test(k)) throw new Error(`about.json counts: ${JSON.stringify(k)} is not a plain property name.`);
  const out = new Map();
  if (!props.size || !rows.length) return out;
  const T = p.target, cols = [...props].map((k, i) => `n.${k} AS p${i}`).join(", ");
  const res = await db.query(`UNWIND $keys AS k MATCH (n:${T} {${p.nodes[T].key}: k}) RETURN k AS key, ${cols}`, { keys: rows.map((r) => r.key) });
  for (const r of res.rows) out.set(r.key, Object.fromEntries([...props].map((k, i) => [k, r[`p${i}`]])));
  return out;
}
function groupCount(g, rows, props, graph) {
  if (g.count) return graph?.nodes?.[g.count]?.filter((n) => Object.entries(g.where ?? {}).every(([k, v]) => n[k] === v)).length ?? null;
  const has = (r, cond) => Object.entries(cond ?? {}).every(([k, v]) => props.get(r.key)?.[k] === v);
  const id = (r) => (g.distinct ? props.get(r.key)?.[g.distinct] ?? r.key : r.key);
  const picked = rows.filter((r) => (!g.kind || r.kind === g.kind) && has(r, g.where)
    && (g.hops == null || r.via.length === g.hops) && (g.minHops == null || r.via.length >= g.minHops));
  if (!g.only) return new Set(picked.map(id)).size;
  const all = new Map();
  for (const r of picked) all.set(id(r), (all.get(id(r)) ?? true) && has(r, g.only));
  return [...all.values()].filter(Boolean).length;
}

/** The value of one headline variable, counted from this load's rows. */
function varOf(name, { rows, graph, counts, props }) {
  if (Object.hasOwn(counts ?? {}, name)) return groupCount(counts[name], rows, props, graph);
  const [k, arg] = name.split(":");
  if (k === "named") return rows.filter((x) => x.kind === "named").length;
  if (k === "reached") return rows.filter((x) => x.kind === "reached").length;
  if (k === "total") return rows.length;
  if (k === "weight") return rows.reduce((s, x) => s + (Number(x.weight) || 0), 0);
  if (k === "depth") return rows.filter((x) => x.depth === Number(arg)).length;
  if (k === "via") return rows.filter((x) => x.via.some((h) => h.type === arg)).length;
  if (k === "count") return graph?.nodes?.[arg]?.length ?? null;
  return null;
}
const span = (name, n) => `<span class="v" data-v="${esc(name)}">${fmt(n)}</span>`;
// as(name) gives each variable's data-v (Remove one's after-count is "after", its other counts "after:<name>").
function fill(text, ctx, as = (name) => name) {
  return esc(text).replace(/\{([A-Za-z]+(?::[A-Za-z0-9_]+)?)\}/g, (m, name) => {
    const n = varOf(name, ctx);
    return n == null ? m : span(as(name), n);
  });
}
/**
 * The list's size in words, for every sentence that gives it: "77 water systems", or about.listed counted over these
 * rows when one target can sit on more than one row (Relate: "{crates} crates on {total} rows"). v is the data-v of
 * the row count; the template's other counts become "<v>:<name>".
 */
function sizeOf(rows, { about, noun, ctx }, v = "total") {
  if (!about.listed) return `${span(v, rows.length)} ${esc(noun.many)}`;
  return fill(about.listed, { ...ctx, rows }, (n) => (v === "total" ? n : n === "total" ? v : `${v}:${n}`));
}

// A hop in the profile's own words. Hop a/b are in stored direction; words' {a}/{b} are walked-from/walked-to.
function hopWords(p, hop, names) {
  const c = p.carries.find((x) => x.type === hop.type);
  const [from, to] = c?.along === "in" ? [hop.b, hop.a] : [hop.a, hop.b];
  const nm = (k) => names.get(k) ?? k;
  return c?.words?.hop ? c.words.hop.replace("{a}", nm(from)).replace("{b}", nm(to)) : `${nm(from)} ${hop.type} ${nm(to)}`;
}
// The hop a row came through: the nearest node on its path one depth up (noticeChain's rule), so two carries that
// share a type (Relate's DEPENDS_ON to a crate and to a package) cannot be mistaken for each other.
function upHop(r, depthOf) {
  if (!r.depth) return null;
  const up = (h) => [h.a, h.b].find((k) => k !== r.key && depthOf.get(k) === r.depth - 1);
  const h = r.via.findLast(up);
  return h ? { hop: h, parent: up(h) } : null;
}
// The words for one target-to-target hop: the carry's own when only one carry joins targets, else plain hops.
function deepWords(p) {
  const deep = [...new Map(p.carries.filter((c) => c.from === p.target && c.to === p.target).map((c) => [c.words?.many ?? c.type, c])).values()];
  const words = deep.length === 1 && deep[0].words ? deep[0].words : { one: "hop", many: "hops" };
  // The thing a card names: the carry's own word, or each one when two carries join targets (Relate: "dependency or
  // test dependency"); "relationship" only when a carry has no words.
  const item = deep.length && deep.every((c) => c.words) ? deep.map((c) => c.words.one).join(" or ") : "relationship";
  return { ...words, item, through: deep.map((c) => c.words?.many ?? c.type).join(" and ") || "hops" };
}

/** The relationship Remove one offers first: a worded, removable hop on the most paths (ties by key). */
export function firstRemovable(p, rows) {
  const ok = new Set(p.carries.filter((c) => c.removable && c.words).map((c) => c.type));
  const n = new Map();
  for (const r of rows) for (const k of new Set(r.via.filter((h) => ok.has(h.type)).map((h) => h.relKey))) n.set(k, (n.get(k) ?? 0) + 1);
  return [...n].sort((x, y) => y[1] - x[1] || (x[0] < y[0] ? -1 : 1)).map(([k]) => k);
}

// The walk on the plate: one column per depth, the start on the left, each row joined to the row it came through.
function draw(p, rows, startName, words, about) {
  const W = 640, H = 560, x0 = 40;
  const depths = Math.max(0, ...rows.map((r) => r.depth)) + 1;
  const colX = (d) => x0 + 80 + d * ((W - x0 - 80 - 70) / Math.max(1, depths - 1));
  const at = new Map();
  const cols = Array.from({ length: depths }, (_, d) => rows.filter((r) => r.depth === d));
  // Column captions: the example's own depth0 / depthN labels, else the carry's words where they fit on one line,
  // else "N hops". Each wraps to the room its column has (the first column also keeps clear of "Start"). A letter
  // is about 0.6 of the caption's size, which anygraph.css sets by width.
  const size = matchMedia("(max-width: 760px)").matches ? 20 : matchMedia("(max-width: 1200px)").matches ? 17 : 13;
  const letter = size * 0.6, spacing = depths > 1 ? colX(1) - colX(0) : W - colX(0);
  // The first column keeps clear of "Start"; the last stays inside the drawing's right edge.
  const roomOf = (d) => Math.min(spacing, d === 0 ? 2 * (colX(0) - x0) - 6 * letter : Infinity, d === depths - 1 ? 2 * (W - colX(d)) : Infinity) - letter;
  const hops = (d) => `${d} ${d === 1 ? "hop" : "hops"}`;
  const capOf = (d) => {
    if (d === 0) return about.depth0 ?? hops(0);
    if (about.depthN) return (d === 1 ? about.depthN.one : about.depthN.many).replace("{n}", d);
    const long = `${d} ${d > 1 ? words.many : words.one}`;
    return long.length * letter < spacing ? long : hops(d);
  };
  const wrap = (text, room) => text.split(" ").reduce((lines, w) => {
    const last = lines.at(-1);
    if (last && (last + " " + w).length * letter <= room) lines[lines.length - 1] = last + " " + w;
    else lines.push(w);
    return lines;
  }, []);
  const caps = cols.map((_, d) => wrap(capOf(d), roomOf(d)));
  const lineH = size * 1.2, countY = 24 + (Math.max(...caps.map((c) => c.length)) - 1) * lineH + size * 1.5;
  const top = Math.max(64, countY + 22); // the dots start below the counts
  const mid = top + (H - top) / 2;
  cols.forEach((col, d) => {
    const fit = Math.max(1, Math.floor((H - top - 24) / 10));
    const sub = Math.ceil(col.length / fit), per = Math.ceil(col.length / sub), gap = Math.min(26, (H - top - 24) / per);
    col.forEach((r, j) => at.set(r.key, { x: colX(d) + (j % sub) * 14 - ((sub - 1) * 7), y: mid + (Math.floor(j / sub) - (per - 1) / 2) * gap, r }));
  });
  const start = { x: x0, y: mid };
  const depthOf = new Map(rows.map((r) => [r.key, r.depth]));
  const parentOf = (r) => at.get(upHop(r, depthOf)?.parent) ?? start;
  let g = "";
  for (const q of at.values()) {
    const s = q.r.depth ? parentOf(q.r) : start, cx = (s.x + q.x) / 2;
    g += `<path d="M${s.x} ${s.y} C${cx} ${s.y} ${cx} ${q.y} ${q.x} ${q.y}" class="${q.r.depth ? "e2" : "e1"}"/>`;
  }
  for (const q of at.values()) g += `<circle cx="${q.x}" cy="${q.y}" r="4.5" class="${q.r.kind}"><title>${esc(q.r.name ?? q.r.key)}</title></circle>`;
  g += `<rect x="${start.x - 7}" y="${start.y - 7}" width="14" height="14" transform="rotate(45 ${start.x} ${start.y})" class="start"><title>${esc(startName)}</title></rect>`;
  g += `<text class="cap" x="${start.x}" y="24">Start</text>`;
  cols.forEach((col, d) => {
    const x = colX(d);
    g += `<text class="cap" x="${x}" y="24">${caps[d].map((l, i) => `<tspan x="${x}" dy="${i ? lineH : 0}">${esc(l)}</tspan>`).join("")}</text>`;
    g += `<text class="lbl" x="${x}" y="${countY}" data-v="depth:${d}">${fmt(col.length)}</text>`;
  });
  $("draw").innerHTML = g;
  $("draw").setAttribute("aria-label", `The walk by depth: ${cols.map((c, d) => `${c.length} at depth ${d}`).join(", ")}.`);
}

function profileTable(p, startName) {
  const code = (s) => `<code>${esc(s)}</code>`;
  const T = p.target, w = p.nodes[T].weight;
  const rows = [
    ["Starts at", `${code(p.start.label)} ${esc(startName)}`],
    ["Lists", `${code(T)}${w ? `, weighted by ${code(w)}` : ""}`],
  ];
  if (p.notice) rows.push(["Notice", `${code(p.notice.label)} ${code(p.notice.named)} the ones it names`]);
  rows.push(["Carried by", p.carries.map((c) => `<div class="carry">${code(c.type)} <span class="dir">${esc(c.from)} to ${esc(c.to)}${c.along === "in" ? ", walked against the arrow" : ""}${c.max > 1 ? `, up to ${c.max} hops` : ""}${c.removable ? ", removable" : ""}</span>`
    + `${c.words?.hop ? `<span class="hop">${esc(c.words.hop)}</span>` : ""}${c.where ? `<span class="hop">where ${code(c.where)}</span>` : ""}</div>`).join("")]);
  if (p.sourceCheck?.length) rows.push(["Source check", p.sourceCheck.map((s) => `${esc(s.authority)}, one record per ${code(s.carry)}`).join("<br>")]);
  $("prof").innerHTML = rows.map(([h, d]) => `<tr><th>${h}</th><td>${d}</td></tr>`).join("");
}

function cards(p, about, rows, words, noun, counted) {
  const auth = [...new Set((p.sourceCheck ?? []).map((s) => s.authority))].join(" and ");
  const list = [
    auth && { t: "Source check", o: `Each ${esc(words.item)} behind the list, checked against ${esc(auth)}`, go: "source" },
    { t: "Supporting records", o: `A set of relationships the ${counted} can't do without`, go: "records" },
    { t: "Notice chain", o: `Each ${esc(noun.one)} on the list under the one it came through, back to the first ones reached`, go: "chain" },
    { t: "Remove one", o: `Take one ${esc(words.item)} away and see which ${esc(noun.many)} leave the list`, go: "remove" },
  ].filter(Boolean);
  $("cards").innerHTML = list.map((c) => `<li><button type="button" ${c.go ? `data-go="${c.go}"` : "disabled"}><span class="o">${c.o}</span><span class="t${c.go ? "" : " soon"}">${c.go ? c.t : `${c.t}: coming`}</span></button></li>`).join("");
  $("past").innerHTML = p.snapshots ? `<b>Past records</b> The same walk at each date the example has records for. <button type="button" class="bt" data-go="past">Open</button>` : "";
}

function list(p, about, rows, names, words) {
  const w = p.nodes[p.target].weight;
  $("cols").innerHTML = `<span>Name</span><span class="r">${esc(cap(words.many))}</span>${w ? `<span class="r">${esc(cap(about.weight ?? w))}</span>` : ""}`;
  const depthOf = new Map(rows.map((r) => [r.key, r.depth]));
  $("rows").innerHTML = rows.map((r) => {
    const h = upHop(r, depthOf)?.hop;
    return `<li class="${r.kind}" data-key="${esc(r.key)}"><span class="nm">${esc(r.name ?? r.key)}${r.kind === "named" ? '<small>Named</small>' : ""}${String(r.key) !== String(r.name) ? `<code>${esc(r.key)}</code>` : ""}${h ? `<small class="via">${esc(hopWords(p, h, names))}</small>` : ""}</span>`
      + `<span class="r">${r.depth}</span>${w ? `<span class="r">${r.weight == null ? "" : fmt(r.weight)}</span>` : ""}</li>`;
  }).join("");
  // A phone shows the first rows and a button for the rest; wider screens show them all (anygraph.css).
  $("rows").classList.remove("all");
  $("rows-all").hidden = rows.length <= PHONE_ROWS;
  $("rows-all").innerHTML = `Show all ${span("total", rows.length)}`;
}
const PHONE_ROWS = 10;
$("rows-all").addEventListener("click", () => {
  $("rows").classList.add("all");
  $("rows-all").hidden = true;
});

async function show(db, p, about, startKey, graph, graphKey = null) {
  let r, note = null;
  try {
    r = await reach(db, p, startKey);
  } catch (err) {
    if (startKey === p.start.default) throw err;
    note = err.message.split("\n")[0] + ` Showing ${p.start.default}.`;
    startKey = p.start.default;
    r = await reach(db, p, startKey);
  }
  const rows = r.rows;
  // Two rows with one name (FDA: CARESCAPE R860 twice) carry their keys wherever a sentence names them.
  const seen = new Map();
  for (const x of rows) seen.set(x.name ?? x.key, (seen.get(x.name ?? x.key) ?? 0) + 1);
  const names = new Map(rows.map((x) => [x.key, seen.get(x.name ?? x.key) > 1 ? `${x.name} (${x.key})` : x.name ?? x.key]));
  const S = p.start.label, sn = p.nodes[S].name;
  const startName = sn ? (await db.query(`MATCH (s:${S} {${p.nodes[S].key}: $k}) RETURN s.${sn} AS n`, { k: startKey })).rows[0]?.n ?? startKey : startKey;
  names.set(startKey, startName);
  const words = deepWords(p);
  const noun = about.noun ?? { one: "row", many: "rows" };
  const ctx = { rows, graph, counts: about.counts, props: await rowProps(db, p, about, rows) };
  const size = (list, v) => sizeOf(list, { about, noun, ctx }, v);
  const figs = about.figures ?? [{ v: "named", unit: "named" }, { v: "total", unit: "on the list" }];
  $("figs").innerHTML = figs.map((f) => `<div class="fig"><span class="big">${span(f.v, varOf(f.v, ctx) ?? 0)}</span><span class="unit">${esc(f.unit)}</span></div>`).join("");
  // A start no notice is about (NC: any outfall but Asheboro's) names nothing, so "The notice named 0" would mislead:
  // the example's headlineUnnamed. Only an example that gives one: Relate's and npm's notices never name a target
  // by this rule, and their own headlines say what names what.
  const unnamed = !!(p.notice && r.named?.length === 0 && about.headlineUnnamed);
  const head = unnamed ? about.headlineUnnamed
    : typeof about.headline === "string" ? about.headline : "{named} named, {reached} more reached, {total} in all.";
  $("line").innerHTML = fill(head, ctx);
  // And its caveat: NC's names Asheboro's outfall, so another start takes caveatUnnamed when the example has one.
  const caveat = unnamed && about.caveatUnnamed ? about.caveatUnnamed : about.caveat;
  $("caveat").innerHTML = (about.fix?.text ? `<b>${esc(about.fix.text)}</b> ` : "") + esc([caveat, about.floorShort ?? about.floor].filter(Boolean).join(" "));
  $("floor").hidden = !(about.floorShort && about.floor);
  $("floor-text").textContent = about.floorShort ? about.floor ?? "" : "";
  $("list-caveat").textContent = about.listCaveat ?? caveat ?? "";
  const starts = (about.starts ?? []).filter((x) => x?.key != null && x.title);
  $("starts").hidden = starts.length < 2;
  $("starts").innerHTML = `<span>Start</span>` + starts.map((x) => `<a href="?graph=${encodeURIComponent(graphKey ?? "")}&amp;start=${encodeURIComponent(x.key)}"${String(x.key) === String(startKey) ? ' aria-current="page"' : ""}>${esc(x.title)}</a>`).join("");
  $("k-start").textContent = startName;
  $("k-reach").textContent = `Reached through ${words.through}`;
  $("k-cols").textContent = `Each column is one more ${about.step ?? words.one} away from ${about.from ?? "the start"}.`;
  // The card's noun slot counts the targets themselves (Relate: 22 crates, not 26 rows): about.nounCount names the var.
  const nv = about.nounCount ?? "total";
  cards(p, about, rows, words, noun, `${span(nv, varOf(nv, ctx) ?? rows.length)} ${esc(noun.many)}`);
  draw(p, rows, startName, words, about);
  list(p, about, rows, names, words);
  profileTable(p, startName);
  $("json").textContent = JSON.stringify(p, null, 2);
  $("foot").innerHTML = `${span("statements", r.statements)} read-only statements in relate-wasm ${esc(await ENGINE)}, in this tab, ${Math.round(r.ms)} ms.`
    + (about.credits?.length ? ` Sources: ${about.credits.map((c) => esc(c)).join("; ")}.` : "");
  await ranThis(db, about, startKey, rows, r.statements);
  document.body.dataset.ready = "true";
  keepForOffline(graphKey ? `data/examples/${graphKey}/` : null, p);
  say(note);
  wireRemove(db, p, about, startKey, rows, names, words, noun, size);
  worker?.terminate();
  worker = null;
  tool = { db, p, about, graph, startKey, rows, names, words, noun, size, key: graphKey, dir: graphKey ? `data/examples/${graphKey}/` : null };
  for (const id of PANELS) $(id).hidden = true;
}

// The tools' panels: a card opens its own and closes the others.
let tool = null, worker = null;
const OPEN = { records: openRecords, chain: openChain, source: openSource, past: openPast };
const PANELS = ["sec-remove", "sec-records", "sec-chain", "sec-source", "sec-past"];
document.querySelector(".tools").addEventListener("click", (e) => {
  const go = e.target.closest("[data-go]")?.dataset.go;
  if (!go || !tool) return;
  for (const id of PANELS) $(id).hidden = id !== `sec-${go}`;
  OPEN[go]?.();
  $(`sec-${go}`).scrollIntoView({ block: "start" });
});

// Supporting records: rollback deletion in web/engine-worker.js on its own engine, so the page stays live.
function openRecords() {
  if (worker) return;
  const { db, p, graph, startKey, names, rows, size } = tool;
  const out = $("rec-out");
  out.textContent = "Starting the walks in a worker.";
  worker = new Worker(new URL("./engine-worker.js", import.meta.url), { type: "module" });
  worker.onmessage = ({ data: m }) => {
    if (m.ready) return worker.postMessage({ records: { start: startKey } });
    if (m.progress) return (out.textContent = `${m.progress.phase === "kept" ? "Leaving out" : "Checking alone"}: ${fmt(m.progress.done)} of ${fmt(m.progress.total)}.`);
    if (m.error) return (out.textContent = m.error.split("\n")[0]);
    const r = m.records;
    const typeWords = (t, n) => p.carries.find((c) => c.type === t)?.words?.[n === 1 ? "one" : "many"];
    out.innerHTML = `<p>${span("kept", r.kept.length)} relationships give the same ${size(rows)}. `
      + `${span("alone", r.alone)} of them change the list when left out on their own from the whole graph.</p>`
      + `<ul class="bytype">${Object.entries(r.byType).map(([t, n]) => `<li>${span(`kept:${t}`, n)} ${typeWords(t, n) ? esc(typeWords(t, n)) : `<code>${esc(t)}</code>`}</li>`).join("")}</ul>`
      + `<details class="raw"><summary>The ${fmt(r.kept.length)} relationships</summary><ol class="recs">${r.kept.map((k) => {
        const type = k.slice(0, k.indexOf(":")), [a, b] = k.slice(k.indexOf(":") + 1).split(">");
        return `<li>${esc(hopWords(p, { type, a, b }, names))}</li>`;
      }).join("")}</ol></details>`
      + `<p class="small">${span("walks", r.walks)} walks, ${(r.ms / 1000).toFixed(1)} s, read-only: each one leaves records out by name and nothing is deleted.</p>`;
  };
  worker.onerror = (e) => (out.textContent = `The worker stopped: ${e.message}`);
  worker.postMessage({ open: { wasm: db.wasmModule, graph, profile: p } });
}

// A bundle's optional file (recorded.json, snapshots.json); null when the profile names none or the graph came from
// files. A fetch that fails throws (getJson marks one that never reached a server), so it isn't taken for "none".
async function bundleFile(name) {
  if (!tool.dir || !name) return null;
  return getJson(tool.dir + name);
}
const ONCE = "Open this example while online and it works offline after that.";
const longDate = (iso) => new Date(`${String(iso).slice(0, 10)}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });

// Source check: every hop behind the list asked of its authority (engine.js sourceCheck), live on press; when the
// live record does not answer, the bundle's recorded.json does, and the result says when that was recorded.
// One sentence per sourceCheck entry, one entry at a time (so one host never has more than 4 requests open). An
// entry with "confirms": "record" can only show that the record at the far end exists (openFDA 510(k) has no
// predicate field), so it is counted apart, says so, and lists each hop with its own relationship properties
// (FDA: the quote and the summary PDF), plus the entry's "note".
async function openSource() {
  const { p, rows, names, graph } = tool, out = $("src-out"), my = tool;
  out.textContent = "Asking each authority.";
  const hops = rows.flatMap((r) => r.via);
  let noRecording = false;
  const recorded = await bundleFile("recorded.json").catch(() => ((noRecording = true), null));
  const props = new Map();
  for (const [group, list] of Object.entries(graph?.rels ?? {})) for (const r of list) if (r.p) props.set(`${group.split(">")[0]}:${r.a}>${r.b}`, r.p);
  const propHtml = (pr) => Object.entries(pr ?? {}).filter(([, v]) => typeof v === "string")
    .map(([k, v]) => (/^https?:\/\//.test(v) ? ` <a href="${esc(v)}" rel="noopener">${esc(k)}</a>` : ` <span class="quote">"${esc(v)}"</span>`)).join("");
  try {
    const parts = [], differs = [];
    let used = null, answered = 0;
    // Checks of the relationship itself first, record-only checks after.
    for (const c of [...(p.sourceCheck ?? [])].sort((x, y) => (x.confirms === "record") - (y.confirms === "record"))) {
      const mine = hops.filter((h) => h.type === c.carry);
      if (!mine.length) continue;
      const r = await sourceCheck(p, mine, { recorded, db: tool.db });
      if (tool !== my) return;
      used ??= r.usedRecorded ? r.recordedOn : null;
      for (const d of r.differs) differs.push(d);
      answered += r.hops - r.unanswered;
      const w = p.carries.find((x) => x.type === c.carry)?.words, many = (r.hops === 1 ? w?.one : w?.many) ?? c.carry, v = (k, n) => span(`sc:${c.carry}:${k}`, n);
      const miss = r.unanswered ? ` ${v("unanswered", r.unanswered)} got no answer.` : "";
      if (c.confirms === "record") {
        const seen = new Set();
        const list = mine.filter((h) => !seen.has(h.relKey) && seen.add(h.relKey));
        parts.push(`<p>For ${v("hops", r.hops)} ${esc(many)}, the check confirms only that the record at the far end is on the ${esc(c.authority)} list: ${v("matched", r.matched)} of ${fmt(r.hops)}.${miss}${c.note ? ` ${esc(c.note)}` : ""}</p>`
          + `<ul class="differs">${list.map((h) => `<li>${esc(hopWords(p, h, names))}.${propHtml(props.get(h.relKey))}</li>`).join("")}</ul>`);
      } else parts.push(`<p>${v("matched", r.matched)} of ${v("hops", r.hops)} ${esc(many)} ${r.matched === 1 ? "matches" : "match"} the record at ${esc(c.authority)}.${miss}</p>`);
    }
    out.innerHTML = parts.join("")
      // "Asked live" only when a live record answered; when none did, say so.
      + (used ? `<p class="small">The live records didn't answer, so these are the answers saved on ${esc(longDate(used))}.</p>`
        : answered ? `<p class="small">Asked live just now.</p>`
          : `<p class="small">No record answered here, live or recorded.${noRecording ? ` The recorded answers need the network once. ${ONCE}` : ""}</p>`)
      + (differs.length ? `<p>${span("sc:differs", differs.length)} differ:</p><ul class="differs">${differs.map((d) => `<li>${esc(hopWords(p, d, names))}. ${esc(d.said)}</li>`).join("")}</ul>` : "");
  } catch (err) {
    out.textContent = err.message.split("\n")[0];
  }
}

// Past records: the same walk at each date of the bundle's snapshots.json (engine.js pastRecords). The table keeps
// the first date, every date where the list changes, and the last.
async function openPast() {
  const { db, p, startKey, noun, about } = tool, out = $("past-out"), my = tool;
  out.textContent = "Walking each date.";
  try {
    let snaps;
    try {
      snaps = await bundleFile(p.snapshots);
    } catch (err) {
      return (out.textContent = err.offline ? `Past records need the network once. ${ONCE}` : err.message);
    }
    if (!snaps) return (out.textContent = "This graph has no snapshots.");
    const { dates, lists } = await pastRecords(db, p, startKey, snaps);
    if (tool !== my) return;
    const nm = (r) => esc(tool.names.get(r.key) ?? r.name ?? r.key);
    const shown = [];
    let prev = null;
    lists.forEach((list, i) => {
      const keys = new Set(list.map((r) => r.key));
      const came = prev ? list.filter((r) => !prev.has(r.key)) : [];
      const went = prev ? [...prev.values()].filter((r) => !keys.has(r.key)) : [];
      if (i === 0 || i === lists.length - 1 || came.length || went.length) shown.push({ i, list, came, went });
      prev = new Map(list.map((r) => [r.key, r]));
    });
    // Two rows on one day (Relate: two lockfile commits on November 8) tell themselves apart by the time, when the
    // date has one.
    const day = (d) => String(d).slice(0, 10);
    const when = (d) => longDate(d) + (shown.filter((x) => day(dates[x.i]) === day(d)).length > 1 && /T\d\d:\d\d/.test(d) ? `, ${String(d).slice(11, 16)} UTC` : "");
    const rowsHtml = shown.map(({ i, list, came, went }) => `<tr><td>${esc(when(dates[i]))}</td><td class="r">${span(`past:${i}`, list.length)}</td>`
      + `<td>${came.length ? `<span class="in">Joins: ${came.map(nm).join(", ")}</span>` : ""}${went.length ? `<span class="out">Leaves: ${went.map(nm).join(", ")}</span>` : ""}</td></tr>`).join("");
    out.innerHTML = `<p>The walk from the same start at each of ${span("past:dates", dates.length)} dates, ${esc(longDate(dates[0]))} to ${esc(longDate(dates.at(-1)))}. Dates where the list changes:</p>`
      + `<table class="past-t"><thead><tr><th>Date</th><th class="r">${esc(about.listed ? "Rows" : cap(noun.many))}</th><th>Change</th></tr></thead><tbody>${rowsHtml}</tbody></table>`;
  } catch (err) {
    out.textContent = err.message.split("\n")[0];
  }
}

// Notice chain: each row under the row one depth up on its path (engine.js noticeChain).
function openChain() {
  const { p, rows, names } = tool;
  const tree = (ns) => `<ul>${ns.map((n) => `<li data-key="${esc(n.key)}"><span>${esc(names.get(n.key) ?? n.name ?? n.key)}</span>${n.children.length ? tree(n.children) : ""}</li>`).join("")}</ul>`;
  $("chain-out").innerHTML = tree(noticeChain(rows, p).roots);
}

// "Relate ran this": the example's one statement beside the walk, run here, its rows checked against the walk's.
// A statement that fails, or an example without one (your own graph, a copy from Neo4j), shows no line.
const planLines = (n, d = 0) => [`${"  ".repeat(d)}${n.operator}${n.actual?.rows != null ? ` (${fmt(n.actual.rows)} rows)` : ""}${n.details ? `: ${n.details}` : ""}`,
  ...(n.children ?? []).map((c) => planLines(c, d + 1))].join("\n");
async function ranThis(db, about, startKey, walkRows, walkStatements) {
  const box = $("ran");
  box.hidden = true;
  box.open = false;
  $("ran-plan-box").open = false;
  $("ran-plan").textContent = "";
  if (!about.statement) return;
  let one;
  try {
    one = await runStatement(db, about, startKey, about.ran?.queries ?? {});
  } catch {
    return;
  }
  if (!one) return;
  const c = compare(one.rows, walkRows), n = fmt(one.rows.length);
  const off = [c.missing.length && `${fmt(c.missing.length)} of the walk's rows missing`, c.extra.length && `${fmt(c.extra.length)} it doesn't list`,
    c.depthOff.length && `${fmt(c.depthOff.length)} at another depth`].filter(Boolean).join(", ");
  $("ran-sum").textContent = `Relate ran this: one statement, ${n} rows, ${Math.round(one.ms)} ms. `
    + (c.same ? `Same ${n} rows${one.depths ? ", each at the same depth," : ""} as the walk's ${fmt(walkStatements)} statements.` : `It differs from the walk: ${off}.`);
  $("ran-note").textContent = about.statementNote ?? "";
  $("ran-note").hidden = !about.statementNote;
  $("ran-cypher").textContent = one.cypher.trim();
  $("ran-plan-box").ontoggle = async () => {
    if (!$("ran-plan-box").open || $("ran-plan").textContent) return;
    $("ran-plan").textContent = "Running it again as PROFILE.";
    try {
      $("ran-plan").textContent = planLines((await db.query(one.cypher, one.params, { profile: true })).plan.root);
    } catch (err) {
      $("ran-plan").textContent = err.message.split("\n")[0];
    }
  };
  box.hidden = false;
}

function wireRemove(db, p, about, startKey, rows, names, words, noun, size) {
  const keys = firstRemovable(p, rows);
  const sel = $("rm-pick");
  sel.innerHTML = keys.map((k) => {
    const [type, rest] = [k.slice(0, k.indexOf(":")), k.slice(k.indexOf(":") + 1)];
    const [a, b] = rest.split(">");
    return `<option value="${esc(k)}">${esc(hopWords(p, { type, a, b }, names))}</option>`;
  }).join("");
  $("rm-head").textContent = `Remove one ${words.item}`;
  $("rm-go").onclick = async () => {
    $("rm-go").disabled = true;
    $("rm-out").textContent = "Walking again without it.";
    const k = sel.value;
    try {
      const { after, lost } = await removeOne(db, p, startKey, k);
      // The same removal as one statement, the relationship refused inside the path search (statement.js runCut);
      // where this engine can't run that form, the example's own note says why.
      let one = "";
      if (about.statement && about.ran?.cuts) {
        const cut = await runCut(db, about, startKey, k);
        const same = cut.keys.length === after.length && after.every((x) => cut.keys.includes(String(x.key)));
        one = `<p class="small">${same ? `One statement, with it refused inside the path search, gives the same ${fmt(after.length)} rows, ${Math.round(cut.ms)} ms.`
          : `One statement, with it refused inside the path search, gives ${fmt(cut.keys.length)} rows, not the walk's ${fmt(after.length)}.`}</p>`;
      } else if (about.statement && about.cutNote) one = `<p class="small">${esc(about.cutNote)}</p>`;
      $("rm-out").innerHTML = `<p>Without it the list has ${size(after, "after")}. ${lost.length ? `${span("lost", lost.length)} leave it:` : "None leave it: another path reaches each one."}</p>`
        + (lost.length ? `<ul>${lost.map((x) => `<li>${esc(names.get(x.key) ?? x.name ?? x.key)}</li>`).join("")}</ul>` : "") + one;
    } catch (err) {
      $("rm-out").textContent = err.message.split("\n")[0];
    }
    $("rm-go").disabled = false;
  };
}

/** A local file, refused before reading when it is over 50 MB, parsed with its own message when it is not JSON. */
async function readJson(file, what) {
  if (!file) throw new Error(`Choose a ${what} file.`);
  if (file.size > MAX_BYTES) throw new Error(`This file is ${Math.round(file.size / (1024 * 1024))} MB; the page takes up to 50 MB.`);
  try {
    return JSON.parse(await file.text());
  } catch (err) {
    throw new Error(`${what} is not valid JSON: ${err.message}`);
  }
}

/** graph.json in the examples' shape, or one line naming the first field that isn't, before openDb reads it. */
function checkGraph(g) {
  const obj = (v) => v != null && typeof v === "object" && !Array.isArray(v);
  const bad = (field, what) => {
    throw new Error(`graph.json ${field} must be ${what}, in the shape the examples use.`);
  };
  if (!obj(g)) bad("", "an object");
  if (!obj(g.load)) bad("load", "an object of load statements");
  if (!Array.isArray(g.load.indexes) || g.load.indexes.some((x) => typeof x !== "string")) bad("load.indexes", "a list of statements");
  for (const k of ["nodes", "rels"]) {
    if (!obj(g.load[k])) bad(`load.${k}`, "an object of statements, one per name");
    for (const [n, v] of Object.entries(g.load[k])) if (typeof v !== "string") bad(`load.${k}.${n}`, "a statement");
    if (!obj(g[k])) bad(k, "an object of row lists, one per name");
    for (const [n, v] of Object.entries(g[k])) if (!Array.isArray(v)) bad(`${k}.${n}`, "a list of rows");
  }
}

/** Each carry has at least one relationship in the graph, else one line: a mistyped type is not a quiet short list. */
async function checkCarries(db, p) {
  for (const c of p.carries) {
    const { rows } = await db.query(`MATCH (:${c.from})-[r:${c.type}]->(:${c.to}) RETURN 1 AS x LIMIT 1`, {});
    if (!rows.length) throw new Error(`No ${c.type} relationships between ${c.from} and ${c.to} in this graph.`);
  }
}

async function openOwn() {
  try {
    const graph = await readJson($("f-graph").files[0], "graph.json");
    const raw = await readJson($("f-prof").files[0], "profile.json");
    const p = loadProfile(raw);
    checkGraph(graph);
    const shared = sharedKey(graph, p);
    if (shared) throw new Error(shared);
    say("Opening your graph in this tab.");
    const db = await openDb({ graph, queries: {}, wasm: wasmModule });
    wasmModule ??= db.wasmModule;
    await checkCarries(db, p);
    pick(null);
    await show(db, p, { title: p.title, caveat: "Your graph, opened in this tab. Nothing was sent anywhere." }, p.start.default, graph);
    toTop();
  } catch (err) {
    say(err.message.split("\n")[0]);
  }
}

// From Neo4j: web/remote.js reads the profile's labels and types (read transactions only) into a graph.json in this
// tab, the connection closes, and every tool runs on relate-wasm here. remote.js, and the driver it imports, load
// only on this press. The password is read once from its field, which is then cleared; nothing is stored.
// The panel's own status line, so a person at the form sees what the top line says.
// A command-line flag in it (--ws-allow-origin) stays on one line: a phone would otherwise break it at the hyphen.
function nsay(text) {
  say(text);
  $("n-msg").innerHTML = esc(text ?? "").replace(/(^|\s)(--[a-z][a-z-]*)/g, '$1<span class="nb">$2</span>');
}
const toTop = () => {
  scrollTo(0, 0);
  document.querySelector(".pane").scrollTo(0, 0);
};

async function openNeo4j() {
  const pass = $("n-pass");
  try {
    // With no file, the open example's profile, and its words too (headline, figures, labels); the caveat says
    // where this copy came from.
    const own = $("n-prof").files[0];
    const p = own ? loadProfile(await readJson(own, "profile.json")) : tool?.p;
    if (!p) throw new Error("Choose a profile.json, or open an example first and its profile is used.");
    const words = own ? { title: p.title } : { ...tool.about, starts: null, statement: null, cutStatement: null, cutNote: null, ran: null };
    const { openRemote, copyIn } = await import("./remote.js");
    nsay("Connecting to Neo4j.");
    const remote = await openRemote({ uri: $("n-uri").value.trim(), user: $("n-user").value.trim() || "neo4j", password: pass.value, database: $("n-db").value.trim() || "neo4j" });
    pass.value = "";
    let graph;
    try {
      graph = await copyIn(remote, p, { onProgress: ({ what, rows }) => nsay(`Reading ${what}: ${fmt(rows)} rows.`) });
    } finally {
      await remote.close();
    }
    // The open example's profile on a database that has none of its labels: say what to do next, not just what's missing.
    const ex = EXAMPLES[tool.key]?.title ?? tool.about.title;
    const next = own ? "" : ` That is ${ex}'s profile; for another database, add a profile.json for it (field list in docs/page.md).`;
    if (!own && !graph.counts.nodes) throw new Error(`This database has none of ${ex}'s labels. Add a profile.json for it: field list in docs/page.md.`);
    const shared = sharedKey(graph, p);
    if (shared) throw new Error(shared);
    nsay("Opening the copy in this tab.");
    const db = await openDb({ graph, queries: {}, wasm: wasmModule });
    wasmModule ??= db.wasmModule;
    try {
      await checkCarries(db, p);
    } catch (err) {
      throw new Error(err.message + next);
    }
    pick(null);
    // The counts the tab's store holds, read back, not the rows sent: what the tools will walk.
    const count = async (q) => (await db.query(q, {})).rows[0]?.n ?? 0;
    const copied = `Copied ${fmt(await count("MATCH (n) RETURN count(n) AS n"))} nodes and ${fmt(await count("MATCH ()-[r]->() RETURN count(r) AS n"))} relationships from Neo4j.`;
    // The copied line once, under the headline; The list keeps the example's own note; no banner on success.
    await show(db, p, { ...words, caveat: `${copied} Read only: nothing was written to the database, and the connection is closed.`, listCaveat: words.caveat ?? "" }, p.start.default, graph);
    say(null);
    $("n-msg").textContent = copied;
    toTop();
  } catch (err) {
    pass.value = "";
    nsay(err.message.split("\n")[0]);
  }
}

function pick(key) {
  document.querySelectorAll(".pick a[data-ex]").forEach((a) => (a.dataset.ex === key ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
}

// asked: the line about the example asked for, kept when NC can't open either (offline, neither opened before).
async function open(key, start, note, asked = null) {
  pick(key);
  const ex = EXAMPLES[key], dir = `data/examples/${key}/`;
  say(note ?? `Opening ${ex.title} in this tab.`);
  let parts;
  try {
    parts = await Promise.all([getJson(`${dir}profile.json`).then(loadProfile), getJson(`${dir}about.json`), getJson(ex.graph ?? `${dir}graph.json`)]);
  } catch (err) {
    // A listed example whose bundle is missing or broken: say so and open NC, never a blank page. One never opened
    // while online, with the network off now, gets a plain line, and keeps it when NC can't open either.
    const why = err.offline ? `${ex.title} needs the network once. Open it while online and it works offline after that.` : `${ex.title} did not open (${err.message.split("\n")[0]}).`;
    if (key !== DEFAULT) return open(DEFAULT, null, `${why} Showing NC water.`, why);
    return say(asked ?? (err.offline ? why : `${ex.title} did not open: ${err.message.split("\n")[0]}`));
  }
  const [p, about, graph] = parts;
  try {
    // "Relate ran this" (statement.js): a saved statement reads data/queries.json, and a cut form that needs a newer
    // relate-wasm checks the vendored one; where it runs, the tab keys its copy's relationships for it.
    const ran = { queries: {}, cuts: !!about.cutStatement };
    if (about.statement?.query) ran.queries = await getJson("data/queries.json").catch(() => ({}));
    if (about.cutNeeds) ran.cuts = atLeast(await getJson("vendor/relate-wasm/package.json").then((v) => v.version).catch(() => "0"), about.cutNeeds);
    about.ran = ran;
    const db = await openDb({ graph: ran.cuts ? withRelKeys(graph, about.cutKeys) : graph, queries: {} });
    wasmModule = db.wasmModule;
    await show(db, p, about, start ?? p.start.default, graph, key);
    if (note) say([note, $("msg").hidden ? "" : $("msg").textContent].filter(Boolean).join(" "));
  } catch (err) {
    say(`${ex.title} did not open: ${err.message.split("\n")[0]}`);
  }
}

// Offline after one visit: every same-origin file this load fetched goes into web/sw.js's cache, which answers
// when the network is off. Done from the page, so sw.js's list and the main page's cold load stay as they are.
// The tools' own files load on press (engine-worker.js, and an example's recorded.json and snapshots.json), so they
// are named here, and Source check and Past records work offline without having been pressed online.
// ponytail: the page re-requests what it just fetched (the HTTP cache answers most); a sw.js block would refetch too.
function keepForOffline(dir, p) {
  if (!("caches" in window)) return;
  const own = dir ? [p.sourceCheck?.length && "recorded.json", typeof p.snapshots === "string" && p.snapshots].filter(Boolean).map((f) => new URL(dir + f, location.href).href) : [];
  const urls = [location.origin + location.pathname, new URL("./engine-worker.js", import.meta.url).href, ...own, ...performance.getEntriesByType("resource").map((e) => e.name)]
    .filter((u) => u.startsWith(location.origin + "/") && !u.endsWith("/sw.js"));
  // One at a time, so a bundle without a recorded.json doesn't keep the rest out of the cache.
  caches.open("first-call").then((c) => Promise.all([...new Set(urls)].map((u) => c.add(u).catch(() => {})))).catch(() => {});
}

const q = new URLSearchParams(location.search);
const asked = q.get("graph") ?? DEFAULT;
$("f-go").addEventListener("click", openOwn);
$("n-go").addEventListener("click", openNeo4j);
// An old line clears while the address is typed, not on change: change fires on the press of Copy in, and a line
// shrinking then (the pane scrolled to its end) moved the button before the release, so no click landed.
$("n-uri").addEventListener("input", () => nsay(null));
$("n-uri").addEventListener("change", async () => {
  try {
    if ($("n-uri").value.trim()) (await import("./remote.js")).checkUri($("n-uri").value.trim(), location.protocol);
  } catch (err) {
    nsay(err.message.split("\n")[0]);
  }
});
if (Object.hasOwn(EXAMPLES, asked)) open(asked, q.get("start"));
else open(DEFAULT, null, `No example called ${asked}. Showing NC water.`);
