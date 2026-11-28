# Browser WASM decision

Date: 2026-11-12
Environment: Chrome 157.0.0.0 (headless, via Playwright), macOS 26.6.2, @relate/relate-wasm 1.0.1 (vendored in web/vendor/relate-wasm/).

DECISION: LOAD_JSON

Reason: the query passes the bar by a wide margin, but relate-wasm has no way to load `.rl` bytes. The page will rebuild an in-memory database from `web/data/graph.json` at load.

## Numbers (Chrome, 300-node chain)

- WASM fetch + init: 66 ms on the first load (cold), about 10 to 13 ms on later loads.
- Build 300 nodes and 299 FLOWS_TO edges with two statements: 114 ms.
- Quantified path query, depth 300: 8.7 ms (bar is under 1000 ms). Path length 299, as expected.
- Node 23 (the smoke test) gives the same path length; both anchored forms run in 10 to 40 ms.

Query form used (anchored at both ends):

    MATCH p = (:Seg {id: 1}) ((a:Seg)-[:FLOWS_TO]->(b:Seg)){1,300} (:Seg {id: 300}) RETURN length(p) AS n

Anchoring matters. The same quantified pattern with no anchor (`MATCH p = ((a:Seg)-[:FLOWS_TO]->(b:Seg)){1,300} RETURN length(p) ORDER BY ... LIMIT 1`) took about 68 seconds in Node, because it enumerates paths from every start node. Anchor the first node with an indexed or filtered property in every app query.

## Max chain depth

Two separate things were measured. First, the quantifier bound: `{1,500}` runs, `{1,501}` and higher fail at parse time with a safety-cap error (below). So the depth probes at 1000, 2000 and 5000 nodes that used `{1,depth}` only hit that cap and never traversed; they say nothing about stack depth. Second, traversal on long chains: `{1,500}` anchored at node 1 and node 501, on chains of 500, 2000 and 5000 nodes in fresh Chrome page loads, all returned path length 500 (499 for the 500-node chain) with no stack error, query 14 ms. Stack depth beyond 500 hops is untested because the engine will not accept a longer bound.

The default cap rejects a quantifier bound above 500 hops:

    syntax error: TraversalDepthExceeded: This query allows paths up to 501 hops. This is a safety limit protecting against excessive traversal (not a database limit); lower the path bound, or raise it with --max-traversal-depth (up to 2000).

The error names a CLI flag; I found no way to set it from relate-wasm. So the working limit in the browser is a bound of 500 hops. Building the graph itself scales roughly quadratically with my two-statement build (685 ms at 1000 nodes, 2.7 s at 2000, 16.8 s at 5000), which is a property of the cross-join build query, not of the database.

## Opening .rl bytes

The API (relate.d.ts) is: `new RelateDb(readOnly?)` for in-memory, `RelateDb.open("opfs://name", readOnly?)` for OPFS in a dedicated worker, `execute`, `executeScript`, `reset`. There is no from-bytes, import, or restore method.

What I tried, in a dedicated worker, with a 36,864 byte `.rl` file (tests/fixtures/small.rl, 3 nodes, 2 edges, made with the relate CLI 1.0.1):

1. Wrote the `.rl` bytes into OPFS `relate/<name>/catalog`, then `RelateDb.open("opfs://<name>")`. Result: rejected, `storage error: corrupt OPFS catalog`.
2. Wrote the bytes into `relate/<name>/slot-00` and opened. Result: opens without error but returns 0 nodes (count was 0, expected 3).
3. `RelateDb.open("http://localhost/small.rl")`. Result: `OPFS open requires an opfs://name URI; use new RelateDb() for :memory:`.
4. Control: a store created by relate-wasm itself in OPFS opens, persists, and reopens with its data (count 1). So OPFS works in this Chrome and the failures are about the file format.

Outcome: `.rl` bytes do not open in the browser. Hence LOAD_JSON.

## Notes for Tasks 6 and 7

