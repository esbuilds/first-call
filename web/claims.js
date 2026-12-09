// Check every number (wave 5 N): rerun the README's headline numbers in this tab, each against the value
// tools/claims.py read from the store when the page was built (data/claims.json). Every line says what it ran,
// "matches" or "differs", and its ms. The last check is a plain breadth-first walk of graph.json with no Relate:
// the referee for sweep_all. Loaded on the first press of the panel's button, never on a cold load; sw.js keeps it.
// tests/web/claims.test.mjs runs the same list in Node against relate-wasm.

import { esc } from "./esc.js";

const int = (n) => n.toLocaleString("en-US");
const counts = (rows) => [rows.length, rows.reduce((s, r) => s + (r.people ?? 0), 0)];

// Each claim: key into claims.json's expect, say(expected, ids) the claim in words, ran(ids, got) what the tab ran,
// run(ctx, ids) the value to compare with expected. cli: not run in the tab.
export const CLAIMS = [
  {
    key: "call_list",
    say: ([n, p]) => `${n} systems, ${int(p)} people on Asheboro's call list`,
    ran: (ids) => `call_list_one from outfall ${ids.asheboro}, permanent sales up to 3 deep`,
    run: async (c, ids) => counts(await c.one(ids)),
  },
  {
    key: "river_only",
    say: (n) => `${n} systems from the river alone (River only)`,
    ran: () => "call_list_one with max_sales 0",
    run: async (c, ids) => (await c.one(ids, { max_sales: 0 })).length,
  },
  {
    key: "named",
    say: (set) => (set ? `The river-only ${set.length} are the ${set.length} systems NC DEQ's July 22 notice named` : "The river-only set and the notice's named set differ"),
    ran: () => "call_list_one with max_sales 0, and (:Notice)-[:NAMED]->(:Utility)",
    run: async (c, ids) => {
      const river = (await c.one(ids, { max_sales: 0 })).map((r) => r.pwsid).sort();
      const named = (await c.db.query("MATCH (:Notice {id: $id})-[:NAMED]->(u:Utility) RETURN u.pwsid AS pwsid", { id: ids.notice })).rows.map((r) => r.pwsid).sort();
      return river.join() === named.join() ? river : null;
    },
  },
  {
    key: "emergency",
    say: (n) => `${n} systems with emergency connections followed too`,
    ran: () => "call_list_one with include_emergency true",
    run: async (c, ids) => (await c.one(ids, { include_emergency: true })).length,
  },
  {
    key: "strike",
    say: ([n, p]) => `${n} systems, ${int(p)} people without Johnston Co-West's sale record from Harnett Regional (Johnston Co-West also holds its own Neuse River intake and buys from Raleigh)`,
    ran: (ids) => `call_list_cut, cut ${ids.strike}`,
    run: async (c, ids) => counts((await c.db.query(c.db.queries.call_list_cut, { start_id: ids.asheboro, include_emergency: false, max_sales: 3, cut: [ids.strike] })).rows),
  },
  {
    key: "oak_island",
    // The page's own wording for upstream_of (app.js): "permitted outfalls upstream", nothing more.
    say: ([n, major], ids) => `${n} permitted outfalls upstream of Oak Island (${ids.oak_island}), ${major} of them major`,
    ran: (ids) => `upstream_count for ${ids.oak_island}`,
    run: async (c, ids) => {
      const [r] = (await c.db.query(c.db.queries.upstream_count, { pwsid: ids.oak_island, include_emergency: false })).rows;
      return [r.outfalls, r.major];
    },
  },
  {
    key: "raleigh",
    say: (n) => (n === 0 ? "No path from Asheboro's outfall to Raleigh" : `${n} paths from Asheboro's outfall to Raleigh`),
    ran: (ids, got) => `reach_check_row for ${ids.raleigh}: ${got} ${got === 1 ? "row" : "rows"} returned`,
    run: async (c, ids) => (await c.db.query(c.db.queries.reach_check_row, { start_id: ids.asheboro, pwsid: ids.raleigh, include_emergency: false, max_sales: 3 })).rows.length,
  },
  {
    key: "sanford_jul10",
    say: (h) => `Sanford's intake ${h} h downstream at the flows USGS recorded from July 10, 2026`,
    ran: (ids) => `clock_at from ${ids.asheboro}, date ${ids.date}`,
    run: async (c, ids) => {
      const r = (await c.db.query(c.db.queries.clock_at, { start_id: ids.asheboro, date: ids.date })).rows.find((x) => x.pwsid === ids.sanford);
      return Math.round(r.hours_at * 10) / 10;
    },
  },
  {
    key: "sweep",
    say: (n) => `sweep_all equals the saved sweep.json on all ${int(n)} swept outfalls`,
    ran: () => "sweep_all, every outfall compared with data/sweep.json",
    run: async (c) => {
      c.sweepRows = (await c.db.query(c.db.queries.sweep_all)).rows;
      const got = new Map(c.sweepRows.map((r) => [r.id, r]));
      const saved = new Set(c.sweep.outfalls.map((o) => o.id));
      if (c.sweepRows.some((r) => !saved.has(r.id))) return "rows not in sweep.json";
      const zero = { river: 0, river_people: 0, buyers: 0, buyer_people: 0 };
      return c.sweep.outfalls.filter((o) => ["river", "river_people", "buyers", "buyer_people"].every((k) => (got.get(o.id) ?? zero)[k] === o[k])).length;
    },
  },
  {
    key: "referee",
    say: (n) => `A plain JavaScript walk of graph.json, with no Relate, agrees with sweep_all on all ${int(n)}`,
    ran: () => "a breadth-first walk in web/claims.js: river 200 hops, then permanent sales 3 deep",
    run: async (c) => referee(c.graph, c.sweepRows ?? (await c.db.query(c.db.queries.sweep_all)).rows),
  },
  {
    key: "listed_numbers",
    say: (n) => `${n} listed numbers reach Asheboro's whole call list (By number)`,
    ran: () => "listed_numbers over the pwsids call_list_one returns from Asheboro",
    run: async (c, ids) => (await c.db.query(c.db.queries.listed_numbers, { pwsids: (await c.one(ids)).map((r) => r.pwsid) })).rows.length,
  },
  {
    key: "zones",
    cli: true,
    say: (n) => `${n} call zones: call_zones takes about 5 s in a tab, so it runs in the relate CLI instead`,
    ran: () => "not run here",
  },
];

