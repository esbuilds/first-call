// What holds up the list (wave 7 B): its own engine, built from the page's compiled relate-wasm module and
// parsed graph.json (no new request for either). It takes relationships away for real, so it never shares the
// page's engine. The page builds two per start: one counts and answers presses, the other runs the slow extras,
// so a press never waits on them (a storm box's extras take minutes).
//
// {open: {wasm, graph, queries}} -> {ready}
// {start: list} -> {progress}..., {held}: the minimal set in the store's own order and, with only it left, the
//   list without each one. The store is left holding only the set, so presses ask of it.
// {take: key} -> {taken}: the list with that one taken away, then put back.
// {extra: {list, kept}} -> {progress}..., {whole}, {progress}..., {reverse}, on a whole store: how many of the set
//   change the list alone, and the set in reverse order.
import { openDb } from "./db.js";
import { candidates, holdsUp, eachTaken, take, putBack, listRows, answerOf } from "./holds.js";

let db, cands, start, held;
const post = (m) => self.postMessage(m);
const diff = (base, rows) => {
  const now = new Map(rows.map((r) => [r.pwsid, r.kind]));
  return { gone: base.filter((r) => !now.has(r.pwsid)).map((r) => r.pwsid),
    moved: base.filter((r) => r.kind === "intake" && now.get(r.pwsid) === "buyer").map((r) => r.pwsid) };
};

self.onmessage = async ({ data: m }) => {
  try {
    if (m.open) {
      db = await openDb({ wasm: m.open.wasm, graph: m.open.graph, queries: m.open.queries });
      cands = candidates(db.graph);
      return post({ ready: true });
    }
    if (m.start) {
      start = m.start;
      const t0 = Date.now();
      const r = await holdsUp(db, start, cands, { onEach: (i, n, runs) => post({ progress: "count", i, n, runs }) });
      const base = r.base;
      const each = await eachTaken(db, start, r.kept, { onEach: (i, n) => post({ progress: "check", i, n }) });
      held = { base, want: answerOf(base), kept: r.kept.map(({ type, key }) => ({ type, key })), runs: r.runs + each.length,
        each: each.map(({ c, rows }) => ({ key: c.key, changed: answerOf(rows) !== answerOf(base), ...diff(base, rows) })) };
      return post({ held: { ...held, candidates: cands.length, ms: Date.now() - t0 } });
    }
    if (m.extra) {
      const keys = new Set(m.extra.kept), kept = cands.filter((c) => keys.has(c.key));
      const want = answerOf(await listRows(db, m.extra.list));
      let whole = 0;
      const wholeBy = { FLOWS_TO: 0, DRAWS_FROM: 0, BUYS_FROM: 0 };
      for (const [i, c] of kept.entries()) {
        await take(db, [c]);
        if (answerOf(await listRows(db, m.extra.list)) !== want) { whole++; wholeBy[c.type]++; }
        await putBack(db, [c]);
        post({ progress: "whole", i, n: kept.length });
      }
      post({ whole: { n: whole, by: wholeBy } });
      const rev = await holdsUp(db, m.extra.list, [...cands].reverse(), { onEach: (i, n) => post({ progress: "reverse", i, n }) });
      const same = rev.kept.length === keys.size && rev.kept.every((c) => keys.has(c.key));
      return post({ reverse: { n: rev.kept.length, same } });
    }
    if (m.take) {
      const c = cands.find((x) => x.key === m.take);
      await take(db, [c]);
      const rows = await listRows(db, start);
      await putBack(db, [c]);
      return post({ taken: { key: c.key, changed: answerOf(rows) !== held.want, ...diff(held.base, rows) } });
    }
  } catch (err) {
    post({ error: err.message });
  }
};
