// The Edit view's own engine (wave 6 A). The page builds it when the Edit view first opens, from its own
// compiled relate-wasm module and parsed graph.json, so it makes no new request for either, and sends each
// Run or Plan here. The page ends this worker at 5 s, on Stop, or when the engine traps, and builds a fresh
// one on the next run; the page's engine never runs Edit text, so the call list, Rerun and the map keep answering.
// Wave 12 D2: it first tries the store saved in this browser, opened read-only by the engine (edit-store.js). Right after a
// Stop it waits for the ended worker's lock to free and reopens that store (wave 13). On any failure it builds today's
// in-memory copy. It reports which.
import { openDb } from "./db.js";
import { openSaved, whyNot } from "./edit-store.js";

let db;
self.onmessage = async ({ data: m }) => {
  if (m.open) {
    // open.saved: the Edit tab asks for the saved store (eval.html's Rerun all doesn't). open.why: it asks for memory, and why.
    // open.waitLock: ms to keep retrying while the store is locked, because the worker a Stop ended still holds it (wave 13).
    let store = { kind: "memory", why: m.open.why ?? null };
    let saved = null;
    if (m.open.saved && !m.open.why) {
      const t0 = performance.now(), until = t0 + (m.open.waitLock ?? 0);
      for (;;) {
        try {
          saved = await openSaved(m.open.wasm, m.open.graph);
          store = { kind: "saved", how: saved.how, ms: saved.ms, waited: Math.round(performance.now() - t0 - saved.ms) };
        } catch (err) {
          const locked = /locked/.test(err.message);
          if (locked && performance.now() < until) {
            await new Promise((r) => setTimeout(r, 100));
            continue;
          }
          store = { kind: "memory", why: locked && m.open.waitLock ? "the saved store was still closing after the last stop" : whyNot(err) };
        }
        break;
      }
    }
    try {
      db = await openDb({ wasm: m.open.wasm, graph: m.open.graph, queries: {}, ...(saved && { raw: saved.raw, readOnly: true }) });
      self.postMessage({ ready: true, store });
    } catch (err) {
      self.postMessage({ ready: false, error: err.message });
    }
    return;
  }
  self.postMessage(await db.editRun(m.cypher, m.params, { profile: m.profile, recorded: m.recorded }));
};
