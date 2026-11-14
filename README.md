# First Call

Who to phone when something goes into the river: every water utility below a discharge, in the order the water reaches them, plus the towns that buy their water and never show up on a river map.

Built for the Relate by Neo4j Hackathon. The database is one committed Relate store, the page runs it in a browser tab, and the page works offline with no keys.

## Run it

You need `git`, `make`, `python3` (3.9 or later, tested with 3.9.6, the one macOS ships) and a current browser. Nothing gets installed, no key is needed, and nothing the page loads comes from outside your machine.

```sh
git clone https://github.com/esbuilds/first-call.git first-call
cd first-call
make demo
```

Then open http://127.0.0.1:8000/ and wait about two seconds while the graph loads into the tab. The Asheboro story plays on its own: a 50-mile circle, then the river lighting downstream with the ten intakes switching on in order, then lines out to the towns that buy that water. The counter ends on 77 systems and 1,322,885 people. "Skip to the full list" jumps to the end.

`make demo` checks that the store and the page's data files are in the checkout and current, then serves `web/` on 127.0.0.1 only. If port 8000 is taken, run `make demo PORT=8001`. Ctrl+C stops it. `make web` serves the same folder on 127.0.0.1 without the checks.

Things to try once it has played:

- Type a facility name or permit ID in the search box (for example `chemours` or `NC0026123`) and press Enter.
- Click "Drop a pin", then click on any stream in the basin. The walk starts from the nearest reach within 2 km.
- Tick "Include emergency connections" to see why the default leaves them out.
- Click any number in the call list to see the Cypher query that produced it, with its run time.

## What it does, and why

On July 22, 2026, NC DEQ announced that the City of Asheboro's wastewater treatment plant measured 2,010 parts per billion of 1,4-dioxane, a likely human carcinogen, on July 10, against a safe downstream level of 22 ppb, and that it had notified downstream water systems. The release names ten of them: Bladen Bluffs Water System, Brunswick County, Cape Fear Public Utility Authority, City of Dunn, Fayetteville PWC, Harnett Regional Water, International Paper Co., Pender County, Pilgrim's Pride Water System and City of Sanford.

Release: [DEQ notifies water systems of elevated 1,4-dioxane levels in Asheboro's wastewater](https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater) (NC DEQ, July 22, 2026).

The notice names ten. The release says "including," so DEQ may have called others. Working out that list today is a manual job. First Call does it as a graph walk: start at the permitted outfall, follow the river network downstream to every drinking-water intake below it, then leave the river and follow the pipe to every utility that buys water from those intakes, up to three sales deep. Each row has river km, hours of travel at mean annual flow, and people served.

From the Asheboro outfall the river walk returns the same ten systems the notice names, none missing and none added. The sales chain adds 67 more systems serving 516,036 more people that no river map shows.

First Call answers "who is downstream of this outfall." It does not say who caused anything, and it says nothing about concentrations at anyone's tap.

## The numbers, and where each one comes from

Every system count, people count, km and hour below is computed from the committed store (`store/first-call.rl`); the notice figures are quoted from the dated DEQ release. The tests named here check them, so `.venv/bin/pytest -q` and `npm test` fail if the store stops reproducing them. How tightly: system and people counts, buyers by depth, and which ten systems the river walk returns are exact. The tidal start, km 327.6, is checked to 0.05 km. River km and hours are checked against the spike's figures, not to the decimal shown: km to within 1% for Sanford, Fayetteville PWC, the Kings Bluff intake and International Paper, and hours to within 3% for Sanford and Fayetteville PWC (Sanford's 110 h is checked exactly in `npm test`). The other km and hours in the river table are what the store returns, and are not pinned by a test.

| From the Asheboro outfall (NC0026123001) | Systems | People | Query | Test |
|---|---|---|---|---|
| River walk only | 10 | 806,849 | `call_list_river` | `test_asheboro_river_only` (tests/pipeline/test_hero.py) |
| Plus permanent buyers, up to 3 sales deep (the headline) | 77 | 1,322,885 | `call_list_river` + `call_list_buyers` | `test_asheboro_with_buyers`; JS: "Asheboro: 77 systems..." (tests/web/calllist.test.mjs) |
| Conservative | 47 | 1,069,372 | same | same two tests |
| Emergency links followed too (wrong, shown to explain the filter) | 114 | 2,319,049 | same, `include_emergency: true` | `test_emergency_toggle`; JS: "emergency toggle: 114 systems..." |

