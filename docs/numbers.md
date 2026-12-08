# The numbers, and where each one comes from

## What it does, and why

On July 22, 2026, NC DEQ announced that the City of Asheboro's wastewater treatment plant measured 2,010 parts per billion of 1,4-dioxane, a likely human carcinogen, on July 10, and that it had notified downstream water systems. DEQ's safe level for the discharge is 22 ppb as a monthly average (the release: "the average monthly concentration of 1,4-dioxane in the Asheboro discharge safe for downstream water supplies is 22 ppb or less"). The release names 10 systems, saying "including": Bladen Bluffs Water System, Brunswick County, Cape Fear Public Utility Authority, City of Dunn, Fayetteville PWC, Harnett Regional Water, International Paper Co., Pender County, Pilgrim's Pride Water System and City of Sanford.

Release: [DEQ notifies water systems of elevated 1,4-dioxane levels in Asheboro's wastewater](https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater) (NC DEQ, July 22, 2026).

The notice named 10. The release says "including," so DEQ may have called others. Working out that list today is a manual job, and it can come too late: in 2019, after an industry that Greensboro and DEQ would not name released 1,4-dioxane into the Cape Fear basin, downstream officials said they were "never notified of the release before it reached their intake sites" ([NC Health News, October 14, 2019](https://www.northcarolinahealthnews.org/2019/10/14/deq-greensboro-wont-id-industry-contaminated-downstream-drinking-water-with-14-dioxane/)). First Call builds the list in seconds. Lab time and the decision to disclose stay the same.

First Call builds the list as a graph walk: start at the permitted outfall, follow the river network downstream to every drinking-water intake below it, then leave the river and follow the pipe to every utility that buys water from those intakes, up to three sales deep. Each row has river km, hours of travel at mean annual flow, and people served.

From the Asheboro outfall the river walk returns the same ten systems the notice names, none missing and none added. The sales chain adds 67 more systems, with 516,036 people served, that a river walk alone does not return.

Across the whole basin, 21 distinct call lists cover every reach with a water system downstream: a coordinator could print 21 sheets ahead of time. The page colors the river by which list each reach leads to.

First Call answers "who is downstream of this outfall." It does not say who caused anything, and it says nothing about concentrations at anyone's tap.

An outside check on the river walk, from another state: replayed on the 2014 Elk River spill (Kentucky side only; Ohio, West Virginia and Indiana publish no intake points), the same kind of Relate walk puts Louisville Water's intake at river km 626.7. USGS measured the chemical at Louisville about 630 km downriver. The mean-flow clock is slower than that river was in January high water. Details and limits are in docs/decisions/replays.md; `make replay` runs it from cached public data.

Each buyer row also says what it rests on. One statement, `rests_on`, collects every sales chain that puts a row on the list and keeps the sale records present in all of them. 63 of Asheboro's 67 buyer rows rest on a sale record nothing else backs up; 4 are reached by chains that share no sale. One sale record in SDWIS, Johnston Co-West buys water from Harnett Regional Water, brings 16 systems and 167,268 people onto this list, although Johnston Co-West also holds its own Neuse River intake. "Without this sale" beside any sale in a row's path reruns the list with `call_list_cut`, which skips that one record: 77 systems and 1,322,885 people become 61 and 1,155,617, the 16 rows go grey, and nothing in the store is written. `?start=NC0026123001&cut=NC0351070>NC0343045` opens the page that way. Tests: tests/pipeline/test_rests_on.py (equal to 72 reruns of the call list, each with one sale left out) and tests/pipeline/test_strike.py.

**Notice chain** draws the same list as a tree. One statement, `TREE_EDGES` (`web/tree.js`, loaded when the section opens), reads the sale records between systems on the list: 72 for Asheboro, permanent connections only unless emergency links are on. The page hangs each buyer under the first of its sellers, in call-list order, that is one sale shallower. The roots are the 10 river systems, the same 10 the DEQ notice names; the other 67 sit one, two and three sales deep (40, 25 and 2). The other 5 records show as "also buys from"; Johnston Co-West and Smithfield sell to each other. Each river system shows the people in its branch: Harnett Regional Water and its 38 buyers come to 534,227. A buyer with two sellers on the list could hang under either, so the tree is one way to draw the same records. The section quotes 40 CFR 141.201(c)(1) (eCFR, current as of 11/30/2026): sellers "are required to give public notice to the owner or operator of the consecutive system; the consecutive system is responsible for providing public notice to the persons it serves." That is the channel the federal public-notice rule sets for violations and the other situations it lists. The page does not say it applied to DEQ's July notice. With a sale struck, the tree is the struck list (61 systems and 53 records without Johnston Co-West's purchase from Harnett Regional). In storm mode it is the storm list, and printed it takes a page of its own. Tests: `tests/web/tree.test.mjs` (each buyer's seller equals `call_list_one`'s; every edge is a permanent `BUYS_FROM` record in `graph.json`; six outfalls, a pin, a storm and a struck list) and `tools/check_tree.py`.

## The numbers, and where each one comes from

Every system count, people count, km and hour below is computed from the committed store (`store/first-call.rl`); the notice figures are quoted from the dated DEQ release. The tests named here check them, so `.venv/bin/pytest -q` and `npm test` fail if the store stops reproducing them. How tightly: system and people counts, buyers by depth, and which ten systems the river walk returns are exact. The tidal start, km 327.6, is checked to 0.05 km. River km and hours are checked against the spike's figures, not to the decimal shown: km to within 1% for Sanford, Fayetteville PWC, the Kings Bluff intake and International Paper, and hours to within 3% for Sanford and Fayetteville PWC (Sanford's 110 h is checked exactly in `npm test`). The other km and hours in the river table are what the store returns, and are not pinned by a test.

| From the Asheboro outfall (NC0026123001) | Systems | People | Query | Test |
|---|---|---|---|---|
| River walk only | 10 | 806,849 | `call_list_one`, river rows (`kind` is `intake`) | `test_asheboro_river_only` (tests/pipeline/test_hero.py) |
| Plus permanent buyers, up to 3 sales deep (the headline) | 77 | 1,322,885 | `call_list_one`, one statement (the page's call list) | `test_call_list_one_counts_the_77` (tests/pipeline/test_hero.py); JS: "callListOne matches callList in full" (tests/web/calllist.test.mjs) |
| Conservative | 47 | 1,069,372 | `call_list_one`, the `conservative` column | `test_call_list_one_counts_the_77` |
| Emergency links followed too (not the default; shown to explain the filter) | 114 | 2,319,049 | `call_list_one`, `include_emergency: true` | `test_call_list_one_counts_the_77` (114 systems); `test_emergency_toggle` (2,319,049, on the stitched walk that `call_list_one` matches); JS: "emergency toggle: 114 systems..." |

The 77 break down as the 10 river systems, 40 buyers one sale deep, 25 two deep and 2 three deep (`test_asheboro_with_buyers`).

### Starts

The page's preset starts. The two November starts come from inside the contest window. Each is a pin that snaps to the nearest NHDPlus reach, and the list is where that reach's water goes; it is not a finding that anyone downstream was affected. Counts are permanent sales only, pinned in `tests/web/pages.test.mjs` ("the README's deep links").

| Start | What happened | Source | Snaps to | Systems, people served |
|---|---|---|---|---|
| [Asheboro, July 2026](https://esbuilds.github.io/first-call/?start=NC0026123001) | 2,010 ppb 1,4-dioxane measured at the Asheboro WWTP outfall, July 10, 2026 | [NC DEQ release, July 22, 2026](https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater) | outfall NC0026123001 (a permitted outfall) | 77, 1,322,885 |
| [Greensboro, Nov 2026](https://esbuilds.github.io/first-call/?start=pin:36.08587,-79.79704) | About 205 gallons of diesel into North Buffalo Creek, Monday, Nov 16, 2026 | [WXII, Nov 17, 2026](https://www.wxii12.com/article/greensboro-buffalo-creek-diesel-spill-fisher-park-roads-closed/74456215) | reach 8890656, North Buffalo Creek | 78, 1,330,651 |
| [Coats, Nov 2026](https://esbuilds.github.io/first-call/?start=pin:35.40662,-78.68063) | Reported overflow (DEQ incident 202601886): a sanitary sewer overflow from Harnett County's collection system at 455 Fleming Road, Coats. About 900 gallons on Sunday, Nov 22, 2026, about 500 of them to Thorntons Creek; reported Nov 23. Modeled route from the nearest reach. | [NC DEQ incident record 202601886](https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/survey123_1766d0b5d5294b05a27751560c1f1f97_results/FeatureServer/0/query?where=objectid%3D3365&outFields=incident_number,program,county,municipality,waterbody,volume,volume_waterbody,start_date,report_date,latitude,longitude&returnGeometry=false&f=json) (Survey123 FeatureServer, objectid 3365; read 2026-11-26) | reach 8845551, unnamed, which runs to Thorntons Creek and the Cape Fear; Dunn's intake is first | 33, 804,864 |

The Coats pin is the record's point (35.406621, -78.680628) rounded to the five decimals a `?start=pin:` link carries, under a metre away. It is a reported incident, not a permitted outfall, and the route is modeled from the nearest reach. Its list matches the Lillington pin's (33 systems), because both enter the Cape Fear between Harnett Regional Water's intake and Dunn's. With Harnett's purchase from Dunn counted as permanent, as Harnett's 2025 plan lists it (see ["Against the 2025 local water supply plans"](sources.md#against-the-2025-local-water-supply-plans)), the Coats list would be 68 systems and 1,261,453 people served; the store follows SDWIS, which marks that link emergency. Ticking "Include emergency connections" is a different thing: it follows every emergency and seasonal link, Harnett's purchase from Dunn among them, and the Coats list grows to 94 systems and 1,781,440 people served (checked in the page on 2026-11-26).

Other numbers the page shows, each from the committed store or a dated release:

| Number | Value | Query or source | Test |
|---|---|---|---|
| Sanford's what-if: buyers left with no other permanent seller if Sanford's intake closed | 4 buyers, 9,026 people, all one sale from Sanford | `stranded_buyers` with `closed` set to Sanford (NC0353010) and `use_flags` false; the page's what-if runs the same template with the tab's flags | `test_stranded_buyers_of_sanford_are_the_direct_four` (tests/pipeline/test_hero.py) |
| Upstream of Oak Island (NC0410020): permitted outfalls above its water, which it buys from Brunswick County | 609 outfalls, 46 major; the nearest 7.8 river km above Brunswick County's intake; Asheboro's outfall among them | `upstream_count` gives the two counts the moment a row's path opens (about 25 ms: it binds no path); `upstream_of` with `pwsid` NC0410020 draws them on the page's "What's upstream of this tap?" (about 1.1 s). Placed outfalls that are not stormwater-only. Each outfall's km equals the km on its own `call_list_one` for Oak Island. Raleigh returns none: its source is outside this basin's graph. | `test_upstream_of_oak_island_numbers` and `test_upstream_of_oak_island_is_the_call_list_flipped` (symmetry over all 759 placed outfalls; tests/pipeline/test_hero.py); `test_upstream_count_is_upstream_of_without_paths` (all 700 utilities, both toggles); JS: "upstreamOf: Oak Island has 609 permitted outfalls upstream..." and "upstreamCount: Oak Island 609 outfalls, 46 major..." (tests/web/calllist.test.mjs) |
| Trace it back from Oak Island's tap (NC0410020) | 609 to 2 permitted outfalls on one reach (Hasketts Creek: NC0026123001 and NCL026123) in 9 samples; every one of the 610 outfalls above Lock 1, taken as the hidden answer, ends on its own reach in 6 to 14 samples (median 9). Lock 1 is the lowest intake reach on the river, Riegelwood's, so its 610 are Oak Island's 609 plus NC0043796001, which enters below Oak Island's intake reach (the same one outfall as in "The two 609s are one set" below). A permit is not a finding. | `trace_next`, `trace_candidates`, `trace_down` | `test_asheboro_in_nine_samples`, `test_every_source_ends_on_its_own_reach` (tests/pipeline/test_trace.py); JS: "traceStep from Oak Island's tap" (tests/web/calllist.test.mjs) |
| Basin sweep: the call list from every placed outfall that is not stormwater-only | 759 outfalls swept; 610 reach a drinking-water intake; 609 of those also reach systems that buy from a river system, a median of 68 each. The one that reaches an intake and no buyer is NC0043796001, which reaches only Riegelwood's mill intake. | `sweep_all`, one statement over all 759 outfalls: `pipeline/sweep.py` writes `web/data/sweep.json` with it (`make store`; `python -m pipeline.sweep --check` reruns `call_list_one` 759 times and compares), the page states the sentence from that file, and "Run it in this tab" runs `sweep_all` in relate-wasm (about 0.6 s, down from about 23 s for 759 separate statements) and compares every outfall with the file. Permanent sales only. | `test_shipped_sweep_matches_a_rebuild_from_the_store`, `test_sweep_numbers`, `test_sweep_all_equals_the_call_list_one_loop_row_for_row` (tests/pipeline/test_sweep.py); `test_oracle_agrees_with_the_cypher_sweep_on_every_outfall` (a plain-Python walk, tests/pipeline/test_oracle.py); JS: "sweepRow in relate-wasm matches web/data/sweep.json..." (tests/web/calllist.test.mjs) |
| Storm mode over the upper basin, `?start=box:35.5,-80.3,36.4,-78.8` | 29 major outfalls as starting points; 94 systems, 2,129,292 people; Sanford first at 7.8 river km, from Cape Fear Steam Electric's outfall, reached from 23 of the 29. Over all 63 major outfalls, Sanford is still first at 7.8 km, reached from 24. | `call_list_many` with `ids` the major outfalls in the box: each system at the river km of its nearest starting point, with the count of starting points that reach it; buyers as in `call_list_one`. A what-if over the graph: no event is modeled. With one id it returns `call_list_one`'s rows. | `test_call_list_many_with_one_source_is_call_list_one` and `test_call_list_many_keeps_the_nearest_source_per_system` (tests/pipeline/test_hero.py); JS: "the README's storm link..." and "storm mode over every major outfall..." (tests/web/calllist.test.mjs) |
| Call-list zones: river reaches grouped by the call list downstream of them | 21 distinct call lists; 4,045 of 6,521 segments have a system downstream; Asheboro's list (77 systems, 1,322,885 people) is the list for 757 of them and 47 outfalls | `call_zones` (permanent sales); `pipeline/sweep.py` writes `web/data/zones.json` and the page's "Color the river by call list" draws it. Each placed outfall's zone holds exactly the pwsids its `call_list_one` returns. | `tests/pipeline/test_zones.py` (the set-equality gate over all 610 outfalls that reach an intake, and the pins); tests/web/zones.test.mjs |
| Louisville Water's intake, river km on the 2014 Elk River replay | 626.7 km | `pipeline/replay.py`, the walk in an in-memory Relate store (`make replay`). Kentucky side only; Ohio, West Virginia and Indiana publish no intake points. Distance only: no system or people counts for Kentucky. | `test_louisville_water_is_at_river_km_626_7` (tests/pipeline/test_replay.py) |
| Flow clock, Asheboro to Sanford's intake | 110 h at mean annual flow; 285 h (11.9 days) at the flows USGS recorded from July 10, 2026; 241 h if November 24's flow holds | `clock_at` with `date`: each segment's mean-flow hours times a Jobson (1996) factor for its gauge's flow that day, stepped day by day (docs/decisions/flowclock.md) | `test_sanford_at_july_flows` and `test_clock_at_matches_the_call_list_and_a_python_oracle` (tests/pipeline/test_flow.py); JS: "clockAt: Asheboro..." (tests/web/calllist.test.mjs) |
| Flow clock on the 2014 Elk River replay, Louisville | 8.1 days at the January 2014 flows, against USGS's first detection about day 8; 10.6 days at mean flow | `clock_at_seg` in the replay's in-memory Relate store, with the Kanawha at Charleston, Ohio at Greenup Dam and Ohio at Louisville gauges | `test_elk_river_gate_louisville_near_usgs_day_8` (tests/pipeline/test_flow.py) |
| Nodes and relationships in the store | 12,874 and 19,046 | `counts` in `web/data/graph.json`, written by `build_store` from the store | `test_counts_in_graph_json_match_the_store` (tests/pipeline/test_build_store.py) |

What the variants mean:

- **Headline (77 / 1,322,885).** Every active system that buys water from a river system over a permanent (`P`) link in SDWIS, up to three sales deep. A buyer reachable through several sellers is listed once, under the nearest seller.
- **Conservative (47 / 1,069,372).** The ten river systems plus the 37 direct buyers whose permanent sellers are all river systems from this walk (262,523 people). It drops buyers two or three sales deep, and direct buyers that also buy from a system outside this walk. Defined in docs/decisions/numbers.md.
- **Emergency (114 / 2,319,049).** Following SDWIS emergency (`E`) links as well. This is wrong for a call list: an emergency interconnect is normally closed, so those systems are not drinking this water on an ordinary day. Following them adds 37 systems, among them the City of Durham and Orange Water and Sewer Authority (`call_list_one` with `include_emergency`).

The river rows (from `call_list_one`, which matches the stitched `call_list` row for row; checked by `test_asheboro_river_only` and `test_clock_rules`):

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

**The two 609s are one set.** The basin sweep's "609 of those also reach systems that buy" and the 609 permitted outfalls upstream of Oak Island (`upstream_count`, 46 major) are the same 609 outfall IDs, and `upstream_of` for CFPUA (NC0465010) returns that set too. All but one of the 610 outfalls that reach an intake reach the river reach Brunswick County, CFPUA and Pender County share at river km 357.7, and those systems sell water, so each of the 609 has buyers. The exception, NC0043796001, enters below that reach and reaches only Riegelwood's mill intake. Test: `test_basin_609_and_upstream_609_are_the_same_outfalls` (tests/pipeline/test_audit.py), which compares the IDs, not the counts.

### Other graphs

The any-graph page's numbers ([the page in detail](page.md#the-any-graph-page)). `tools/check_anygraph.py` recomputes every number on that page from the bundle; the rows below are also pinned by tests.

| Number | Value | Query or source | Test |
|---|---|---|---|
| Asheboro through the engine and the NC profile | 77 systems, 10 named; 61 without one sale record; Supporting records 143 (66 river links, 10 intakes, 67 sale records), 106 alone | `reach`, `removeOne`, `supportingRecords` in `web/engine.js` | tests/web/engine.test.mjs: "Asheboro from the NC profile: 77 systems, 10 named...", "removeOne: Asheboro without one sale keeps 61", "supportingRecords: Asheboro rests on 143 records..." |
| Relate's Cargo workspace at cfb62150 | 43 crates; 1 declares rustls 0.23.45, 9 more reach it through their dependencies, 12 more only through their own tests; 22 crates on 26 rows, since a crate and its test build are listed apart; relate-wasm not reached | `tools/examples/software/build_relate_cargo.py`; the page's walk | `test_headline_counts`, `test_relate_wasm_is_not_reached` (tests/examples/test_software_relate.py); JS: "Relate: 1 declares rustls..." (tests/examples/test_software_engine.test.mjs) |
| Relate's past records | 58 lockfile snapshots; 26 rows at cfb62150, none from the fix on | `pastRecords` in `web/engine.js` | "pastRecords on Relate Cargo..." (tests/web/engine-cargo.test.mjs) |
| Neo4j's npm packages before Sep 8, 2025 | 18 releases named (OSV MAL-2025-46966 to MAL-2025-46983); 16 of 40 packages had a version range that admitted a compromised release, 4 directly, 2 at two hops, 10 at three | `tools/examples/software/build_neo4j_npm.py` | `test_kill_numbers`, `test_headline_counts` (tests/examples/test_software_npm.py); JS: "npm: 16 of 40 Neo4j packages..." (tests/examples/test_software_engine.test.mjs) |
| FDA predicate lineage, per recall: clearances named, later clearances citing them, applicants, direct | Draeger 2008: 2, 15, 6, 6. AVEA: 3, 37, 17, 3. LTV: 5, 23, 7, 5. 81 citations, each read by hand and quoted | `tools/examples/fda/build_fda.py`, `tools/examples/fda/checked.json` | `test_n_and_m_match_the_hand_read_numbers`, `test_every_citation_was_read_and_quoted` (tests/examples/test_fda.py) |
| Copy-in from Neo4j with the NC profile | 8,964 nodes and 9,935 relationships; 77; Supporting records 143 | `copyIn` in `web/remote.js`, then the tab | "copyIn from Neo4j, then openDb and supportingRecords in the tab: 143" (tests/web/remote.test.mjs, needs `FIRST_CALL_NEO4J_ENV`); `tools/check_anygraph.py` with the same env |

### Reading the numbers honestly

- **People are not "people drinking Cape Fear water."** 516,036 is people served by systems that buy from a river system. Some buyers also have their own intakes, wells or other sellers, so not all of their water comes from this river. Oak Island, for example, gets a blend of Brunswick County's Cape Fear River plant and its groundwater plant (see [the outside checks](sources.md#sales-links-checked-against-outside-sources)). That is why the page shows the conservative 47 / 1,069,372 next to the headline.
- **One population source.** Every population figure is SDWIS's, on every screen. EPA's service-area layer gives different numbers (the design spike on 2026-11-12 found CFPUA at 181,242 there against 212,227 in SDWIS), so it is not used for counts.
- **Bladen Bluffs reports 0 people in SDWIS.** The page shows "not reported," never "0 people," and the system still counts as one of the ten.
- **International Paper's intake is listed under its SDWIS name,** Global Cellulose Fiber-Riegelwood (PWSID NC0424820), with a note that the notice calls it International Paper Co.
- **Hours are at mean annual flow** (NHDPlus V2.1 `TOTMA`) unless "Hours at" picks a flow. Summer low flow is slower: on July 10, 2026 the Deep River at Moncure ran at about a fifth of its long-term mean, and the flow clock puts Sanford at 285 h, not 110. The flow clock is an estimate of the peak's arrival from a published regression, not a forecast; see docs/decisions/flowclock.md for its limits. A few small lake reaches above every intake (4.9 km in all) have no velocity in NHDPlus and are skipped in the hours sum, so hours are a slight underestimate.
- **The live choice under "Hours at" reads two public sources when it is picked, and only then.** Day 0 at each of the 11 gauges is the mean of the last 24 hours of USGS instantaneous discharge (provisional). The days after follow the National Weather Service forecast from `api.water.noaa.gov/nwps/v1`, applied as a change from the NWS's own latest flow at that gauge, because on 2026-11-25 the two agencies' flows at Lillington were 272 and 127 cfs at the same moment. Haw River near Moncure and Deep River at Ramseur have no NWS flow, so they hold today's flow; so does any gauge with no forecast that day, and every gauge after its last forecast day. The days go into the tab's graph as `Reading` nodes from today and run through the same `clock_at` statement; picking another choice removes them. The line under the selector says when the forecast was issued and how many gauges had one. It is an estimate at a flow forecast, not a forecast of when anything arrives. `tests/web/nwps.test.mjs` holds the JavaScript factor to the Python one on all 1,012 stored readings and runs the whole path on responses saved on 2026-11-25; `make tour` runs it in the browser with those responses and with USGS answering 503.
- **The gauges are on the map while a flow is picked:** 11 triangles, filled where the shown list's clock crosses that gauge's reaches, each with that day's flow as a share of its long-term mean.
- **Lakes and reservoirs get a warning.** Lake reaches with no NHDPlus velocity count no time at all, so when a path has more than 5 km of them (`MISSING_KM_WARN` in `pipeline/queries.py`), the row reads "at least N hours at mean annual flow; X km of lake or reservoir have no NHDPlus velocity". From South Durham WRF, for example, Sanford is 52.4 km away and 29.3 km of that is New Hope Creek, Jordan Lake and Haw River reaches with no velocity, so it reads "at least 19 hours" (`test_reservoir_path_gets_a_warning`). Asheboro's 4.9 km stays under the threshold, so its rows keep the clocks in the table above (the tidal rows also cross lake and tidal reaches with no velocity, but the tide comes first and they get no estimate). A path past a lock pool with more than 5 km of lake gives both reasons, joined by ", and ". Across the 1,557 outfalls in the store, 3,728 river rows (from 726 outfalls) carry the lake warning.
- **Tidal water gets no clock.** NHDPlus flags the lower Cape Fear as tidal from **km 327.6** on the store's route from Asheboro. (The design spec said 329.7, measured on the USGS NLDI mainstem during an earlier spike; the number on screen is the store's.) Any row whose path crosses a tidal reach shows "no estimate, tidal" and no number, because NHDPlus has no travel time there. That covers the Kings Bluff intake (Brunswick County, CFPUA, Pender County) and Global Cellulose Fiber-Riegelwood.
- **Lock pools get a warning.** Bladen Bluffs is below William O. Huske Lock and Dam, and NHDPlus velocity ignores the pool, so the row says "at least 188 h" with a lock pools tag, and its tooltip gives the full reason ("at least 188 hours at mean annual flow; lock pools slow the river and NHDPlus velocity ignores them").
- **The route is the fewest-hop route, not quite the shortest in km.** The basin's lower reaches are braided: from Asheboro there are more than two billion distinct downstream paths, so enumerating them all never finishes, and Relate has no weighted shortest path. The walk uses `ALL SHORTEST` (fewest segment hops) and keeps the one with the least km among those. For the ten Asheboro rows that route is 0.25 to 0.26 km (about 0.3 km) longer than the true least-km route (docs/decisions/numbers.md). Across all 1,557 outfalls in the store the worst case is 1.345 km (permit NCG550123 and 19 other outfalls tie at that figure). In the same comparison against a least-km walk, every river row got the same clock (tidal, lock pool and the lake warning), so no clock changes. That comparison is now in the test suite, run from `graph.json` with no engine, along with a check that no intake is more than 75 hops from anywhere, well inside the statements' 200-hop bound (tests/pipeline/test_route_honesty.py).
- **Three sales deep is measured.** `call_list_one` follows sales chains up to three links, `(u)<-[:BUYS_FROM]-{0,3}(b:Utility)`, and `$max_sales` caps that from 0 (the page's "River only") to 3. Past 3 the statement can't go, so `tools/sales_depth.py` runs a copy with only that bound raised to `{0,5}`, from Asheboro's outfall, at each depth. Depth 3 is the default because 4 and 5 add nothing for Asheboro: the list stays at 77 systems and 1,322,885 people served (summed population served, as reported by each system in SDWIS). That is measured for Asheboro's start only. Every row is pinned in tests/pipeline/test_sales_depth.py.

| Sales depth | Systems | People served |
|---|---|---|
| 0 (river only) | 10 | 806,849 |
| 1 | 50 | 1,216,155 |
| 2 | 75 | 1,322,339 |
| 3 (the default) | 77 | 1,322,885 |
| 4 | 77 | 1,322,885 |
| 5 | 77 | 1,322,885 |

**Some pairs of systems are recorded buying from each other.** In SDWIS, 162 pairs of systems in the store have a sale recorded in both directions, 6 of them permanent both ways. A sales chain can then pass through the same system twice: from Sanford there are 41 chains of one to three sales under the default path mode, which never repeats a sale, and 35 with `ACYCLIC`, which never repeats a system. The call list is the same either way, because `call_list_one` keeps one chain per buyer. With `ACYCLIC` on its sales chain, it returns the same 77 rows from Asheboro, byte for byte (checked 2026-11-28). The same statement runs in the Cypher drawer's Edit tab:

```sh
relate -d store/first-call.rl --read-only --mode jsonl -c "MATCH (a:Utility)-[x:BUYS_FROM]->(b:Utility)-[y:BUYS_FROM]->(a) WHERE a.pwsid < b.pwsid RETURN count(*) AS pairs, sum(CASE WHEN x.availability = 'P' AND y.availability = 'P' THEN 1 ELSE 0 END) AS both_permanent"
```

```text
{"pairs":162,"both_permanent":6}
```

### What each row may claim

These wordings hold on the page, on the call sheet and in the agent's answers.

| Field | May say | May not say |
|---|---|---|
| River row | The system draws from a river reach below the outfall, at this river km. | That its water came from this outfall. |
| Buyer row | The system buys water from the seller shown, over a permanent (`P`) SDWIS link, and that seller draws from the river below the outfall. | That all of its water comes from this river. It may have wells or other sellers. |
| Hours | The mean-annual-flow travel time when there is a number. "At least N hours" for lock pools or lake reaches. "No estimate, tidal" where the river is tidal. | A real travel time or a forecast. Summer low flow is slower. |
| People | People served by this system, from SDWIS. "Not reported" when SDWIS has no figure. | "People drinking Cape Fear water," or anyone's exposure. |
| Phone | The SDWIS administrative contact for that system. Several systems often share one number. | A duty line, an emergency number or a 24-hour line. |
| What-if (intake closed) | Buyers with no other permanent seller in SDWIS. The tab only; nothing outside it changes. | That those buyers have no water, or that their water is unsafe. |

### Scope

This build covers the **whole Cape Fear River basin**, from the upper Haw River at Greensboro and Burlington to the river mouth. `make store` fetches NHDPlus inside a bounding box (-80.1, 33.7, -77.4, 36.4, `BBOX` in `pipeline/build_store.py`, imported by the tests), then keeps only the reaches that drain to the Cape Fear outlet: 14,854 of the box's 45,205. The basin spans -80.065 to -77.496 and 34.208 to 36.349, so the box contains it, and the same filter run over the all-NC flowlines gives the identical 14,854 reaches. The Neuse, Tar, Lumber and Pee Dee reaches inside the box are left out of the store, the map and the pin snap. Nine places where an NHDPlus flowline stops 0.8 to 1.8 m short of the reach it flows into are joined first (`bridge_gaps` in `pipeline/nhd.py`), so Northeast Creek, Barbecue Creek and Stony Creek stay connected to the Cape Fear.

The store holds 1,557 outfalls, 185 NC surface-water intakes (31 of them snapped to a Cape Fear basin reach) and 700 utilities. Lake and reservoir intakes snap within 1.0 km of a river line (rivers 0.3 km); intakes the rule places wrongly are placed by hand with a written reason in `pipeline/intakes.py`. Every one of the 1,557 outfalls USGS NLDI lists upstream of the Cape Fear outlet (884 distinct reaches) sits on a basin reach, so none is left out; 330 of them are north of 36.0° N (upper Haw River, Greensboro and Burlington), which an earlier build with the box ending at 36.0° N could not reach. An outfall or pin in another basin is not in the store, and the page will not find it: a pin on the Tar River near Rocky Mount (35.95, -77.80) gets "No stream within 2 km of this point" (tests/web/snap.test.mjs). This build does not cover the rest of the state. Ask "will it reach Raleigh?" and the answer is no path (`test_no_path_to_raleigh`). Raleigh draws from the Neuse basin, so its intakes are in the store but snapped to no reach, and no FLOWS_TO path can reach them.

**Find by town (the starting-point picker).** A typed town matches a permit's town: ICIS `CITY` from EPA ECHO's ICIS-NPDES download (`ICIS_FACILITIES.csv` in `npdes_downloads.zip`, fetched 2026-11-13 by `pipeline/fetch.py`), written to `web/data/towns.json` by `tools/towns.py` for 712 of the picker's 724 permits. So "sanford" offers BIG BUFFALO WWTP and "burlington wwtp" offers EASTSIDE and SOUTHSIDE WWTP. The town only widens what a name matches; every result is a row of the graph's `outfall_picker` statement (tests/web/find.test.mjs).

Snapped intakes whose reach name does not match their source name are listed for a check by hand in [docs/decisions/intake-review.md](decisions/intake-review.md), which `make store` regenerates (13 of the 27 today, among them Randleman Lake on the Deep River and University Lake on Morgan Creek).

## Five DEQ notices, replayed

Five DEQ press releases about a discharge into the basin name some of the downstream water systems that were notified. Each was replayed from its outfall: the walk takes only the outfall id, so the printed names can't shape the list. Every named system is on First Call's list, and every one is a river intake. Pages fetched and quotes checked on 2026-11-25.

| Release | Start (outfall) | Named | On the list | River intakes on the list not named in the release |
|---|---|---|---|---|
| [Asheboro, Jul 22, 2026](https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater): "including Bladen Bluffs Water System, Brunswick County, ..." | Asheboro WWTP (NC0026123001) | 10 | 10, all river intakes | none |
| [Asheboro, Feb 7, 2025](https://www.deq.nc.gov/news/press-releases/2025/02/07/ncdeq-division-water-resources-identifies-elevated-14-dioxane-levels-asheboro-wwtps-wastewater): "Entities notified include the City of Sanford, ..." | Asheboro WWTP (NC0026123001) | 8 | 8, all river intakes | Brunswick County, City of Dunn |
| [Asheboro, May 8, 2025](https://www.deq.nc.gov/news/press-releases/2025/05/08/asheboro-wwtp-reports-elevated-14-dioxane-levels-ncdeq-division-water-resources): "Utilities notified included the City of Sanford, ..." | Asheboro WWTP (NC0026123001) | 4 | 4, all river intakes | 6 |
| [Greensboro, Jul 1, 2021](https://www.deq.nc.gov/news/press-releases/2021/07/01/greensboro-reports-elevated-level-14-dioxane-discharge-potential-impact-downstream-water-systems): "including Pittsboro and Fayetteville, have been notified" | T.Z. Osborne WWTP (NC0047384001) | 2 | 2, both river intakes | 8 |
| [Burlington, Jan 25, 2024](https://www.deq.nc.gov/news/press-releases/2024/01/25/burlington-reports-14-dioxane-discharge-wastewater): "including in the Town of Pittsboro" | South Burlington WWTP (NC0023876001) | 1 | 1, a river intake | 9 |

25 names across the five releases, 11 distinct systems, all on the list and all river intakes. The printed names map to PWSIDs by hand: "International Paper Co." is Global Cellulose Fiber-Riegelwood (NC0424820), as in the river table above, and "Cape Fear Public Utility Authority in Wilmington" is CFPUA-Wilmington (NC0465010). The Burlington release names the plant, not an outfall; the city's other major plant, Eastside (NC0023868001), gives the same answer, and the test runs both.

What this does and doesn't show:

- **It checks the river walk only.** No release names a system that buys its water, so the sales chain (67 of Asheboro's 77) isn't backtested here. The buyer links are checked against utility pages in [Sales links checked against outside sources](sources.md#sales-links-checked-against-outside-sources) instead.
- **It is thin outside Asheboro.** The 2021 and 2024 releases name one or two systems each, and both say "including".
- **The Asheboro releases differ from each other, and the walk doesn't.** All three start at the same outfall, so the list is the same ten river intakes each time; the releases name 10, 8 and 4. That difference is in the releases' own wording, and the sources don't give a reason.
- **One snapshot of the rivers and intakes.** The store is built from 2026 data. Since 2026-12-02, "As EPA's records stood" replays the sale records and system activity as four EPA files from 2021 to 2025 had them ([the page in detail](page.md)); whether every intake existed in 2021 or 2024 isn't checked.
- Releases from Reidsville (Oct 2019) and Asheboro (Nov 2025) mention notifying downstream utilities but name none, so they aren't in the table.

Test: `tests/pipeline/test_notices.py` pins each release's named PWSIDs against `call_list` from its outfall and checks that each is a river intake.


## Lab record: EPA's 2013 to 2016 survey samples

The Lab record tab counts EPA's UCMR 3 survey samples for 1,4-dioxane against Asheboro's list of 77. The survey had labs sample every system serving over 10,000 people and a sample of smaller ones. `pipeline/ucmr3.py` reads EPA's file and writes `web/data/lab-record.json`: for each tested system in the store, how many samples it had and how many were detections (a result at or above EPA's reporting level). The file holds no result values and no names. One Relate statement joins those counts to the list, in relate-db when the file is built and again in the tab when the tab opens.

Every surface that shows the result carries the same sentence: "Samples from 2013 to 2016, taken for an EPA survey. Detected at or above EPA's reporting level. Not a statement about anyone's water today, or about where the chemical came from."

| Line | Count |
|---|---|
| Systems on the list that were tested | 15 of 77, all 15 with a detection, 61 of 109 samples |
| Tested systems that no outfall in DEQ's 1,4-dioxane releases reaches (the four outfalls in the table above, plus the plant in the Oct 2019 release that names no system) | 5 systems, 0 detections in 28 samples |
| One buyer on the list with 19 sampling points | 4 of 4 at the point named for its seller on the list; 0 of 37 at its other 18 (a point named for each of two sellers off the list, and its own wells) |
| Tested systems that take water from Jordan Lake, off this list | 3 systems, all 3 with a detection, 12 of 12 samples |
| Tested systems in the store off this list, statewide | 124 systems, 28 with a detection |

What it does and doesn't show:

- **62 of the 77 weren't tested.** The survey sampled every system serving over 10,000 people and only some smaller ones.
- **The samples are 10 to 13 years older than the store's sale records.** The buyer line depends on the sale records EPA's sample point names point to; the store's links are today's.
- **A detection doesn't say where the chemical came from.** Other permitted outfalls in the store are upstream of the same river intakes.
- **Jordan Lake.** In the store, the intake on Jordan Lake that two of the three systems draw from (the third buys from one of them) sits on the lake's New Hope arm. Asheboro's outfall is not upstream of it, and neither is any outfall in DEQ's 1,4-dioxane releases. The shipped `upstream_count` puts 221 other permitted outfalls upstream of it, not counting stormwater. The store's flow lines don't model how water mixes inside the lake, and the survey can't say which discharge any detection came from.
- **The buyer's sample points are matched to its sellers by EPA's point names,** by hand in `pipeline/ucmr3.py`. Each matched seller is a `BUYS_FROM` record of the buyer in the store.

Test: `tests/pipeline/test_lab_record.py` reruns the statement in relate-db against the file's rows and checks each line against the store (the control and Jordan Lake systems on no DEQ release outfall's list, the upstream count, the buyer's sale records). `tests/web/lab.test.mjs` runs it in relate-wasm to the same rows and pins the four lines on the page. Source: [sources.md](sources.md).
