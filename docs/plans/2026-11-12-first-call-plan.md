# First Call Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship First Call: given a North Carolina outfall or dropped pin, list every drinking-water utility downstream in arrival order, then every utility that buys their water, from a committed Relate store that runs offline in a browser, with an agent that drafts a cited call sheet.

**Architecture:** A Python pipeline builds one Relate store from bulk public files (NHDPlus V2.1, ECHO, SDWA, NC intakes) and exports the query templates. A static web page loads Relate WASM, runs the hero path query, and draws the result on an offline map. The agent shares one set of query templates and one prompt across two surfaces: Relate's own MCP server for Claude Desktop, and an in-page Ask panel with a bring-your-own key.

**Tech Stack:** Python 3.12, `relate-db` 1.0.1 (import `relate`), pytest; `@relate/relate-wasm` 1.0.1 (browser and Node via `initSync`), plain ES modules with no build step, `node --test`; Relate CLI (`relate serve --mcp stdio`); Anthropic Messages API from the browser.

**Spec:** `docs/specs/2026-11-12-first-call-design.md` (originally `~/Desktop/Projects/relate-hackathon/specs/2026-11-12-first-call-design.md`). Read it before any task. Section numbers below (§) refer to it.

## Global Constraints

- Deadline Fri Dec 11 2026 6:00 PM PST. Freeze Dec 9. Milestones per spec §11.
- New project: all code written fresh in this repo after Nov 11 2026. Spike scripts in `~/Desktop/Projects/relate-hackathon/spike/` may be read for reference, never copied; list them as prior research in the README.
- No live API calls at runtime for the map app. Only the Ask panel calls the network (the model provider).
- Every number shown in the UI or the README is computed from the shipped store or quoted from a dated public source with its link.
- Wording: "the notice names ten," never "the state only called ten." Never call a facility "the source." Hours are labeled "at mean annual flow."
- Do not use the native Node binding `@relate/relate` (crashes on connect). Use Python, CLI, or WASM.
- License MIT. Public GitHub repo tagged `relate-hackathon`. Commits as `esbuilds` only after Eric confirms identity; no Claude co-author trailer. Ask Eric before creating the GitHub repo or pushing.
- macOS has no `timeout` command. Use request-level timeouts in code (30 s) and never leave background servers running after a task.
- Copy style: plain, no hype, no em dashes.

## Review Focus

1. A dropped pin far from any stream: the page says "No stream within 2 km of this point" and keeps the previous result; it never throws. (Test in Task 8.)
2. An outfall with no intake downstream (below every intake, or near the coast): the call list shows "No drinking-water intakes downstream of this point" instead of an empty table. (Test in Task 7.)
3. Sales cycles (Dunn and Harnett sell to each other; Holly Springs and Fuquay-Varina too): each utility appears once, no infinite walk. (Test in Task 6.)
4. A start point already in the tidal reach: every row shows "no estimate, tidal" and none shows hours. (Test in Task 6.)
5. Ask panel with a bad key or no network: the panel shows the provider's error in one line, the map and call list keep working, and the key never reaches `localStorage`. (Test in Task 10.)

---

## File Structure

```
first-call/
  README.md                 judge-facing setup, Relate usage, data sources, AI use, tested OS/date
  LICENSE                   MIT
  Makefile                  data, store, test, web, agent targets
  docs/specs/               design spec (copied in Task 1)
  docs/plans/               this plan (copied in Task 1)
  docs/decisions/           wasm.md (Task 1 outcome), segments.md (Task 3 outcome)
  pipeline/
    fetch.py                download and cache raw inputs into data/raw/ (gitignored)
    nhd.py                  NHDPlus reaches, topology, km, hours, tidal
    segments.py             merge reaches into segments
    intakes.py              NC intakes, PWSID cleanup, snap to comid
    sdwa.py                 utilities, population, BUYS_FROM edges
    permits.py              permits and outfalls with comid
    build_store.py          writes store/first-call.rl and web/data/*
    queries.py              query templates, exported to agent/queries.json
  tests/pipeline/           pytest
  store/first-call.rl       committed store
  web/
    index.html  app.js  map.js  db.js  calllist.js  snap.js
    agent/panel.js  agent/tools.js
    vendor/                 relate-wasm files, map library (vendored, no CDN)
    data/                   rivers.geojson, intakes.geojson, utilities.json (generated)
  tests/web/                node --test
  agent/
    prompt.md               shared system prompt
    queries.json            generated from pipeline/queries.py
    claude_desktop_config.json
```