- Init in the browser: `import init, { RelateDb } from "./vendor/relate-wasm/relate.js"; await init();` The default `init()` finds `relate_bg.wasm` next to `relate.js`. relate.js imports `./snippets/.../opfs.js`, so vendor that folder too (already done). In Node, use `initSync({ module: bytes })`.
- `db.execute(query, paramsJson)` is synchronous and returns a JSON string. Pass params as `JSON.stringify({ x: 5 })` and reference them as `$x`. Pass `null` for no params.
- The envelope parses to `{ columns, columnTypes, rows, error, elapsed_ms, stats, ... }`. Rows are objects keyed by column alias (`[{ "n": 299 }]`), not arrays. Query errors come back in `error` as a string, they do not throw. Check `error` on every call.
- Integers came back as plain JS numbers in every case I ran (no BigInt). I did not test values above 2^53.
- `UNWIND range(1, $n) AS i CREATE (...)` works for bulk load, and one `MATCH (a), (b) WHERE b.id = a.id + 1 CREATE ...` builds a chain. For graph.json loading, prefer `UNWIND $rows AS r CREATE ...` with the rows as a param so load is a few statements, not thousands. I have not tested that form.
- A Rust panic traps the instance, and it must be replaced (see trap.js, `isWasmTrap`). I did not trigger one.
- Quantifier bound cap is 500 hops (see above). Always anchor the start node.
- Reproduce the browser run: serve the repo root with `python3 -m http.server 8791 --bind 127.0.0.1` and open `/spike/spike-wasm.html?depth=300&open=1`. Results are written to the page and to the console as `SPIKE_RESULT {...}`. The spike page and its two scripts (`spike-wasm.js`, `spike-open-worker.js`) lived in `web/` when this was written and now sit in `spike/` at the repo root, so they are not served with the page; they load relate-wasm from `../web/vendor/relate-wasm/` and the fixture from `../tests/fixtures/small.rl`.
- To regenerate the fixture: `relate -d tests/fixtures/small.rl "CREATE (:Seg {id:1})-[:FLOWS_TO]->(:Seg {id:2})-[:FLOWS_TO]->(:Seg {id:3})"`.

## graph.json (Task 6)

`make store` writes `web/data/graph.json` (2.51 MB for the whole Cape Fear basin store; 2.17 MB with the box ending at 36.0 N; 4.3 MB before the basin filter in docs/decisions/segments.md) and loads the same JSON into `store/first-call.rl`, so the browser and the committed store hold the same graph. Shape:

    {
      "version": 1,
      "schema": {
        "nodes": {"Facility": "uin", "Permit": "npdes_id", "Outfall": "id", "Seg": "id", "Intake": "id", "Utility": "pwsid"},
        "rels": {"FLOWS_TO": ["Seg", "Seg"], "BUYS_FROM": ["Utility", "Utility"], ...},
        "fulltext": {"Outfall": "name", "Facility": "name", "Utility": "name"}
      },
      "load": {
        "indexes": ["CREATE INDEX seg_id IF NOT EXISTS FOR (n:Seg) ON (n.id)", ...],
        "nodes": {"Seg": "UNWIND $rows AS r CREATE (n:Seg) SET n = r", ...},
        "rels": {"FLOWS_TO": "UNWIND $rows AS r MATCH (a:Seg {id: r.a}) MATCH (b:Seg {id: r.b}) CREATE (a)-[x:FLOWS_TO]->(b) SET x = r.p", ...}
      },
      "nodes": {"Seg": [{"id": "s8869838", "name": "Hasketts Creek", "river_km_to_mouth": 450.903, "tidal": false}, ...], ...},
      "rels": {"FLOWS_TO": [{"a": "s10518374", "b": "s10518366", "p": {"km": 8.649, "hours": 9.9934, "tidal": false, "pool": false, "velocity_missing": false, "entry": 10518372}}, ...], ...}
    }