The 77 break down as the 10 river systems, 40 buyers one sale deep, 25 two deep and 2 three deep (`test_asheboro_with_buyers`).

What the variants mean:

- **Headline (77 / 1,322,885).** Every active system that buys water from a river system over a permanent (`P`) link in SDWIS, up to three sales deep. A buyer reachable through several sellers is listed once, under the nearest seller.
- **Conservative (47 / 1,069,372).** The ten river systems plus the 37 direct buyers whose permanent sellers are all river systems from this walk (262,523 people). It drops buyers two or three sales deep, and direct buyers that also buy from a system outside this walk. Defined in docs/decisions/numbers.md.
- **Emergency (114 / 2,319,049).** Following SDWIS emergency (`E`) links as well. This is wrong for a call list: an emergency interconnect is normally closed, so those systems are not drinking this water on an ordinary day. Following them adds 37 systems, among them the City of Durham and Orange Water and Sewer Authority (`call_list` with `include_emergency`).

The river rows (from `call_list`, the same table as docs/decisions/numbers.md; checked by `test_asheboro_river_only` and `test_clock_rules`):

| System | River km | Hours at mean annual flow | People (SDWIS) |
|---|---|---|---|
| Pilgrim's Pride Water System | 115.1 | 85 | 1,040 |
| City of Sanford | 149.7 | 110 | 48,350 |
| Harnett Regional Water | 174.4 | 123 | 121,885 |
| City of Dunn | 190.0 | 133 | 12,497 |
| Fayetteville PWC | 230.9 | 160 | 226,441 |
| Bladen Bluffs Water System | 275.4 | at least 188 (lock pools) | not reported |
| Brunswick County | 357.7 | no estimate, tidal | 151,357 |
| Cape Fear Public Utility Authority | 357.7 | no estimate, tidal | 212,227 |
| Pender County | 357.7 | no estimate, tidal | 32,302 |
| Global Cellulose Fiber-Riegelwood (named in the notice as International Paper Co.) | 368.7 | no estimate, tidal | 750 |

The 50-mile circle at the start of the story (query `radius_contrast`, test "reachCheck: no path to Raleigh... radiusContrast numbers" in tests/web/calllist.test.mjs): 51 NC surface-water intakes fall inside a 50-mile circle around the outfall, 2 of them are downstream of it, and 2 of the 10 notice systems are inside it.

### Reading the numbers honestly