---

### Task 1: Repo bootstrap and browser WASM spike (gating)

**Files:**
- Create: repo skeleton above (empty modules are fine), `LICENSE`, `.gitignore` (`data/raw/`, `store/*.work.rl`, `node_modules/`), `docs/specs/`, `docs/plans/`, `docs/decisions/wasm.md`, `web/spike-wasm.html`, `tests/web/wasm_smoke.test.mjs`

**Interfaces:**
- Produces: the decision in `docs/decisions/wasm.md`: either **OPEN_FILE** (WASM can open the `.rl` file bytes) or **LOAD_JSON** (page rebuilds an in-memory DB from `web/data/graph.json` at load). Tasks 6 and 7 follow this decision.

- [ ] **Step 1:** Ask Eric to confirm the repo path `~/Desktop/Projects/first-call`, git identity `esbuilds`, and that the GitHub repo is created later (Task 11). Then `git init` locally and copy the spec and this plan into `docs/`.
- [ ] **Step 2:** Write `tests/web/wasm_smoke.test.mjs`: loads `@relate/relate-wasm` in Node with `initSync({ module: bytes })`, creates `new RelateDb()`, runs a 300-node chain `(:Seg)-[:FLOWS_TO]->` and a quantified path query `((a:Seg)-[:FLOWS_TO]->(b:Seg)){1,300}`; asserts the path length is 299.
- [ ] **Step 3:** Run `node --test tests/web/wasm_smoke.test.mjs`. Expected: PASS (proves the query form and depth in WASM).
- [ ] **Step 4:** Build `web/spike-wasm.html` that does the same in a real browser served by `python3 -m http.server`, then tries to open a small `.rl` file's bytes. Record in `docs/decisions/wasm.md`: browser load time, query time, whether opening `.rl` bytes works (OPEN_FILE) or not (LOAD_JSON), and the max chain depth that runs without a stack error.
- [ ] **Step 5:** Pass bar: query under 1 s at depth 300 in Chrome. If it fails, write FALLBACK in `wasm.md`: the page talks to `relate serve` over the HTTP Query API, started by `make web`; every later task keeps the same `db.js` interface.
- [ ] **Step 6:** Commit.

### Task 2: NHDPlus reaches and topology

**Files:**
- Create: `pipeline/fetch.py`, `pipeline/nhd.py`, `tests/pipeline/test_nhd.py`

**Interfaces:**
- Produces: `fetch_flowlines(bbox: tuple[float,float,float,float]) -> Path` (cached GeoJSON), `load_reaches(path) -> dict[int, Reach]` where `Reach = {comid, gnis_name, length_km, hours, tidal: bool, lake: bool, geometry}`, `downstream_edges(reaches) -> list[tuple[int,int]]` built from FromNode/ToNode (never Hydroseq), divergences included.
- Source: Esri-hosted NHDPlus V2.1 flowlines layer 2, fields `COMID, GNIS_NAME, LENGTHKM, TOTMA, VA_MA, Tidal, FTYPE, FromNode, ToNode`. Hours = `TOTMA * 24`. `lake = FTYPE == "Lake/Pond"` (the service returns "Lake/Pond", not "LakePond"). Missing velocity: hours = None.
- Scope: every flowline in NC's bounding box plus downstream continuations to the coast or state line.

