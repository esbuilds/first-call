// The Edit view's own engine (wave 6 A). The page builds it when the Edit view first opens, from its own
// compiled relate-wasm module and parsed graph.json, so it makes no new request for either, and sends each
// Run or Plan here. The page ends this worker at 5 s, on Stop, or when the engine traps, and builds a fresh
// one on the next run; the page's engine never runs Edit text, so the call list, Rerun and the map keep answering.
import { openDb } from "./db.js";

let db;
self.onmessage = async ({ data: m }) => {
  if (m.open) {
    try {
      db = await openDb({ wasm: m.open.wasm, graph: m.open.graph, queries: {} });
      self.postMessage({ ready: true });
    } catch (err) {
      self.postMessage({ ready: false, error: err.message });
    }
    return;
  }
  self.postMessage(await db.editRun(m.cypher, m.params, { profile: m.profile, recorded: m.recorded }));
};