- `schema.nodes` gives each label's key property; `schema.rels` gives each type's (from label, to label). A node row is its property map. A rel row is `{a, b, p}`: the from and to keys, and the property map (`p` is absent for types with no properties: HOLDS, HAS_OUTFALL, DRAWS_FROM, OPERATES).
- `load` holds the exact statements. Run `indexes` first (one statement each, so the endpoint MATCHes are indexed), then every `nodes` statement, then every `rels` statement, each with `{rows: batch}`. Python uses batches of 5,000. Null properties are omitted by `SET n = r`.
- This replaces the quadratic cross-join build from the spike. Measured in Node 23 with relate-wasm 1.0.1 on the Cape Fear graph.json as it was then (20,977 nodes, 22,547 rels, before the basin filter; the graph then had 11,850 nodes and 12,987 rels; 11,851 and 12,998 since the Notice node was added on 2026-11-18): load 1.6 s, then `call_list_river` from Asheboro 34 ms. Every query in `agent/queries.json` ran in wasm with the same results as Python (33 river paths, 72 sale edges, 51 intakes in the 50-mile circle, no Raleigh path).
- Map files beside it (sizes and counts as of Task 6, before the basin filter; current figures are in "Whole basin" below): `rivers.geojson` 4.85 MB (16,582 segments, one MultiLineString per segment with one line per reach in downstream order, a `comids` property in the same order, coordinates rounded to 5 decimals with repeated points dropped, then simplified), `intakes.geojson` 47 KB (all 185 intakes, `seg` null where unsnapped), `utilities.json` 67 KB (700 utilities).

### rivers.geojson simplification (Task 6 fix round 1)

Each reach line goes through Douglas-Peucker (`simplify` in pipeline/build_store.py, stdlib, planar in degrees) with `RIVER_TOLERANCE = 0.001` degrees, about 100 m. The first and last point of every reach are always kept, so reaches still join end to end and the lines stay 1:1 with `comids`. Checked after the rebuild: every reach endpoint equals the unsimplified file's, all 19,195 within-segment joins still meet exactly, and every feature has as many lines as comids.

| Tolerance (degrees) | Points | rivers.geojson |
|---|---|---|
| none (5-decimal rounding only) | 529,429 | 13.52 MB |
| 0.0002 (~20 m, the starting value) | 244,979 | 7.61 MB |
| 0.0004 | 170,826 | 6.07 MB |
| 0.002 (~200 m) | not measured | 4.35 MB |
| 0.001 (~100 m, chosen) | 112,556 | 4.85 MB |

Why 0.001 and not under 4 MB: the format has a floor of about 4.0 MB. With every reach cut to its two endpoints the coordinates are still 1.52 MB (35,777 reaches), the 16,582 Feature wrappers 1.48 MB, and the id, name and comids properties 0.98 MB. Past 0.001 the file only creeps toward that floor (doubling to 0.002 saves 0.5 MB) while shapes get coarser. 100 m is under half a pixel when the whole basin (about 250 km) fills a 1,000 px map, and about twice the positional accuracy of the 1:100,000 NHDPlus medium-resolution source. Getting well under 4 MB would need a format change (for example TopoJSON, or one line per segment instead of per reach), which changes Ruling AF.

## Web data layer (Task 7)

`web/db.js` `openDb(opts)` builds the database from graph.json's own `load` statements (indexes, then nodes, then rels, batches of 5,000) and exposes `db.query(cypher, params) -> Promise<{rows, ms}>`. Node load measured on the Cape Fear graph as it was then: 1.6 to 1.8 s (`db.loadMs`; the whole-basin graph loads in 1.0 to 1.3 s, see the last section). Queries from Asheboro in Node: `call_list_river` 34 ms (33 paths), `call_list_buyers` 4 ms, `radius_contrast` 2 ms. In the browser with no opts it fetches `vendor/relate-wasm/relate_bg.wasm`, `data/graph.json` and `data/queries.json` (written by `make store`, identical to agent/queries.json) relative to the page, so `python3 -m http.server -d web` works. `web/calllist.js` ports the Python post-processing and is checked against Python in tests/web/calllist.test.mjs.

## The page (Task 8)