- [ ] **Step 1:** Write `test_asheboro_path_to_kings_bluff`: walking `downstream_edges` from comid 8869804 reaches the Kings Bluff intake comid with cumulative `length_km` 357.4 ± 1%.
- [ ] **Step 2:** Write `test_hours_sanford_fayetteville`: cumulative hours to Sanford's intake comid ≈ 110 ± 5%, to Fayetteville PWC's ≈ 157 ± 5%; `tidal` first true at km 329.7 ± 1%.
- [ ] **Step 3:** Run `pytest tests/pipeline/test_nhd.py -v`. Expected: FAIL.
- [ ] **Step 4:** Implement `fetch.py` (cached, 30 s timeouts, paged ArcGIS queries) and `nhd.py`. Intake comids for these tests come from Task 4; until then hardcode the three expected comids from the spike's `intake_hits.json` in the test as constants with a comment.
- [ ] **Step 5:** Run the tests. Expected: PASS.
- [ ] **Step 6:** Commit.

### Task 3: Segment merge (gating)

**Files:**
- Create: `pipeline/segments.py`, `tests/pipeline/test_segments.py`, `docs/decisions/segments.md`

**Interfaces:**
- Consumes: `load_reaches`, `downstream_edges` (Task 2).
- Produces: `merge_segments(reaches, edges, breakpoints: set[int]) -> tuple[dict[str, Seg], list[SegEdge]]` where `Seg = {id, name, comids: list[int], km_to_mouth}` and `SegEdge = {a, b, km, hours, tidal, pool, velocity_missing}`. A segment breaks at confluences, at every comid in `breakpoints` (outfalls, intakes, dams), and where `tidal` flips. `pool` is true for the edges below Huske Lock and Dam (km 267.6) and Lock and Dam 2 (km 303.4) per spec §6; dam comids come from a short hand-curated list in `segments.py` (NLDI ref_dams lists off-channel lagoons and misses Buckhorn Dam on this river; see "Travel time" in `~/Desktop/Projects/relate-hackathon/spike/firstcall/RESULT.md`).

- [ ] **Step 1:** Write `test_merge_preserves_asheboro_result`: the ordered intakes reached from the Asheboro outfall and their km match the reach-level walk from Task 2 within 1%, same order.
- [ ] **Step 2:** Write `test_merge_hop_count`: the longest Asheboro path is under 200 segment hops.
- [ ] **Step 3:** Run, see FAIL, implement, run, see PASS.
- [ ] **Step 4:** Record segment and edge counts for the Cape Fear basin and for all NC in `docs/decisions/segments.md`.
- [ ] **Step 5:** Commit.

### Task 4: Intakes, utilities, and the sales chain

**Files:**
- Create: `pipeline/intakes.py`, `pipeline/sdwa.py`, `tests/pipeline/test_intakes.py`, `tests/pipeline/test_sdwa.py`

**Interfaces:**
- Produces: `load_intakes(path) -> list[Intake]` with `Intake = {id, name, pwsid, lat, lon, availability}` (`PWS_ID` stripped of whitespace); `snap_intakes(intakes, reaches, tol_km=0.3) -> dict[str, int]` (intake id to comid); `load_utilities(pws_csv) -> dict[str, Utility]` with `Utility = {pwsid, name, population: int | None, active: bool}` (population 0 becomes None); `load_sales(fac_csv, utilities) -> list[Sale]` with `Sale = {buyer, seller, availability}` from rows with `FACILITY_TYPE_CODE == "CC"` and a `SELLER_PWSID`, buyer active.
- Sources: NC DEQ surface intake layer (185 features), SDWA `SDWA_PUB_WATER_SYSTEMS.csv` and `SDWA_FACILITIES.csv` (range-read NC rows from the ECHO zip).

- [ ] **Step 1:** Write `test_intake_count_and_ids`: 185 intakes, no PWSID with whitespace.
- [ ] **Step 2:** Write `test_asheboro_ten_snap`: the ten notice systems' intakes snap within 0.3 km; Ramseur's Sandy Creek Reservoir intake does NOT snap to a Deep River comid; Brunswick, CFPUA, and Pender share the Kings Bluff comid.
- [ ] **Step 3:** Write `test_sales_counts`: 864 distinct seller-to-buyer edges with an active community water system buyer; availability counts over all active buyers 452 P / 424 E / 3 S.
- [ ] **Step 4:** Write `test_bladen_population_not_reported`: Bladen Bluffs (NC5009012) has `population is None`.
- [ ] **Step 5:** Run, see FAIL, implement, run, see PASS.
- [ ] **Step 6:** Commit.

### Task 5: Permits and outfalls

