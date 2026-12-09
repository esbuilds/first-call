// Pull the plug (wave 4 O): this worker keeps the page, the graph and relate-wasm in the browser's cache, so a
// reload with the network off still opens the store and reruns the call list in the tab. Paths are relative to
// this file, so it works at / and under /first-call/ on Pages. tools/check_offline.py checks that one load's
// requests are all in FILES, and that an offline reload answers.
// ponytail: network-first for every file, the cache only when the network fails. A redeploy can never be
// served stale and the cache needs no version name; cache-first would need a build step to stamp the commit here.
const CACHE = "first-call";
const FILES = [
  "favicon.svg", "favicon-32.png", "apple-touch-icon.png", // the mark (tools/logo.py)
  "./", "app.js", "calllist.js", "claims.js", "db.js", "drill.js", "drill-play.js", "edit-worker.js", "edit-store.js", "esc.js", "map.js", "nwps.js", "plan-fields.js", "remedy.js", "snap.js",
  "find.js", "data/towns.json", // Find by town name (wave 13): loaded on the Find box's first focus
  "receipts.js", "data/receipts.json", "sinceseal.js", // W7: a sale in the utility's own words (first open row), Since the seal
  "contacts.js", // your numbers (wave 13, J7 step 8): imported on a press of its controls
  "judges.html", // the judges page (wave 5 D), a page of its own
  "watch.html", "watch.js", "data/reports.json", // the overflow watch (wave 5 D), a page of its own
  "eval.html", "eval.js", "data/eval.json", "data/eval-open.json", "data/hops.json", "data/aliases.json", "data/reruns.json", // the eval board (wave 4 V, open-weights wave 5 W, Hop Decay wave 7 D), a page of its own
  "holds.js", "holds-worker.js", // what holds up the list (wave 7 B): loaded on press, its own engine in a worker
  "second.js", "data/second-opinion.json", // Second Opinion (wave 7 A): loaded on press, recorded responses for offline
  "lab.js", "data/lab-record.json", // Lab record (wave 10 B): loaded on the tab's first open
  "agent/panel.js", "agent/replay.js", "agent/tools.js",
  "tree.js", // who tells whom (wave 7 E), imported on the first open of #tree
  "time.js", "time-worker.js", "data/snapshots.json", // as EPA's records stood (wave 7 C), loaded on its press
  "data/claims.json", "data/divide.json", "data/first-rows.json", "data/graph.json", "data/intakes.geojson", "data/nc.geojson", "data/prompt.md", "data/queries.json",
  "data/rivers.geojson", "data/runs/index.json", "data/sweep.json", "data/utilities.json", "data/zones.json",
  "vendor/fonts/archivo-latin-wdth-wght.woff2", "vendor/fonts/jetbrains-mono-latin-wght.woff2",
  "vendor/leaflet/leaflet.css", "vendor/leaflet/leaflet.js",
  "vendor/relate-wasm/package.json", "vendor/relate-wasm/relate.js", "vendor/relate-wasm/relate_bg.wasm",
  "vendor/relate-wasm/snippets/relate-wasm-790feba5c64d2149/js/opfs.js",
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
