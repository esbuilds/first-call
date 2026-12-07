// As EPA's records stood (wave 7 C): its own engine, because loading the archived files writes to the store.
// Built from the page's compiled relate-wasm module and parsed graph.json, so it makes no second request for
// either. One message per start (an outfall, a pin or a storm box): the list as each file had it.
import { openDb } from "./db.js";
import { prepTimeStore } from "./time.js";

let db, stmts, tags;
self.onmessage = async ({ data: m }) => {
  try {
    if (m.open) {
      db = await openDb({ wasm: m.open.wasm, graph: m.open.graph, queries: {} });
      await prepTimeStore(db, m.open.snaps);
      ({ stmts, tags } = { stmts: m.open.stmts, tags: m.open.snaps.tags });
      self.postMessage({ ready: true });
      return;
    }
    const lists = {};
    let ms = 0;
    for (const t of tags) {
      const r = await db.query(stmts[m.kind], { ...m.params, t });
      lists[t] = r.rows;
      ms += r.ms;
    }
    self.postMessage({ id: m.id, lists, ms });
  } catch (err) {
    self.postMessage({ id: m.id, ready: false, error: err.message });
  }
};