**Files:**
- Create: `pipeline/permits.py`, `tests/pipeline/test_permits.py`

**Interfaces:**
- Produces: `load_outfalls(catchments_csv, icis_dir) -> list[Outfall]` with `Outfall = {id, npdes_id, name, comid, permit_type, stormwater: bool, lat, lon}` for NC.
- Source: ECHO `NPDES_CATCHMENTS.csv` (column `NHDPLUSID`) plus ICIS permit names and types. Stormwater and construction general permits get `stormwater = True` and are hidden from the default picker.

- [ ] **Step 1:** Write `test_asheboro_outfall_comid`: NC0026123 maps to comid 8869804. If `NHDPLUSID` is not an NHDPlus V2 COMID (the test fails on an ID-space mismatch, not a bad row), switch the NC mapping to NLDI's `npdes` source at build time, cache it in `data/raw/`, and note the switch in the README.
- [ ] **Step 2:** Write `test_stormwater_flag`: at least one NC general stormwater permit is flagged and excluded by `default_picker(outfalls)`.
- [ ] **Step 3:** Run, see FAIL, implement, run, see PASS.
- [ ] **Step 4:** Commit.

### Task 6: Build the store and the hero query

**Files:**
- Create: `pipeline/queries.py`, `pipeline/build_store.py`, `tests/pipeline/test_hero.py`, `Makefile` targets `data`, `store`, `test`
- Output (committed): `store/first-call.rl`, `web/data/rivers.geojson`, `web/data/intakes.geojson`, `web/data/utilities.json`, `agent/queries.json`, and `web/data/graph.json` only if Task 1 chose LOAD_JSON

**Interfaces:**
- Consumes: Tasks 2 to 5.
- Produces: graph model per spec §5 (labels `Facility, Permit, Outfall, Seg, Intake, Utility, Run`; relationships `HOLDS, HAS_OUTFALL, DISCHARGES_TO, FLOWS_TO, DRAWS_FROM, OPERATES, BUYS_FROM`). Indexes on `Outfall.id`, `Seg.id`, `Utility.pwsid`, full-text on `Outfall.name`, `Facility.name`, `Utility.name`.
- Produces: `QUERIES: dict[str, str]` in `queries.py` with keys `call_list_river`, `call_list_buyers`, `radius_contrast`, `reach_check`; `call_list(con, start_id: str, include_emergency: bool = False) -> CallList` where `CallList = {rows: list[Row], systems: int, people: int, people_conservative: int, empty_message: str | None}` (JS: `emptyMessage`; set to "No drinking-water intakes downstream of this point" when `rows` is empty) and `Row = {pwsid, name, kind: "intake"|"buyer", via: str | None, sales_deep: int, river_km: float, hours: float | None, clock: "ok"|"warning"|"refused", reason: str | None, people: int | None, path: list[str]}`.
- Rules (spec §6): one row per utility under its nearest seller; visited set for cycles; permanent links only unless `include_emergency`; `clock = "refused"` if any tidal edge, `"warning"` if any pool edge, else `"ok"`; `hours = None` when refused; `people_conservative` counts only buyers whose every permanent seller is a river system reached in this walk.

- [ ] **Step 1:** Write `test_asheboro_river_only`: river rows equal the ten notice systems (by PWSID, from spec §3) and their people sum to 806,849.
- [ ] **Step 2:** Write `test_asheboro_with_buyers`: `systems == 77`, `people == 1_322_885`, `people_conservative == 1_069_372` with 47 systems in that variant.
- [ ] **Step 3:** Write `test_emergency_toggle`: `include_emergency=True` gives 114 systems and 2,319,049 people.
- [ ] **Step 4:** Write `test_clock_rules`: Brunswick, CFPUA, Pender, International Paper are `refused` with `hours is None` and reason containing "tidal"; Bladen Bluffs is `warning`; Sanford is `ok`.
- [ ] **Step 5:** Write `test_cycles_listed_once`: Dunn and Harnett each appear exactly once; no PWSID appears twice in `rows`.
- [ ] **Step 6:** Write `test_tidal_start_all_refused` (Review Focus 4): from an outfall below km 329.7, every row is `refused`.
- [ ] **Step 7:** Write `test_no_path_to_raleigh`: Raleigh's PWSID is not in the Asheboro result.
- [ ] **Step 8:** Run, see FAIL, implement, run `make store && pytest tests/pipeline -v`, see PASS. If a total differs from the spike, find why before changing the test; the spike numbers are the contract unless a data error is shown, and any change is recorded in the README.
- [ ] **Step 9:** Commit including the store and generated data.