- **People are not "people drinking Cape Fear water."** 516,036 is people served by systems that buy from a river system. Some buyers also have their own intakes, wells or other sellers, so not all of their water comes from this river. Oak Island, for example, gets a blend of Brunswick County's Cape Fear River plant and its groundwater plant (see the outside checks below). That is why the page shows the conservative 47 / 1,069,372 next to the headline.
- **One population source.** Every population figure is SDWIS's, on every screen. EPA's service-area layer gives different numbers (the design spike on 2026-11-12 found CFPUA at 181,242 there against 212,227 in SDWIS), so it is not used for counts.
- **Bladen Bluffs reports 0 people in SDWIS.** The page shows "not reported," never "0 people," and the system still counts as one of the ten.
- **International Paper's intake is listed under its SDWIS name,** Global Cellulose Fiber-Riegelwood (PWSID NC0424820), with a note that the notice calls it International Paper Co.
- **Hours are at mean annual flow** (NHDPlus V2.1 `TOTMA`). Summer low flow is slower, so real travel times can be longer. A few small lake reaches above every intake (4.9 km in all) have no velocity in NHDPlus and are skipped in the hours sum, so hours are a slight underestimate.
- **Lakes and reservoirs get a warning.** Lake reaches with no NHDPlus velocity count no time at all, so when a path has more than 5 km of them (`MISSING_KM_WARN` in `pipeline/queries.py`), the row reads "at least N hours at mean annual flow; X km of lake or reservoir have no NHDPlus velocity". From South Durham WRF, for example, Sanford is 52.4 km away and 29.3 km of that is New Hope Creek, Jordan Lake and Haw River reaches with no velocity, so it reads "at least 19 hours" (`test_reservoir_path_gets_a_warning`). Asheboro's 4.9 km stays under the threshold, so its rows keep the clocks in the table above (the tidal rows also cross lake and tidal reaches with no velocity, but the tide comes first and they get no estimate). A path past a lock pool with more than 5 km of lake gives both reasons, joined by ", and ". Across the 1,557 outfalls in the store, 3,728 river rows (from 726 outfalls) carry the lake warning.
- **Tidal water gets no clock.** NHDPlus flags the lower Cape Fear as tidal from **km 327.6** on the store's route from Asheboro. (The design spec said 329.7, measured on the USGS NLDI mainstem during an earlier spike; the number on screen is the store's.) Any row whose path crosses a tidal reach shows "no estimate, tidal" and no number, because NHDPlus has no travel time there. That covers the Kings Bluff intake (Brunswick County, CFPUA, Pender County) and Global Cellulose Fiber-Riegelwood.
- **Lock pools get a warning.** Bladen Bluffs is below William O. Huske Lock and Dam, and NHDPlus velocity ignores the pool, so the row says "at least 188 h" with a lock pools tag, and its tooltip gives the full reason ("at least 188 hours at mean annual flow; lock pools slow the river and NHDPlus velocity ignores them").
- **The route is the fewest-hop route, not quite the shortest in km.** The basin's lower reaches are braided: from Asheboro there are about 4.8 billion distinct downstream paths, so enumerating them all never finishes, and Relate has no weighted shortest path. The walk uses `ALL SHORTEST` (fewest segment hops) and keeps the one with the least km among those. For the ten Asheboro rows that route is 0.25 to 0.26 km (about 0.3 km) longer than the true least-km route (docs/decisions/numbers.md). Across all 1,557 outfalls in the store the worst case is 1.345 km (permit NCG550123 and 19 other outfalls tie at that figure). In the same comparison against a least-km walk, every river row got the same clock (tidal, lock pool and the lake warning), so no clock changes. That all-outfall comparison is a one-off check, last run on 2026-11-13 against the whole-basin store; it is not in the test suite.

### Scope

This build covers the **whole Cape Fear River basin**, from the upper Haw River at Greensboro and Burlington to the river mouth. `make store` fetches NHDPlus inside a bounding box (-80.1, 33.7, -77.4, 36.4, `BBOX` in `pipeline/build_store.py`, imported by the tests), then keeps only the reaches that drain to the Cape Fear outlet: 14,854 of the box's 45,205. The basin spans -80.065 to -77.496 and 34.208 to 36.349, so the box contains it, and the same filter run over the all-NC flowlines gives the identical 14,854 reaches. The Neuse, Tar, Lumber and Pee Dee reaches inside the box are left out of the store, the map and the pin snap. Nine places where an NHDPlus flowline stops 0.8 to 1.8 m short of the reach it flows into are joined first (`bridge_gaps` in `pipeline/nhd.py`), so Northeast Creek, Barbecue Creek and Stony Creek stay connected to the Cape Fear.

The store holds 1,557 outfalls, 185 NC surface-water intakes (27 of them snapped to a Cape Fear basin reach) and 700 utilities. Every one of the 1,557 outfalls USGS NLDI lists upstream of the Cape Fear outlet (884 distinct reaches) sits on a basin reach, so none is left out; 330 of them are north of 36.0° N (upper Haw River, Greensboro and Burlington), which an earlier build with the box ending at 36.0° N could not reach. An outfall or pin in another basin is not in the store, and the page will not find it: a pin on the Tar River near Rocky Mount (35.95, -77.80) gets "No stream within 2 km of this point" (tests/web/snap.test.mjs). This build does not cover the rest of the state. Ask "will it reach Raleigh?" and the answer is no path (`test_no_path_to_raleigh`). Raleigh draws from the Neuse basin, so its intakes are in the store but snapped to no reach, and no FLOWS_TO path can reach them.

Snapped intakes whose reach name does not match their source name are listed for a check by hand in [docs/decisions/intake-review.md](docs/decisions/intake-review.md), which `make store` regenerates (13 of the 27 today, among them Randleman Lake on the Deep River and University Lake on Morgan Creek).

## How Relate is used

