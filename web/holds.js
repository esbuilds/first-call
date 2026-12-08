// What holds up the list: the few relationships in the store that the call list rests on.
//
// The method is Witness's rollback deletion: take each relationship away in turn and leave it out when
// the answer stays the same, where the answer is which systems the river reaches and which systems the
// sales reach. What is left is one minimal set: with only it in the store, removing any one of it changes
// the list. It is one of several, because braided channels give the river more than one way down, and the
// order tried decides which. Candidates are FLOWS_TO, DRAWS_FROM and BUYS_FROM, in graph.json order.
// DISCHARGES_TO (the outfall's own reach) and OPERATES (which system runs an intake) come with the rows and
// are not tried.
//
// This runs on its own copy of the store (a Worker's, or a test's), never the page's: it really takes the
// relationships away (TAKE) inside a relate-wasm 1.6.0 transaction, and asks call_list_one, unchanged, after
// each one. A take the list needs is rolled back; one it doesn't need is committed.
//
// ponytail: DELETE in a transaction, not a $cut list in the statement. On relate-wasm 1.5.0 a WHERE after
// ALL SHORTEST is applied to the shortest paths already picked (cut the short side of a braid and the long
// side is lost); any predicate inside the {0,200} quantifier, and allShortestPaths with a WHERE once a cut
// leaves a target unreachable, each run past 20 s. relate-wasm 1.6.0 filters during the search (#1270), so a $cut
// statement is possible now; it would need a key on each river link (docs/relate.md), so it is not done here.

import { esc } from "./esc.js";
import { pinOffset } from "./calllist.js";

export const TAKE = {
  FLOWS_TO: "UNWIND $rows AS r MATCH (:Seg {id: r.a})-[x:FLOWS_TO]->(:Seg {id: r.b}) DELETE x",
  DRAWS_FROM: "UNWIND $rows AS r MATCH (:Intake {id: r.a})-[x:DRAWS_FROM]->(:Seg {id: r.b}) DELETE x",
  BUYS_FROM: "UNWIND $rows AS r MATCH (:Utility {pwsid: r.a})-[x:BUYS_FROM]->(:Utility {pwsid: r.b}) DELETE x",
};

/** Every candidate relationship in graph.json order: {type, key, rel}, key "a>b" (seg>seg, intake>seg, buyer>seller). */
export function candidates(graph) {
  return ["FLOWS_TO", "DRAWS_FROM", "BUYS_FROM"].flatMap((type) => graph.rels[type].map((rel) => ({ type, key: `${rel.a}>${rel.b}`, rel })));
}

/** Take cands (one type or several) out of db's store. */
export async function take(db, cands) {
  for (const type of Object.keys(TAKE)) {
    const rows = cands.filter((c) => c.type === type).map((c) => ({ a: c.rel.a, b: c.rel.b }));
    if (rows.length) await db.query(TAKE[type], { rows });
  }
}

/**
 * Which list: {name, params} for call_list_one, call_list_one_seg (a pin) or call_list_many (a storm box), as the
 * page runs it; an outfall id alone means call_list_one with the defaults (permanent sales, three deep).
 */
export const listOf = (list) => (typeof list === "string"
  ? { name: "call_list_one", params: { start_id: list, include_emergency: false, max_sales: 3 } } : list);

/** The list's rows on db's store as it stands. */
export async function listRows(db, list) {
  const { name, params } = listOf(list);
  return (await db.query(db.queries[name], params)).rows;
}

/** The answer rollback deletion keeps: river systems and the systems sales reach, each sorted. */
export const answerOf = (rows) => JSON.stringify([
  rows.filter((r) => r.kind === "intake").map((r) => r.pwsid).sort(),
  rows.filter((r) => r.kind !== "intake").map((r) => r.pwsid).sort(),
]);