`make web` serves `web/` at http://127.0.0.1:8000, bound to this machine only. `web/index.html` loads Leaflet 1.9.4 (vendored in `web/vendor/leaflet/` with its BSD-2-Clause LICENSE; canvas renderer, no tile layer) and `web/app.js`, which opens the graph with `openDb()` and fetches `nc.geojson`, `rivers.geojson`, `intakes.geojson` and `utilities.json` beside it. Pins snap with `web/snap.js` (`snapPin(lat, lon, segIndex, maxKm = 2)`, a 0.05-degree grid over every reach line) and run `call_list_river_seg` from the snapped reach (Ruling AN).

Map files added for the page:

- `rivers.geojson` features carry per-reach `km` and `hours` arrays aligned with `comids` (hours null where NHDPlus has no velocity): 5.58 MB, up from 4.85 MB.
- `nc.geojson`: North Carolina's outer rings from the US Census 2024 cartographic boundary file (states, 1:5,000,000, KML), simplified at 0.005 degrees: 12 KB.
- `utilities.json` rows gain `lat`, `lon`: the centroid of each system's service area in US EPA's Community Water System Service Area Boundaries layer (617 of 700 utilities). SDWIS has no coordinates, and its mailing-address ZIPs put several Sanford-area buyers in Charlotte, so ZIPs were not used. 11 of the 67 Asheboro buyers have no service area there; the page lists them and says it draws no line for them.

`web/data` was 9.6 MB in all at this point; after the basin filter it was 4.3 MB, and for the whole basin it is 4.9 MB (see below).

### Browser check

Date: 2026-11-13. Chrome 157.0.8103.51 (headless, Playwright MCP), macOS 26.6.2, viewport 1440 x 900. `make web` on localhost.

1. Load with every non-localhost request aborted (Playwright route): three loads, zero requests blocked, so nothing left the machine. Requests made, all local: the page, `app.js`, `db.js`, `calllist.js`, `snap.js`, `map.js`, Leaflet JS and CSS, relate.js, its opfs.js snippet, `relate_bg.wasm`, and the six `data/` files. No console errors.
2. The Asheboro story plays end to end on load: the 50-mile circle (51 intakes inside, 2 downstream, 2 of the 10 notice systems), the river lighting with the km counter and the ten intakes in arrival order, then the pipe lines, ending on 77 systems and 1,322,885 people (river 10 and 806,849; conservative 47 and 1,069,372), matching the CallList. Clocks: Bladen Bluffs "at least 188 hours, lock pools", people "not reported"; Brunswick, CFPUA, Pender and Global Cellulose Fiber-Riegelwood "no estimate, tidal", tidal from km 327.6. The emergency box gives 114 systems and 2,319,049 people.
3. With the browser context set offline after load: the picker (search "chemours", Enter) runs that outfall; a pin in the Atlantic (33.9, -77.3) shows "No stream within 2 km of this point" and leaves the previous result and totals unchanged; a pin on the Deep River (35.4862, -79.4409) snaps to reach 8875906 of segment s8875954 and runs `call_list_river_seg`.
4. Phone width (390 px): no horizontal scroll; the map, caption, call list and Cypher panel stack.

Timings (three loads, network blocked):

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Graph load into relate-wasm (`db.loadMs`) | 1,312 ms | 1,338 ms | 1,332 ms |
| Page start to graph loaded and picker list queried | 1,524 ms | 1,494 ms | 1,484 ms |
| Page start to the Asheboro call list computed (interactive) | 1,570 ms | 1,544 ms | 1,536 ms |
| `radius_contrast` | 1.1 ms | 1.2 ms | 1.2 ms |
| `call_list_river` | 19.5 ms | 19.3 ms | 20.3 ms |
| `call_list_buyers` | 4.0 ms | 4.0 ms | 4.2 ms |

`call_list_river_seg` from the Deep River pin: 22.3 ms. The story itself runs about 19 s by design (5 s circle, 9 s river, 4.5 s pipe); "Skip to the full list" ends it at once, and `prefers-reduced-motion` skips the animation.

