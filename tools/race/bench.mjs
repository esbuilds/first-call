// The race in Node: each case in its own worker thread, on any relate-wasm package folder, stopped at 5 s.
// usage: node tools/race/bench.mjs <engine dir> [<engine dir> ...]   (prints one JSON line per engine and case)
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { readFileSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import { CASES, STOP_MS, river } from "./cases.js";

const DATA = fileURLToPath(new URL("../../web/data/", import.meta.url));

// One case on one engine: resolves to {text, ms} or {no} or {stopped: true} (the worker ended at stopMs).
export function runCase(dir, id, stopMs = STOP_MS) {
  return new Promise((resolve) => {
    const w = new Worker(new URL(import.meta.url), { workerData: { dir, id } });
    let timer;
    w.on("message", (m) => {
      if (m.ready) { timer = setTimeout(() => { w.terminate(); resolve({ stopped: true }); }, stopMs); return; }
      if (m.first) { clearTimeout(timer); return; }
      w.terminate();
      resolve(m);
    });
    w.on("error", (e) => { clearTimeout(timer); resolve({ no: String(e.message) }); });
  });
}

if (!isMainThread) {
  const { dir, id } = workerData;
  const { initSync, RelateDb } = await import(pathToFileURL(`${dir}/relate.js`).href);
  initSync({ module: readFileSync(`${dir}/relate_bg.wasm`) });
  const json = (f) => JSON.parse(readFileSync(`${DATA}${f}.json`, "utf8"));
  const c = CASES.find((x) => x.id === id);
  const d = river(RelateDb, json("graph"), json("queries"));
  if (c.prep) d.chain = c.prep(RelateDb);
  parentPort.postMessage({ ready: true });
  const once = () => { const t = performance.now(); try { return { ...c.run(d), ms: performance.now() - t }; } catch (e) { return { no: String(e.message ?? e) }; } };
  const a = once();
  parentPort.postMessage({ first: true });
  const b = a.no ? null : once();
  parentPort.postMessage(a.no ? a : { ...b, firstMs: a.ms, same: b.text === a.text });
} else if (process.argv[1] === fileURLToPath(import.meta.url)) {
  for (const dir of process.argv.slice(2)) {
    const v = JSON.parse(readFileSync(`${dir}/package.json`, "utf8")).version;
    const out = await Promise.all(CASES.map((c) => runCase(dir, c.id)));
    CASES.forEach((c, i) => console.log(JSON.stringify({ engine: dir, version: v, case: c.id, ...out[i] })));
  }
}