/** The relationships the rows' own paths use, as keys. path = [start, segs..., intake, seller, buyers...]. */
export function pathKeys(rows) {
  const keys = new Set();
  for (const r of rows) {
    const segs = r.path.slice(1, r.path.length - r.sales_deep - 2);
    const intake = r.path[segs.length + 1];
    const sales = r.path.slice(segs.length + 2);
    for (let i = 1; i < segs.length; i++) keys.add(`${segs[i - 1]}>${segs[i]}`);
    keys.add(`${intake}>${segs.at(-1)}`);
    for (let i = 1; i < sales.length; i++) keys.add(`${sales[i]}>${sales[i - 1]}`);
  }
  return keys;
}

/**
 * The list with c taken away, inside a transaction that is always rolled back (finally), so the store is as it was.
 * A failed statement leaves the transaction failed; rollback() is what clears it.
 */
export async function listWithout(db, list, c) {
  db.begin();
  try {
    await take(db, [c]);
    return await listRows(db, list);
  } finally {
    db.rollback();
  }
}

/**
 * Rollback deletion over cands, in order, on db's own store. Returns {kept, runs, base}: kept is the minimal
 * set, base the full list's rows. The store is left holding only kept of the candidates.
 * A candidate that no row's path uses is taken away without a run: every row keeps its path, so every system
 * stays, and taking a relationship away never adds one. That is the answer the plain method gives, with one
 * run per relationship on a path instead of one per relationship in the store. Those are taken in batches,
 * just before the next run.
 * A candidate that is run is taken inside a transaction: committed when the answer stays the same, rolled back
 * when it changes (so it stays in the store and is kept).
 * onEach(i, n, runs) is awaited after each run (the Worker posts progress there).
 */
export async function holdsUp(db, list, cands, { onEach = null } = {}) {
  const base = await listRows(db, list);
  const want = answerOf(base);
  let onPath = pathKeys(base);
  let pending = [];
  const kept = [];
  let runs = 1;
  for (let i = 0; i < cands.length; i++) {
    const c = cands[i];
    if (!onPath.has(c.key)) {
      pending.push(c);
      continue;
    }
    await take(db, pending);
    pending = [];
    db.begin();
    let same = false, rows = null;
    try {
      await take(db, [c]);
      rows = await listRows(db, list);
      runs++;
      same = answerOf(rows) === want;
    } finally {
      if (same) db.commit();
      else db.rollback();
    }
    if (same) onPath = pathKeys(rows);
    else kept.push(c);
    if (onEach) await onEach(i, cands.length, runs);
  }
  await take(db, pending);
  return { kept, runs, base };
}

/** With only kept left, the list after taking each one away in turn: [{c, rows}]. Each take is rolled back. */
export async function eachTaken(db, list, kept, { onEach = null } = {}) {
  const out = [];
  for (const c of kept) {
    out.push({ c, rows: await listWithout(db, list, c) });
    if (onEach) await onEach(out.length - 1, kept.length);
  }
  return out;
}

// ---------------------------------------------------------------- the page (#holds)
// run(box, ctx) on the press: builds the worker, shows progress, then the headline, the three groups and the map.
// ctx: {db, kind, start, cut, includeEmergency, maxSales, map, segGeom, segs, names, isCurrent}. Everything on screen
// comes from the worker's runs.

const int = (n) => n.toLocaleString("en-US");
const plural = (n, one, many) => `${int(n)} ${n === 1 ? one : many}`;
const GROUPS = [["FLOWS_TO", "River reaches", "reach", "reaches"], ["DRAWS_FROM", "Intakes", "intake", "intakes"], ["BUYS_FROM", "Sale records", "sale record", "sale records"]];
const PHASE = { count: "Taking each relationship away in turn", check: "With only those left, taking each away", whole: "From the whole store, taking each away alone", reverse: "The same in reverse order" };

let workers = [], layer = null;