- **The committed store.** `store/first-call.rl` (0.79 MB) is the whole graph: 11,850 nodes and 12,987 relationships. Open it with the `relate` CLI or the Python package to inspect it.

  ```
  (:Facility {uin, name})-[:HOLDS]->(:Permit {npdes_id, name, type, major, stormwater})
  (:Permit)-[:HAS_OUTFALL]->(:Outfall {id, name})-[:DISCHARGES_TO {km, hours, tidal, velocity_missing, missing_km}]->(:Seg)
  (:Seg {id, name, river_km_to_mouth, tidal})-[:FLOWS_TO {km, hours, tidal, pool, velocity_missing, missing_km, entry}]->(:Seg)
  (:Intake {id, name, lat, lon})-[:DRAWS_FROM]->(:Seg)
  (:Utility {pwsid, name, population, active, cws})-[:OPERATES]->(:Intake)
  (:Utility)-[:BUYS_FROM {availability}]->(:Utility)      // availability P, E or S
  ```

  `Seg` is a chain of NHDPlus reaches merged so paths stay short (docs/decisions/segments.md); the edge properties carry the reasons a clock is refused or flagged, so those answers come from data.
- **Quantified path patterns with `ALL SHORTEST`.** The river walk is one anchored pattern, `MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)`, with km, hours, tidal and pool folded over the path's relationships in Cypher. The sales chain is `(root:Utility)<-[:BUYS_FROM]-{1,3}(:Utility)`. `reach_check` (the "will it reach Raleigh?" answer) joins both in one statement: a `BUYS_FROM{0,3}` chain from the utility back to an intake, then the `FLOWS_TO` path from the outfall to it. Every template is in `pipeline/queries.py` and is written verbatim to `agent/queries.json` and `web/data/queries.json`, so the page, the agent and the tests run the same Cypher.
- **Full-text indexes.** `outfall_name_ft`, `facility_name_ft` and `utility_name_ft` back the search box and the agent's `find_start` tool.
- **relate-wasm in the tab.** The page runs `@relate/relate-wasm` 1.0.1 (vendored in `web/vendor/relate-wasm/`). relate-wasm has no way to open `.rl` bytes (tried in docs/decisions/wasm.md), so the page rebuilds the same graph in memory from `web/data/graph.json`, which `make store` writes from the same build as the `.rl` file. In headless Chrome the load took 0.7 to 0.8 s on 2026-11-13; the Asheboro river query took about 20 ms when it was last timed, on the larger graph before the basin filter.
- **The MCP server.** `relate serve -d store/first-call.work.rl --mcp stdio` gives a Claude client `read_cypher`, `write_cypher` and `get_schema` on a copy of the store (see below).

Small post-processing turns query rows into a call list (keep the least-km row per utility, list each buyer once under its nearest seller, apply the clock rules, sum people). It lives in `pipeline/queries.py` and is ported line for line to `web/calllist.js`; `npm test` runs the Python version and compares (test "parity with Python call_list...").

### Why a graph and not SQL

SQL can do this. Two recursive CTEs (one down the river network, one up the sales chain) and about seven joins would give the same rows. The graph's case is that the answer is a path that crosses two networks, from river segment to intake to utility to buyer, and Cypher states that path as one pattern you can read on screen and hand to an agent. The path itself is the deliverable: the breadcrumb a duty officer reads out on the phone.

## The agent (optional; needs a key or a Claude client, and network)

The map and call list work with neither. The agent drafts a call sheet from the graph's paths, declines questions the graph can't answer ("is my water safe?") and anything off-topic in one line, and answers "no path" with the query when there isn't one. A human sends every notice.

**In the page (bring your own key).** Open "Ask" in the right column, paste an Anthropic API key, and ask, for example, "Who do I call about the Asheboro discharge?" or "Will it reach Raleigh?". The key stays in that tab's memory: it is not stored, logged, or sent anywhere except `api.anthropic.com`. Reloading clears it. The default model is `claude-opus-5-5` (Sonnet 5.5 and Haiku 5.5 are in the menu). Each request may take up to 120 s (docs/decisions/agent.md), the panel shows elapsed seconds while it waits, and a run is capped at 6 tool calls. Its tools are `find_start`, `downstream_call_list` and `explain_path`, which run the same templates against the in-tab database. It writes nothing. `downstream_call_list` starts from an outfall (a discharge), a utility's river intake (a withdrawal, for example "Fuquay-Varina wants 6 million gallons a day from Sanford's plant. Who is downstream of that?") or a lat/lon (a proposed site, snapped like Drop a pin). Claude Desktop takes the first two; a map point needs the page.

