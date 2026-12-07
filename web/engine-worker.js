// Supporting records off the main thread (a module Worker), on its own engine built the way web/holds-worker.js
// builds one: from the page's compiled relate-wasm module and parsed graph.json, so no second request. The engine
// only reads (the without-set), but a walk per candidate would still hold up the page for seconds.
//
// {open: {wasm, graph, profile}} -> {ready: true}       wasm: the page's db.wasmModule (or bytes); profile: its JSON
// {records: {start}} -> {progress: {phase, done, total}}..., {records: supportingRecords' result}
// Any failure -> {error: message}.
// A remote db (web/remote.js) cannot cross into a worker: call supportingRecords from engine.js on it directly.
import { openDb } from "./db.js";
import { loadProfile } from "./profile.js";
import { supportingRecords } from "./engine.js";

let db, profile;
const post = (m) => self.postMessage(m);

self.onmessage = async ({ data: m }) => {
  try {
    if (m.open) {
      profile = loadProfile(m.open.profile);
      db = await openDb({ wasm: m.open.wasm, graph: m.open.graph, queries: {} });
      return post({ ready: true });
    }
    if (m.records) {
      const r = await supportingRecords(db, profile, m.records.start, { onProgress: (progress) => post({ progress }) });
      return post({ records: r });
    }
  } catch (err) {
    post({ error: err.message });
  }
};