Eric's own Wi-Fi-off check on a clean machine stays on the Task 11 list.

## Basin filter (final review, 2026-11-13)

The store now holds only reaches that drain to the Cape Fear outlet (docs/decisions/segments.md, "Basin filter"). Sizes from `make store` with the box ending at 36.0 N (the whole basin is in the last section):

| File | Before | After |
|---|---|---|
| `store/first-call.rl` | 1.25 MB | 0.68 MB |
| `web/data/graph.json` | 4.32 MB | 2.17 MB |
| `web/data/rivers.geojson` | 5.58 MB (16,582 segments) | 1.97 MB (5,761 segments, 12,812 reaches, 40,269 points) |
| `web/data/intakes.geojson` | 47 KB (185 intakes) | 47 KB (185 intakes, 20 with a `seg`) |
| `web/data/utilities.json` | 86 KB (700 utilities) | 86 KB (700 utilities) |
| `web/data` in all | 10.1 MB | 4.3 MB |

Graph: 10,123 nodes (1,066 Facility, 1,192 Permit, 1,219 Outfall, 5,761 Seg, 185 Intake, 700 Utility) and 11,213 relationships (1,182 HOLDS, 1,219 HAS_OUTFALL, 1,219 DISCHARGES_TO, 6,509 FLOWS_TO, 20 DRAWS_FROM, 185 OPERATES, 879 BUYS_FROM).

Browser check after the change: headless Chrome (Playwright), `make web` equivalent on 127.0.0.1, fresh browser context. Graph load into relate-wasm 719 ms and 796 ms on two loads; page start to the Asheboro call list 994 ms. 20 requests, all to 127.0.0.1 (one more than before: `web/esc.js`), no console errors, Ask panel present. Asheboro still ends on 77 / 1,322,885 with the conservative 47 / 1,069,372. South Durham WRF shows "at least 19 hours, lakes" for Sanford. A pin on the Tar River near Rocky Mount gives "No stream within 2 km of this point".

## Whole basin (2026-11-13)

The box was widened from (-80.1, 33.7, -77.6, 36.0) to (-80.1, 33.7, -77.4, 36.4) so the build covers the whole Cape Fear basin (docs/numbers.md, Scope). Sizes from `make store`:

| File | Box to 36.0 N | Whole basin |
|---|---|---|
| `store/first-call.rl` | 0.68 MB | 0.79 MB |
| `web/data/graph.json` | 2.17 MB | 2.51 MB |
| `web/data/rivers.geojson` | 1.97 MB (5,761 segments, 12,812 reaches, 40,269 points) | 2.26 MB (6,521 segments, 14,854 reaches, 46,452 points) |
| `web/data/intakes.geojson` | 47 KB (185 intakes, 20 with a `seg`) | 47 KB (185 intakes, 27 with a `seg`) |
| `web/data/utilities.json` | 86 KB (700 utilities) | 86 KB (700 utilities) |
| `web/data` in all | 4.3 MB | 4.9 MB (4,927,306 bytes) |

Graph: 11,850 nodes (1,365 Facility, 1,522 Permit, 1,557 Outfall, 6,521 Seg, 185 Intake, 700 Utility) and 12,987 relationships (1,510 HOLDS, 1,557 HAS_OUTFALL, 1,557 DISCHARGES_TO, 7,272 FLOWS_TO, 27 DRAWS_FROM, 185 OPERATES, 879 BUYS_FROM).

Graph load into relate-wasm in Node 23.11 (`db.loadMs` from `web/db.js` `openDb`, graph.json read and parsed beforehand, three runs in one process): 1,311 ms, 1,214 ms, 1,024 ms; with the parse of graph.json included, 1,362, 1,223 and 1,034 ms. The earlier Node figure for the 36.0 box was 1.6 to 1.8 s measured on a different, larger graph (see above), so the two are not comparable; the browser load at the 36.0 box was 719 and 796 ms. Page weight is under the 8 MB and 4 s marks this check was given.