**Through Relate's MCP server (Claude Desktop or Claude Code).** Needs the `relate` CLI and the Python setup below, plus your own Claude client and network.

```sh
make agent
```

This copies the shipped store to `store/first-call.work.rl` (once; it keeps saved runs after that) and prints a Claude Desktop config with this checkout's absolute paths. Paste it under `mcpServers` in `claude_desktop_config.json`, restart Claude Desktop, and paste `agent/prompt.md` into a Project's instructions. For Claude Code, run `claude --append-system-prompt-file agent/prompt.md` in the repo and approve the `.mcp.json` server. Claude Desktop serves the store `--read-only`, because it starts a second server for Cowork and Code sessions and a writer would lock the file; there the agent skips saving runs. Under Claude Code, each answer writes one `(:Run)` node (inputs, query, summary) to the work copy so you can inspect what the agent did; the shipped store is never written (`test_mcp_tools_and_hero` checks its hash). A rebuild with `make store` leaves the work copy and its Runs alone; delete the work copy to start fresh from the shipped store.

## Rebuild and test

Only needed to rebuild the store or run the tests. The demo needs none of it.

Requirements: Python 3.10 or later, Node 22 or later (tested with 23), network access, and the `relate` CLI.

```sh
python3.12 -m venv .venv                    # any Python 3.10 or later; see the note below
.venv/bin/pip install -r requirements.txt   # pytest, relate-db 1.0.1
npm ci                                      # @relate/relate-wasm 1.0.1, for the Node tests
curl -sSfL https://relatedb.ai/install.sh | bash   # relate CLI into ~/.local/bin (tested with 1.0.1)
```

The venv must not be built from macOS's own `python3`, which is 3.9: the pipeline uses `str | None` annotations that 3.9 rejects, and `npm test` then fails in its Python parity test. Use Homebrew's (`brew install python@3.12`) or one from python.org. `make demo` is unaffected and runs on 3.9.

Then:

```sh
npm test                 # page logic in Node; needs .venv for the Python parity test
make data                # fetch the raw files into data/raw/ (cached; network)
.venv/bin/pytest -q      # pipeline, hero query and MCP tests; needs data/raw and the relate CLI
make store               # rebuild store/first-call.rl, web/data/* (prompt.md copied from agent/prompt.md),
                         # agent/queries.json and docs/decisions/intake-review.md from data/raw
```

`make data` reads live public services. ECHO's bulk files are replaced over time, so a rebuild on a later date can give different counts than the committed store; `git diff web/data` and the tests will show it. (`store/first-call.rl` always shows as modified after a rebuild, because its bytes differ on every build; `git checkout store` restores it.) The committed store was built from files fetched on 2026-11-13.

## Data sources and licenses

All raw data was fetched on 2026-11-13 by `pipeline/fetch.py`. None of it is committed except what `make store` derives from it.

| Layer | Used for | Where it comes from | Terms |
|---|---|---|---|
| NHDPlus V2.1 medium-resolution flowlines | River network, length, travel time (`TOTMA`, `VA_MA`), tidal flag | US EPA and USGS; read from Esri's hosted copy (ArcGIS Online, "National_Hydrography_Dataset_Plus_Medium_Resolution", layer 2) | US government data, public domain |
| NC DEQ public water supply surface-water intakes | The 185 intakes, their PWSIDs and locations | NC DEQ Division of Water Resources ArcGIS layer `DWR_PWS_SurfaceWaterSources_NoDoD` | NC public record; the layer states no license |
| SDWIS, via EPA ECHO (`SDWA_latest_downloads.zip`, NC rows) | Utilities, population, active status, the sales chain (`SELLER_PWSID`, availability P/E/S) | US EPA | US government data, public domain |
| ICIS-NPDES, via EPA ECHO (`npdes_downloads.zip`, NC rows) | Permit and facility names, permit types, major flag, stormwater flag | US EPA | US government data, public domain |
| USGS NLDI `npdes` features | Which river reach (COMID) each outfall discharges to | USGS, `api.water.usgs.gov/nldi`, navigated upstream from the Cape Fear outlet | US government data, public domain |
| EPA Community Water System Service Area Boundaries | Only the end points of the buyer lines on the map (service-area centroids). Not used for any count. 11 of the 67 Asheboro buyers have no boundary there and are listed without a line. | US EPA ArcGIS layer `Water_System_Boundaries` | US government data, public domain |
| Census 2024 cartographic boundary file, states, 1:5,000,000 | The North Carolina outline on the map | US Census Bureau | US government data, public domain |
| NC DEQ press release, July 22, 2026 | The ten notice names, 2,010 ppb, 22 ppb | Linked above | Quoted |

