// Pull the plug (wave 4 O): this worker keeps the page, the graph and relate-wasm in the browser's cache, so a
// reload with the network off still opens the store and reruns the call list in the tab. Paths are relative to
// this file, so it works at / and under /first-call/ on Pages. tools/check_offline.py checks that one load's
// requests are all in FILES, and that an offline reload answers.
// ponytail: network-first for every file, the cache only when the network fails. A redeploy can never be
// served stale and the cache needs no version name; cache-first would need a build step to stamp the commit here.
const CACHE = "first-call";
const FILES = [
  "./", "app.js", "calllist.js", "claims.js", "db.js", "drill.js", "esc.js", "map.js", "nwps.js", "snap.js",
  "judges.html", // the judges page (wave 5 D), a page of its own
  "watch.html", "watch.js", "data/reports.json", // the overflow watch (wave 5 D), a page of its own
  "eval.html", "eval.js", "data/eval.json", "data/eval-open.json", // the eval board (wave 4 V, its open-weights section in wave 5 W), a page of its own
  "agent/panel.js", "agent/replay.js", "agent/tools.js",
  "data/claims.json", "data/divide.json", "data/graph.json", "data/intakes.geojson", "data/nc.geojson", "data/prompt.md", "data/queries.json",
  "data/rivers.geojson", "data/runs/index.json", "data/sweep.json", "data/utilities.json", "data/zones.json",
  "vendor/fonts/archivo-latin-wdth-wght.woff2", "vendor/fonts/jetbrains-mono-latin-wght.woff2",
  "vendor/leaflet/leaflet.css", "vendor/leaflet/leaflet.js",
  "vendor/relate-wasm/package.json", "vendor/relate-wasm/relate.js", "vendor/relate-wasm/relate_bg.wasm",
  "vendor/relate-wasm/snippets/relate-wasm-b80f57cef2af568f/js/opfs.js",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return; // NWS and USGS go straight out
  e.respondWith(fetch(req).then((r) => {
    if (r.ok) {
      const copy = r.clone();
      e.waitUntil(caches.open(CACHE).then((c) => c.put(req, copy)));
    }
    return r;
  }).catch(() => caches.match(req, { ignoreSearch: req.mode === "navigate" }).then((r) => r || Response.error())));
});
