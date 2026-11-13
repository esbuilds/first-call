// Spike: does relate-wasm run in a real browser, how fast, and can it open .rl bytes?
// Usage: spike-wasm.html?depth=300   (one depth per page load; a wasm trap kills the instance)
import init, { RelateDb } from "../web/vendor/relate-wasm/relate.js";

const depth = Number(new URLSearchParams(location.search).get("depth") || 300);
// hops: quantifier bound (default: depth). With hops < depth the query anchors at node hops+1 and traverses hops edges.
const hopsParam = new URLSearchParams(location.search).get("hops");
const hops = hopsParam ? Number(hopsParam) : depth;
const endId = hops < depth ? hops + 1 : depth;
const out = { depth, hops, userAgent: navigator.userAgent };

async function main() {
  let t = performance.now();
  await init();
  out.loadInitMs = performance.now() - t;

  const db = new RelateDb();
  t = performance.now();
  db.execute("UNWIND range(1, $n) AS i CREATE (:Seg {id: i})", JSON.stringify({ n: depth }));
  db.execute("MATCH (a:Seg), (b:Seg) WHERE b.id = a.id + 1 CREATE (a)-[:FLOWS_TO]->(b)", null);
  out.buildMs = performance.now() - t;

  t = performance.now();
  const q = `MATCH p = (:Seg {id: 1}) ((a:Seg)-[:FLOWS_TO]->(b:Seg)){1,${hops}} (:Seg {id: ${endId}}) RETURN length(p) AS n`;
  const r = JSON.parse(db.execute(q, null));
  out.queryMs = performance.now() - t;
  out.queryError = r.error;
  out.pathLength = r.rows && r.rows[0] ? Number(r.rows[0].n) : null;
  out.expectedPathLength = endId - 1;
}

async function openBytes() {
  // RelateDb has no fromBytes/import. The only persistent open is opfs://name in a dedicated worker,
  // whose store is a catalog file plus slot-NN files. Try the .rl bytes as each.
  return new Promise((resolve) => {
    const w = new Worker("./spike-open-worker.js", { type: "module" });
    w.onmessage = (e) => { w.terminate(); resolve(e.data); };
    w.onerror = (e) => { w.terminate(); resolve({ workerError: String(e.message || e) }); };
  });
}

try {
  await main();
  if (new URLSearchParams(location.search).get("open") === "1") out.openBytes = await openBytes();
} catch (e) {
  out.exception = String(e && e.stack ? e.stack : e);
}
document.getElementById("results").textContent = JSON.stringify(out, null, 2);
document.body.dataset.done = "1";
console.log("SPIKE_RESULT " + JSON.stringify(out));