**Outfalls map through USGS NLDI `npdes`, not ECHO's NPDES_CATCHMENTS file,** because that file gives one point per permit and often the wrong reach: for Asheboro it points about 40 km away, near Ramseur, and it agrees with NLDI for only 466 of 1,476 NC permits (docs/decisions/outfalls.md).

Vendored code:

| Library | Version | License | File |
|---|---|---|---|
| relate-wasm (`@relate/relate-wasm`) | 1.0.1 | Apache-2.0 | `web/vendor/relate-wasm/LICENSE` |
| Leaflet | 1.9.4 | BSD-2-Clause | `web/vendor/leaflet/LICENSE` |
| Archivo (variable, width and weight axes) | 2.001 | OFL-1.1 | `web/vendor/fonts/OFL-Archivo.txt` |
| JetBrains Mono (variable, weight axis) | 2.304 | OFL-1.1 | `web/vendor/fonts/OFL-JetBrainsMono.txt` |

The fonts are served from `web/vendor/fonts/`, so the page looks the same on any OS and fetches nothing at runtime. Archivo is `ofl/archivo/Archivo[wdth,wght].ttf` from github.com/google/fonts at commit 95f4904; JetBrains Mono is `fonts/variable/JetBrainsMono[wght].ttf` from the v2.304 release at github.com/JetBrains/JetBrainsMono. Both were cut to a Latin subset and converted to woff2 with fontTools `pyftsubset`, keeping every OpenType feature. OFL-1.1 allows bundling them with software under any license, provided the license file travels with them.

The npm package for relate-wasm ships no LICENSE or NOTICE file, so the Apache-2.0 text beside it is copied from the same project's `relate-db` 1.0.1 Python package (Relate Authors, github.com/relatedb/relate). There is no NOTICE file upstream to carry.

## Sales links checked against outside sources

The sales chain comes from SDWIS. Three links on the Asheboro list were checked against utility and county pages on 2026-11-13. All three agree with the store, where each is a permanent (`P`) link.