### Task 7: Web data layer and call list

**Files:**
- Create: `web/db.js`, `web/calllist.js`, `tests/web/calllist.test.mjs`, vendored `web/vendor/relate-wasm/`

**Interfaces:**
- Consumes: Task 1 decision, `agent/queries.json`, the store (or `graph.json`).
- Produces: `openDb(): Promise<Db>` with `db.query(cypher: string, params?: object): Promise<{rows: object[], ms: number}>`; `callList(db, startId, {includeEmergency=false} = {}): Promise<CallList>` returning the same shape as Task 6, using the same query text from `queries.json`.

- [ ] **Step 1:** Write `calllist.test.mjs` (Node, WASM via `initSync`): Asheboro gives 77 systems and 1,322,885 people; clock values match Task 6.
- [ ] **Step 2:** Write `test_no_intakes_downstream` (Review Focus 2): an outfall below every intake returns `rows.length === 0` and `emptyMessage === "No drinking-water intakes downstream of this point"`.
- [ ] **Step 3:** Run `node --test tests/web`, see FAIL, implement, see PASS.
- [ ] **Step 4:** Commit.

### Task 8: The page: map, Asheboro story, picker, pin

**Files:**
- Create: `web/index.html`, `web/app.js`, `web/map.js`, `web/snap.js`, `tests/web/snap.test.mjs`, Makefile target `web` (`python3 -m http.server -d web 8000`)

**Interfaces:**
- Consumes: `openDb`, `callList` (Task 7), `web/data/*.geojson`.
- Produces: `snapPin(lat, lon, segIndex, maxKm = 2) -> {segId} | {error: "No stream within 2 km of this point"}`.

Page behavior (spec §8, §10): loads with the Asheboro button selected; the radius contrast first (50-mile circle; counts of intakes inside, of those downstream, of the ten notice systems inside, all from a `radius_contrast` query); then the river lights downstream in order with a km counter and intakes turning on; then lines from intakes to buyers with a counter ending on the store's totals; refused clocks shown as "no estimate, tidal" and warnings as "at least N hours, lock pools"; a utility with `people` of None shows "not reported", never 0; the people counter has a footnote with the conservative figure; Cypher panel shows the exact query and `ms`; picker searches non-stormwater outfalls by name or permit ID; dropping a pin calls `snapPin`. No online tiles: rivers, NC outline, and points come from bundled GeoJSON. Every number links to its source (store query or dated release).

- [ ] **Step 1:** Write `snap.test.mjs`: a point on the Deep River snaps to its segment; a point in the Atlantic returns the error (Review Focus 1).
- [ ] **Step 2:** Run, see FAIL, implement `snap.js`, see PASS.
- [ ] **Step 3:** Build the page. Verify manually with the network off (Wi-Fi off, `make web`, open `localhost:8000`): Asheboro story plays end to end; totals match Task 6; picker and pin work; a bad pin shows the message and keeps the old result. Record the check (date, browser, OS) in `docs/decisions/wasm.md`.
- [ ] **Step 4:** Commit.

### Task 9: Agent shared layer and MCP surface

**Files:**
- Create: `agent/prompt.md`, `agent/claude_desktop_config.json`, `tests/agent/test_mcp.py`, Makefile target `agent`

