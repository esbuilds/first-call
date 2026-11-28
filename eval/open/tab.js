// The open-weights eval's page: the page's own Relate tools in this tab, and (live runs only) a
// WebLLM model on WebGPU. tools/record_open.py serves web/ at /, this folder at /open/ and the
// WebLLM bundle at /webllm/, and drives window.api from Playwright. A dry run never imports WebLLM.
import { openDb } from "../db.js";
import { TOOLS, runTool } from "../agent/tools.js";

let engine = null;
let db = null;

const api = {
  ready: false,
  async gpu() {
    if (!navigator.gpu) return { gpu: false };
    const a = await navigator.gpu.requestAdapter();
    if (!a) return { gpu: true, adapter: false };
    const info = a.info ?? {};
    return { gpu: true, adapter: true, vendor: info.vendor, arch: info.architecture, f16: a.features.has("shader-f16") };
  },
  async openGraph() {
    const t0 = performance.now();
    db = await openDb();
    db.rivers = await (await fetch("../data/rivers.geojson")).json();
    return { ms: performance.now() - t0, tools: TOOLS };
  },
  async tool(name, args) {
    const t0 = performance.now();
    try {
      return { out: await runTool(db, name, args), ms: performance.now() - t0 };
    } catch (e) {
      return { error: String(e.message ?? e), ms: performance.now() - t0 };
    }
  },
  async loadModel(id, ctx) {
    const webllm = await import("/webllm/index.js");
    const t0 = performance.now();
    engine = await webllm.CreateMLCEngine(id, {}, { context_window_size: ctx });
    return { ms: performance.now() - t0 };
  },
  async cacheBytes() {
    // What WebLLM put in Cache Storage: weights, wasm library, config.
    let total = 0;
    const per = {};
    for (const name of await caches.keys()) {
      const c = await caches.open(name);
      for (const req of await c.keys()) {
        const n = (await (await c.match(req)).arrayBuffer()).byteLength;
        total += n;
        const m = req.url.match(/mlc-ai\/([^/]+)\//) ?? req.url.match(/\/([^/]+\.wasm)$/);
        per[m ? m[1] : name] = (per[m ? m[1] : name] ?? 0) + n;
      }
    }
    return { total, per };
  },
  async gen(messages, { max_tokens, schema, temperature, top_p, seed }) {
    const t0 = performance.now();
    let first = null, text = "", usage = null;
    const req = { messages, temperature, top_p, seed, max_tokens, stream: true, stream_options: { include_usage: true },
      extra_body: { enable_thinking: false }, response_format: { type: "json_object", schema: JSON.stringify(schema) } };
    try {
      for await (const chunk of await engine.chat.completions.create(req)) {
        const d = chunk.choices?.[0]?.delta?.content;
        if (d) { if (first === null) first = performance.now() - t0; text += d; }
        if (chunk.usage) usage = chunk.usage;
      }
    } catch (e) {
      return { error: String(e.message ?? e), text, ttft_ms: first, total_ms: performance.now() - t0 };
    }
    return { text, ttft_ms: first, total_ms: performance.now() - t0, usage };
  },
};
window.api = api;
api.ready = true;