/**
 * The referee: walk graph.json without Relate and count the swept outfalls (not stormwater, placed on a reach)
 * whose river and buyer counts and people equal sweep_all's row. Follows FLOWS_TO up to 200 hops to the intakes'
 * reaches, then permanent BUYS_FROM up to 3 deep through active systems, as call_list_one does.
 */
export function referee(graph, sweepRows) {
  const N = graph.nodes, R = graph.rels, push = (m, k, v) => (m.get(k) ?? m.set(k, []).get(k)).push(v);
  const flows = new Map(), segUtils = new Map(), buyersOf = new Map();
  for (const e of R.FLOWS_TO) push(flows, e.a, e.b);
  const intakeSeg = new Map(R.DRAWS_FROM.map((e) => [e.a, e.b]));
  for (const e of R.OPERATES) if (intakeSeg.has(e.b)) push(segUtils, intakeSeg.get(e.b), e.a);
  for (const e of R.BUYS_FROM) if (e.p.availability === "P") push(buyersOf, e.b, e.a);
  const util = new Map(N.Utility.map((u) => [u.pwsid, u]));
  const permitOf = new Map(R.HAS_OUTFALL.map((e) => [e.b, e.a]));
  const permit = new Map(N.Permit.map((p) => [p.npdes_id, p]));
  const startSeg = new Map(R.DISCHARGES_TO.map((e) => [e.a, e.b]));
  const cy = new Map(sweepRows.map((r) => [r.id, r]));
  let agree = 0;
  for (const o of N.Outfall) {
    if ((o.stormwater ?? permit.get(permitOf.get(o.id))?.stormwater) || !startSeg.has(o.id)) continue;
    const seen = new Set([startSeg.get(o.id)]);
    let frontier = [...seen];
    for (let hop = 0; hop < 200 && frontier.length; hop++) {
      const next = [];
      for (const s of frontier) for (const b of flows.get(s) ?? []) if (!seen.has(b)) { seen.add(b); next.push(b); }
      frontier = next;
    }
    const depth = new Map();
    for (const s of seen) for (const u of segUtils.get(s) ?? []) depth.set(u, 0);
    frontier = [...depth.keys()];
    for (let d = 1; d <= 3; d++) {
      const next = [];
      for (const s of frontier) {
        if (depth.get(s) > 0 && !util.get(s)?.active) continue;
        for (const b of buyersOf.get(s) ?? []) if (util.get(b)?.active && !depth.has(b)) { depth.set(b, d); next.push(b); }
      }
      frontier = next;
    }
    const t = { river: 0, river_people: 0, buyers: 0, buyer_people: 0 };
    for (const [u, d] of depth) {
      const pop = util.get(u)?.population ?? 0;
      if (d === 0) { t.river++; t.river_people += pop; } else { t.buyers++; t.buyer_people += pop; }
    }
    const c = cy.get(o.id) ?? { river: 0, river_people: 0, buyers: 0, buyer_people: 0 };
    if (Object.keys(t).every((k) => t[k] === c[k])) agree++;
  }
  return agree;
}