/**
 * The list the page shows, as {name, params} for the worker: outfall, pin or storm box, with the page's sales settings.
 * ctx.cut is a struck sale ("buyer>seller"): then the list on screen is call_list_cut(_seg) without it, as calllist.js runs it.
 */
export function listFor(ctx) {
  const common = { include_emergency: ctx.includeEmergency, max_sales: ctx.maxSales };
  if (ctx.kind === "storm") return { name: "call_list_many", params: { ids: ctx.start.ids, ...common } };
  const [name, cut] = ctx.cut ? ["call_list_cut", { cut: [ctx.cut] }] : ["call_list_one", {}];
  if (ctx.kind === "pin") {
    return { name: `${name}_seg`, params: { start_id: `pin:${ctx.start.comid}`, seg_id: ctx.start.seg, ...pinOffset(ctx.segs.get(ctx.start.seg), ctx.start.comid), ...common, ...cut } };
  }
  return { name, params: { start_id: ctx.start, ...common, ...cut } };
}

/** A strike or its undo changes the list on screen: drop the answer, the map layer and the runs that belonged to the old one. */
export function forget(box) {
  workers.forEach((w) => w.terminate());
  workers = [];
  layer?.clearLayers();
  const out = box.querySelector("#holds-out");
  out.hidden = true;
  out.replaceChildren();
  box.querySelector("[data-holds]").disabled = false;
}

/** What a held relationship is, in words. */
function labelOf(c, ctx) {
  const [a, b] = c.key.split(">"), nm = (p) => ctx.names.get(p) ?? p;
  if (c.type === "BUYS_FROM") return `${nm(a)} buys from ${nm(b)}`;
  if (c.type === "DRAWS_FROM") {
    const i = ctx.db.graph.nodes.Intake.find((x) => x.id === a);
    return `${nm(i.pwsid)}'s intake ${i.name ? `(${i.name}) ` : ""}on reach ${b}`;
  }
  const river = ctx.segs.get(b)?.name;
  return `${river ? `${river}, ` : ""}reach ${a} into ${b}`;
}

/** The list without one: in words, from the worker's diff. */
function changeText(t, ctx) {
  const people = (ids) => ids.reduce((n, p) => n + (ctx.people.get(p) ?? 0), 0);
  const parts = [];
  if (t.gone.length) parts.push(`${plural(t.gone.length, "system leaves", "systems leave")} the list (${int(people(t.gone))} people)${t.gone.length <= 4 ? `: ${t.gone.map((p) => esc(ctx.names.get(p) ?? p)).join(", ")}` : ""}`);
  if (t.moved.length) parts.push(`${plural(t.moved.length, "river system stays", "river systems stay")} on through a sale record instead${t.moved.length <= 4 ? `: ${t.moved.map((p) => esc(ctx.names.get(p) ?? p)).join(", ")}` : ""}`);
  return parts.length ? parts.join("; ") : "the list stays the same";
}

/** The map: only the held reaches and intakes, the one taken away dashed. */
function drawMap(ctx, held, takenKey = null) {
  const kept = held.kept;
  const m = ctx.map;
  if (!layer) {
    layer = L.layerGroup();
    // ponytail: wraps clear() as showTrace does, so the next start drops this layer with everything else
    const clear = m.clear;
    m.clear = (...a) => { layer.clearLayers(); layer.remove(); return clear(...a); };
  }
  layer.clearLayers();
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const map = (v) => css(`--map-${v}`) || css(`--${v}`); // the map's dark plate (wave 7 H)
  const ink = map("ink"), muted = map("muted"), hollow = map("hollow") || "#fff";
  const ll = ([lon, lat]) => [lat, lon];
  const reach = (seg, key) => {
    const off = key === takenKey;
    for (const line of ctx.segGeom.get(seg) ?? []) L.polyline(line.map(ll), { interactive: false, color: off ? muted : ink, weight: off ? 3 : 4.5,
      opacity: 0.9, dashArray: off ? "3 6" : null, lineCap: "round" }).addTo(layer);
  };
  for (const seg of new Set(held.base.map((r) => r.path[1]))) reach(seg, null); // each start's own reach
  for (const c of kept.filter((c) => c.type === "FLOWS_TO")) reach(c.key.split(">")[1], c.key);
  for (const c of kept.filter((c) => c.type === "DRAWS_FROM")) {
    const i = ctx.db.graph.nodes.Intake.find((x) => x.id === c.key.split(">")[0]);
    const off = c.key === takenKey;
    L.circleMarker([i.lat, i.lon], { radius: 6, weight: 2.5, color: off ? muted : ink, fillColor: hollow, fillOpacity: 1, dashArray: off ? "2 3" : null })
      .bindTooltip(esc(labelOf(c, ctx))).addTo(layer);
  }
  layer.addTo(m.leaflet);
}

