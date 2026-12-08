// One lane, one case: load an engine and the river, warm it, then on {run} answer the case twice and time the second.
// Posts {ready}, then {first} when the first run answers (the page's 5 s stop is cleared then), then {done}.
import { CASES, river } from "./upstream-cases.js";

let d, c;
self.onmessage = async ({ data: m }) => {
  if (m.engine) {
    try {
      const t0 = performance.now();
      const mod = await import(new URL("relate.js", m.engine).href);
      await mod.default({ module_or_path: new URL("relate_bg.wasm", m.engine) });
      const [graph, queries] = await Promise.all(["graph", "queries"].map((f) => fetch(new URL(`${f}.json`, m.data)).then((r) => r.json())));
      c = CASES.find((x) => x.id === m.id);
      d = river(mod.RelateDb, graph, queries);
      if (c.prep) d.chain = c.prep(mod.RelateDb);
      self.postMessage({ ready: true, loadMs: Math.round(performance.now() - t0) });
    } catch (err) {
      self.postMessage({ failed: String(err.message ?? err) });
    }
    return;
  }
  const once = () => {
    const t = performance.now();
    try { return { ...c.run(d), ms: performance.now() - t }; } catch (err) { return { no: String(err.message ?? err), ms: performance.now() - t }; }
  };
  const a = once();
  self.postMessage({ first: true });
  if (a.no) { self.postMessage({ done: true, no: a.no }); return; }
  const b = once();
  self.postMessage({ done: true, ...b, firstMs: a.ms, same: b.text === a.text });
};