**Interfaces:**
- Consumes: `agent/queries.json` (Task 6).
- Produces: the shared contract both surfaces follow. Tools (spec §7): `find_start(text)`, `downstream_call_list(start_id, include_emergency=false)`, `explain_path(utility_pwsid, start_id)`, stretch `what_if_intake_closed(pwsid)`. On the MCP surface these are named Cypher templates from `queries.json` that the model runs through Relate's built-in `read_cypher`; `prompt.md` lists them, the call-sheet format (breadcrumb, people, hours or refusal, drafted notice), the "no path" rule, the "not tap concentrations" rule, and that the human sends every notice.
- `make agent` copies `store/first-call.rl` to `store/first-call.work.rl` and the config points `relate serve -d store/first-call.work.rl --mcp stdio` at it, so writes never touch the shipped store. Saved runs: the prompt instructs one `CREATE (:Run {...})` per answer via `write_cypher` on the work copy.

- [ ] **Step 1:** Write `test_mcp_tools_and_hero`: start `relate serve --mcp stdio` on a work copy, `initialize`, `tools/list` contains `read_cypher`; calling `read_cypher` with the `call_list_river` template for Asheboro returns 10 rows; the process is closed at the end of the test.
- [ ] **Step 2:** Run, see FAIL, implement the config, prompt, and Makefile target, see PASS.
- [ ] **Step 3:** Manual check in Claude Desktop: "A spike at the Asheboro plant, who do I call?" returns the call sheet with breadcrumbs; "Will it reach Raleigh?" returns no path with the query; "Is my water safe?" returns the limits answer; a `Run` node exists in the work copy.
- [ ] **Step 4:** Commit.

### Task 10: In-page Ask panel (first cut if behind)

**Files:**
- Create: `web/agent/tools.js`, `web/agent/panel.js`, `tests/web/agent.test.mjs`

**Interfaces:**
- Consumes: `openDb`, `callList` (Task 7), `agent/prompt.md`, `agent/queries.json`.
- Produces: `runTool(db, name, args) -> Promise<object>` implementing the four tools with the same templates; `ask(question, {apiKey, model, fetchImpl = fetch}) -> Promise<{text, toolCalls, run}>` calling the Anthropic Messages API with header `anthropic-dangerous-direct-browser-access: true`, 30 s timeout, tool loop capped at 6 calls. Runs are kept in memory and listed in the panel.

- [ ] **Step 1:** Write `test_tool_dispatch`: a mocked model response requesting `downstream_call_list` for Asheboro makes `ask` call `runTool` and feed 77 systems back.
- [ ] **Step 2:** Write `test_bad_key` (Review Focus 5): a mocked 401 returns `{error}` with the provider message in one line; `callList` still works afterwards.
- [ ] **Step 3:** Write `test_key_not_persisted`: after `ask`, no `localStorage` or `sessionStorage` key contains the API key (use a stub storage).
- [ ] **Step 4:** Run, see FAIL, implement, see PASS.
- [ ] **Step 5:** Manual check with Eric's own key in the browser; then clear it.
- [ ] **Step 6:** Commit.

### Task 11: README, clean-machine test, publish

**Files:**
- Create: `README.md`; modify `Makefile` (`make demo` runs store check plus `web`)

- [ ] **Step 1:** Write the README per spec §9: what it does and why (the Asheboro story with the July 22 2026 release link), one-command setup, how Relate is used (store, quantified path pattern, full-text, WASM, MCP), data sources and licenses, the people-count caveat, AI use disclosure (agent model and AI coding tools), prior research note listing the spike folders, tested OS and date.
- [ ] **Step 2:** Clean-machine test: fresh clone into a temp folder on a second user account or VM, network off, follow the README only. Expected: Asheboro story plays and totals match. Record the result in the README.
- [ ] **Step 3:** Ask Eric to confirm: side-project IP terms, repo name, then create the public GitHub repo, add topic `relate-hackathon`, push.
- [ ] **Step 4:** Before recording, confirm three sales relationships against an outside source (utility or county pages): Harnett Regional to Holly Springs, Brunswick County to Oak Island, CFPUA to Wrightsville Beach. Note the sources in the README.
- [ ] **Step 5:** Video checklist for Eric (spec §10): numbers in the voiceover match `make store` output on recording day.
- [ ] **Step 6:** Commit.

---

## Stretch (only after Task 11 is green, before Dec 4)

- `what_if_intake_closed` tool (SDWIS marks emergency links, so it is buildable).
- Second basin: Ohio River for East Palestine, Kentucky intake layer, hand-placed Cincinnati pin labeled as such.