| Link in the store | What the outside page says | Page |
|---|---|---|
| Holly Springs (NC0392050) buys from Harnett Regional Water (NC0343045) | "The Town of Holly Springs purchases water from the Cape Fear River, which is treated at Harnett County's Regional Water Treatment Plant." It lists Cary and Apex as emergency connections, matching the `E` links in SDWIS. | [Town of Holly Springs, Drinking Water](https://hollyspringsnc.gov/2191), accessed 2026-11-13 |
| Oak Island (NC0410020) buys from Brunswick County (NC0410045) | "As of December 2024, Brunswick County's current wholesale customers include Bald Head Island, Holden Beach, Oak Island, and Ocean Isle Beach." Oak Island gets a blend of the Northwest plant (Cape Fear River) and the 211 groundwater plant. | [Brunswick County 2024 Annual Drinking Water Quality Report](https://brunswickcountync.gov/DocumentCenter/View/6738) (PDF), accessed 2026-11-13 |
| CFPUA - Wrightsville Beach (NC0465020) buys from CFPUA-Wilmington (NC0465010) | "Wrightsville Beach has been a wholesale customer of CFPUA for years, receiving nearly half of its drinking water from the company," from the Sweeney plant; CFPUA took over the town's system in September 2025 and some water still comes from the town's wells. | [Town of Wrightsville Beach, CFPUA consolidation](https://townofwrightsvillebeach.com/543/Town-of-Wrightsville-Beach-Cape-Fear-Pub), accessed 2026-11-13 |

Two of the three pages also back the people-count caveat above: Oak Island and Wrightsville Beach get part of their water from wells.

## Tested on

- macOS 26.6.2 (Apple silicon), Chrome 157 (headless, through Playwright), Python 3.12 for the pipeline, system Python 3.9 for `make demo`, Node 23, GNU Make 3.81. 2026-11-13.
- Earlier browser checks (docs/decisions/wasm.md): the page loads with every non-localhost request blocked and nothing tries to leave the machine; with the browser set offline after load, search and pins still work; at 390 px wide there is no horizontal scroll.

### Clean-machine check

Simulated on 2026-11-13: a fresh `git clone` of the repo into an empty folder on the same Mac (same user account), following only this README. A second-account run with Wi-Fi off was not done; the 2026-11-14 run below stands in for it.

- 2026-11-14, commit 1aa697c, cloned from GitHub into an empty temp folder and served with the system `python3` (3.9.6) under `env -i` and `-I` (no user site packages, no venv, no `node_modules`). Playwright 1.65 headless Chromium, a new browser context per run with service workers blocked and the HTTP cache off, and every request to a host other than 127.0.0.1 aborted (WebSockets refused too). In three runs, core use made 20 requests, all to 127.0.0.1, and zero attempts to reach any other host; no HTTP errors and no uncaught page errors. Each run played the Asheboro story to 77 systems and 1,322,885 people (77 call-list rows), "Include emergency connections" to 2,319,049, and a search for Chemours to 452,109; a separate run dropped a pin on Gabriels Creek and got a fresh `call_list_river_seg` walk. The Ask panel's only network attempt is `api.anthropic.com`: refused, it showed "Could not reach api.anthropic.com: Failed to fetch" in 59 ms; left unanswered, it showed "The request to api.anthropic.com timed out after 120 s." at 120.1 s. Both are one line, never show the key, and leave the map and call list working. This is a proxy: it shares this Mac's OS and Python, and blocks the network in the browser rather than at the OS.

- `make demo` started with the system `python3` (3.9.6), no venv and no `node_modules`. In headless Chrome 157 with every request to a host other than 127.0.0.1 aborted, the page made 19 requests, all to 127.0.0.1, and none was blocked, so nothing tried to leave the machine. No console errors. The story played through: 51 intakes in the circle, 2 downstream, 2 of the 10 notice systems; the river walk to 10 of 10 systems; the counter ending on 77 systems and 1,322,885 people about 21 s after load, with the conservative 47 / 1,069,372 in the footnote. The ten rows matched the table above, including "no estimate, tidal" from km 327.6 and Bladen Bluffs "at least 188 hours." "Include emergency connections" gave 114 systems and 2,319,049 people. The Ask panel was present.
- Rebuild path: the first attempt built the venv with macOS's `python3` (3.9) and `npm test` failed in the Python parity test, so this README now names Python 3.10 or later. With a Python 3.12 venv: `npm test` 34 passed; `make data` fetched 53 MB in 105 s, and every raw file was byte-identical to the ones the committed store was built from; `.venv/bin/pytest -q` 33 passed; `make store` took 4 s and rewrote `web/data/*` and `agent/queries.json` byte for byte. `store/first-call.rl` comes out with different bytes on every build, but the same counts, and the tests pass against the rebuilt file. The `relate` CLI (1.0.1) was already installed on this machine, so the install line was not exercised.

## AI use

- **The agent** uses Anthropic's Claude. The in-page panel defaults to `claude-opus-5-5`; the MCP route uses whatever Claude model the judge's own client runs. Its instructions are `agent/prompt.md`.
- **The project was built with AI coding tools.** Eric set the direction and made the decisions. Claude Code (Anthropic) drafted the spec and plan in `docs/` for his approval, then wrote most of the code, tests and docs task by task. Each task was reviewed, also with Claude, before the next one started.

## Prior research

Short spikes explored Relate and the data before this repo existed, in earlier spike folders (not in this repo): `alibi`, `dirstore`, `firstcall`, `license`, `upstream` and `wasm`. The `firstcall` spike first checked that a river walk from Asheboro reproduces the notice's ten names. No code was copied from any of them; this repo was written fresh from November 12, 2026. The relate-wasm browser spike written for this repo is kept in `spike/` (docs/decisions/wasm.md). The spike's verified totals (spec section 3) were used as test expectations, and the store reproduces them.

## License

MIT (see `LICENSE`). Vendored libraries keep their own licenses, listed above.