export async function run(box, ctx) {
  const out = box.querySelector("#holds-out"), btn = box.querySelector("[data-holds]");
  const live = () => ctx.isCurrent();
  ctx.people = new Map(ctx.db.graph.nodes.Utility.map((u) => [u.pwsid, u.population ?? 0]));
  workers.forEach((w) => w.terminate());
  workers = [];
  const total = Object.values(ctx.db.graph.rels).reduce((n, rs) => n + rs.length, 0);
  const list = listFor(ctx);
  btn.disabled = true;
  out.hidden = false;
  out.innerHTML = `<p id="holds-line" aria-live="polite">Building a copy of the store for this</p>`;
  const line = () => out.querySelector("#holds-line");
  let held = null;
  const t0 = performance.now();
  // One worker counts and answers presses; once the count is in, a second one runs the extras on a whole store.
  const spawn = (first) => {
    const w = new Worker(new URL("./holds-worker.js", import.meta.url), { type: "module" });
    workers.push(w);
    w.onerror = (e) => { if (live()) line().textContent = `Could not run: ${e.message || "holds-worker.js did not load"}`; btn.disabled = false; };
    w.onmessage = ({ data: m }) => (!live() ? w.terminate() : m.ready ? w.postMessage(first) : on(m));
    w.postMessage({ open: { wasm: ctx.db.wasmModule, graph: ctx.db.graph, queries: ctx.db.queries } });
    return w;
  };
  const on = (m) => {
    if (m.error) { line().textContent = `Could not run: ${m.error}`; btn.disabled = false; return; }
    if (m.progress) {
      const at = `${PHASE[m.progress]}: ${int(m.i + 1)} of ${int(m.n)}${m.runs ? `, ${plural(m.runs, "list run", "list runs")}` : ""}`;
      if (!held) line().textContent = at;
      else out.querySelector(m.progress === "reverse" ? "#holds-order" : "#holds-whole").textContent = `${at}…`;
      return;
    }
    if (m.held) {
      held = m.held;
      window.__firstCall.holds = { start: ctx.start, total, candidates: m.held.candidates, held: held.kept.length, systems: held.base.length,
        by: Object.fromEntries(GROUPS.map(([t]) => [t, held.kept.filter((c) => c.type === t).length])), changed: held.each.filter((e) => e.changed).length, runs: held.runs, ms: m.held.ms };
      render(out, ctx, held, total, (performance.now() - t0) / 1000, list.name);
      drawMap(ctx, held);
      btn.disabled = false;
      spawn({ extra: { list, kept: held.kept.map((c) => c.key) } });
      return;
    }
    if (m.whole) {
      const n = held.kept.length, by = GROUPS.map(([t, , one, many]) => plural(m.whole.by[t], one, many)).join(", ");
      window.__firstCall.holds.whole = m.whole.n;
      out.querySelector("#holds-whole").textContent = `From the whole store, ${int(m.whole.n)} of the ${int(n)} change the list on their own (${by}); `
        + (n - m.whole.n ? `the other ${int(n - m.whole.n)} have a second route.` : "none has a second route.");
      return;
    }
    if (m.reverse) {
      window.__firstCall.holds.reverse = m.reverse.n;
      out.querySelector("#holds-order").textContent = `One minimal set: taken away in the store's own order; ${m.reverse.same ? "reverse order gives the same set here."
        : `another order can give a different set (${int(m.reverse.n)} in reverse).`}`;
      window.__firstCall.holds.done = true;
      return;
    }
    if (m.taken) {
      const c = held.kept.find((x) => x.key === m.taken.key);
      out.querySelector("#holds-taken").innerHTML = `Taken away, live in this tab: ${esc(labelOf(c, ctx))}. ${changeText(m.taken, ctx)}.`;
      window.__firstCall.holds.taken = { key: c.key, gone: m.taken.gone.length, moved: m.taken.moved.length };
      drawMap(ctx, held, c.key);
    }
  };
  const counter = spawn({ start: list });

  out.onclick = (e) => {
    const t = e.target.closest("[data-hold]");
    if (!t || !held) return;
    out.querySelector("#holds-taken").textContent = "Taking it away…";
    counter.postMessage({ take: t.dataset.hold });
  };
}