/** Run every claim in order; onLine gets {key, text, ran, ok, ms, got, cli} as each one finishes. */
export async function runClaims({ db, graph, sweep }, file, onLine) {
  const c = {
    db, graph, sweep,
    one: async (ids, p = {}) => (await db.query(db.queries.call_list_one, { start_id: ids.asheboro, include_emergency: false, max_sales: 3, ...p })).rows,
  };
  const lines = [];
  for (const claim of CLAIMS) {
    const want = file.expect[claim.key], line = { key: claim.key, text: claim.say(want, file.ids) };
    if (claim.cli) {
      line.cli = true;
    } else {
      const t = performance.now();
      try {
        line.got = await claim.run(c, file.ids);
      } catch (err) {
        line.got = `error: ${err.message}`;
      }
      line.ms = performance.now() - t;
      line.ok = JSON.stringify(line.got) === JSON.stringify(want);
    }
    line.ran = claim.ran(file.ids, line.got);
    lines.push(line);
    onLine?.(line);
    await new Promise((r) => setTimeout(r)); // let the line paint before the next statement holds the thread
  }
  return lines;
}

const data = (path) => fetch(new URL(path, import.meta.url)).then((r) => {
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
});

/** The panel's button: fetch the expected values (and graph and sweep for the last two checks), then run. */
export async function runPanel(db, list, button, summary) {
  button.disabled = true;
  list.innerHTML = "";
  summary.textContent = "Running in this tab";
  try {
    const [file, graph, sweep] = await Promise.all([data("./data/claims.json"), data("./data/graph.json"), data("./data/sweep.json")]);
    const t = performance.now();
    const lines = await runClaims({ db, graph, sweep }, file, (l) => {
      const li = document.createElement("li");
      li.className = l.cli ? "cli" : l.ok ? "ok" : "bad";
      li.innerHTML = l.cli
        ? `<b>CLI</b> ${esc(l.text)}`
        : `<b>${l.ok ? "matches" : "differs"}</b> <span class="ms">${Math.round(l.ms)} ms</span> ${esc(l.text)}${l.ok ? "" : `: this tab got ${esc(JSON.stringify(l.got))}`}<span class="ran">Ran ${esc(l.ran)}</span>`;
      list.append(li);
    });
    const run = lines.filter((l) => !l.cli), bad = run.filter((l) => !l.ok).length;
    summary.textContent = `${run.length - bad} of ${run.length} match${bad ? `, ${bad} ${bad === 1 ? "differs" : "differ"}` : ""}, ${int(Math.round(performance.now() - t))} ms in all.`;
  } catch (err) {
    summary.textContent = `Could not run the checks: ${err.message}`;
  }
  button.disabled = false;
}