function render(out, ctx, held, total, secs, statement) {
  const n = held.kept.length, changed = held.each.filter((e) => e.changed).length;
  const effect = new Map(held.each.map((e) => [e.key, e]));
  // Ticks read in call-list order, as the list does: first use on a row's path, top row first. Never by effect.
  const order = [...pathKeys(held.base)];
  const pos = (k) => { const i = order.indexOf(k); return i < 0 ? Infinity : i; };
  const groups = GROUPS.map(([type, title]) => {
    const cs = held.kept.filter((c) => c.type === type).sort((a, b) => pos(a.key) - pos(b.key));
    return `<p class="small"><b>${title}: ${int(cs.length)}</b></p><div class="ticks" role="group" aria-label="${title} that hold up the list; height is systems that leave">${cs.map((c) => {
      const e = effect.get(c.key), lab = `${labelOf(c, ctx)}. Without it: ${changeText(e, ctx)}`;
      return `<button type="button" class="tick${e.gone.length ? "" : " none"}" data-hold="${esc(c.key)}" style="height: ${3 + 2.5 * Math.min(e.gone.length, 30)}px" title="${esc(lab)}" aria-label="${esc(lab)}"></button>`;
    }).join("")}</div>`;
  }).join("");
  out.innerHTML = `<p id="holds-line" class="holds-head">${int(total)} relationships in the store. ${int(n)} of them are enough to give the same ${plural(held.base.length, "system", "systems")}`
    + `${ctx.cut ? `, the list without the sale record ${esc(labelOf({ type: "BUYS_FROM", key: ctx.cut }, ctx))}` : ""}. `
    + (changed === n ? `With only those ${int(n)} left, take any one away and the list changes.` : `With only those ${int(n)} left, ${int(changed)} of them change the list when taken away.`) + `</p>
    <p class="small" id="holds-whole">From the whole store: counting…</p>
    <p class="small">On the map in white: the ${plural(held.kept.filter((c) => c.type === "FLOWS_TO").length, "river reach", "river reaches")} and ${plural(held.kept.filter((c) => c.type === "DRAWS_FROM").length, "intake", "intakes")}. Sale records have no place on a map.</p>
    ${groups}
    <p class="small" id="holds-taken" aria-live="polite">Press any one to take it away and see the list change.</p>
    <p class="small" id="holds-order">One minimal set: taken away in the store's own order; counting the reverse order…</p>
    <p class="small">Tried: every link between river reaches, every intake and every sale record (${int(held.candidates ?? 0)} of the ${int(total)}), with ${statement} rerun ${plural(held.runs, "time", "times")} in ${secs.toFixed(1)} s on a copy of the store in this tab. Each start's own reach and which system runs each intake come with the rows and are not counted.</p>`;
}
