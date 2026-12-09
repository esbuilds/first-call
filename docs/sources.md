# Sources, licenses and prior work

## Data sources and licenses

All raw data was fetched on 2026-11-13 by `pipeline/fetch.py`. None of it is committed except what `make store` derives from it.

The last four rows came with wave 7 (2026-12-02) and are read by the page or by their own scripts, never by `make store`: the store is the same either way.

| Layer | Used for | Where it comes from | Terms |
|---|---|---|---|
| NHDPlus V2.1 medium-resolution flowlines | River network, length, travel time (`TOTMA`, `VA_MA`), tidal flag | US EPA and USGS; read from Esri's hosted copy (ArcGIS Online, "National_Hydrography_Dataset_Plus_Medium_Resolution", layer 2) | US government data, public domain |
| NC DEQ public water supply surface-water intakes | The 185 intakes, their PWSIDs and locations | NC DEQ Division of Water Resources ArcGIS layer `DWR_PWS_SurfaceWaterSources_NoDoD` | NC public record; the layer states no license |
| SDWIS, via EPA ECHO (`SDWA_latest_downloads.zip`, NC rows) | Utilities, population, active status, the sales chain (`SELLER_PWSID`, availability P/E/S) | US EPA | US government data, public domain |
| ICIS-NPDES, via EPA ECHO (`npdes_downloads.zip`, NC rows) | Permit and facility names, permit types, major flag, stormwater flag | US EPA | US government data, public domain |
| USGS NLDI `npdes` features | Which river reach (COMID) each outfall discharges to | USGS, `api.water.usgs.gov/nldi`, navigated upstream from the Cape Fear outlet | US government data, public domain |
| EPA Community Water System Service Area Boundaries | Only the end points of the buyer lines on the map (service-area centroids). Not used for any count. 11 of the 67 Asheboro buyers have no boundary there and are listed without a line. | US EPA ArcGIS layer `Water_System_Boundaries` | US government data, public domain |
| Census 2024 cartographic boundary file, states, 1:5,000,000 | The North Carolina outline on the map | US Census Bureau | US government data, public domain |
| NC DEQ press release, July 22, 2026 | The ten notice names, 2,010 ppb, 22 ppb | [Linked in numbers.md](numbers.md#what-it-does-and-why) | Quoted |
| EPA Envirofacts, SDWIS `WATER_SYSTEM_FACILITY` (`data.epa.gov/efservice`) | Source check's sale hops, asked live on a press; the sweep of every sale record in the store | US EPA; one call per seller, at most 8 in flight from the page, one at a time 0.5 s apart from `tools/epa_sweep.py` (no Disallow in robots.txt). Dec 2 responses in `web/data/second-opinion.json` and `eval/second/epa-sweep-2026-12-02.json` | US government data, public domain |
| USGS NLDI, downstream-with-diversions navigation (`navigation/DD/flowlines`) | Source check's river hops: is this reach downstream of the start? | USGS, `api.water.usgs.gov/nldi`. robots.txt keeps crawlers out of `/nldi/linked-data/`, so the page asks once per press, never on load; build scripts made 2 requests in all, cached | US government data, public domain |
| SDWIS, four archived copies of EPA ECHO's `SDWA_latest_downloads.zip` (files dated Jul 23, 2021; Apr 13, 2022; Jun 10, 2024; May 8, 2025) | "As EPA's records stood": sale records and system activity as each file had them | US EPA, via the Internet Archive's Wayback Machine (raw `id_` captures, fetched one at a time on 2026-12-02 by `tools/build_snapshots.py`; zips not committed) | US government data, public domain |
| EPA UCMR 3 occurrence data by state (`ucmr3-occurrence-data-by-state.zip`, file `UCMR3_All_MA_WY.txt`, NC 1,4-dioxane rows) | Lab record: counts of samples and detections per tested system, no result values | US EPA, [epa.gov/dwucmr](https://www.epa.gov/system/files/other-files/2024-04/ucmr3-occurrence-data-by-state.zip), fetched 2026-12-05 (one request); zip not committed, SHA-256 in `pipeline/ucmr3.py` | US government data, public domain |
| 40 CFR 141.201(c)(1), eCFR, current as of 11/30/2026 | The rule quoted in Notice chain | [eCFR, 40 CFR 141.201](https://www.ecfr.gov/current/title-40/chapter-I/subchapter-D/part-141/subpart-Q/section-141.201) | US government work, public domain; quoted |

The water-sale links (`BUYS_FROM`) are the `SELLER_PWSID` of active consecutive-connection rows (facility type `CC`) in EPA ECHO's SDWIS `SDWA_FACILITIES.csv`, for active buyers (`load_sales` in `pipeline/sdwa.py`). Local Water Supply Plans cited on the page were opened by hand; no script fetches ncwater.org's LWSP pages.

**Outfalls map through USGS NLDI `npdes`, not ECHO's NPDES_CATCHMENTS file,** because that file gives one point per permit and often the wrong reach: for Asheboro it points about 40 km away, near Ramseur, and it agrees with NLDI for only 466 of 1,476 NC permits (docs/decisions/outfalls.md).

Vendored code:

| Library | Version | License | File |
|---|---|---|---|
| relate-wasm (`@relate/relate-wasm`) | 1.6.0 | Apache-2.0 | `web/vendor/relate-wasm/LICENSE` |
| relate-wasm, the race page's left lane (`web/upstream.html`) | 1.5.0 | Apache-2.0 | `web/vendor/relate-wasm-1.5.0/LICENSE` |
| Leaflet | 1.9.4 | BSD-2-Clause | `web/vendor/leaflet/LICENSE` |
| Archivo (variable, width and weight axes) | 2.001 | OFL-1.1 | `web/vendor/fonts/OFL-Archivo.txt` |
| JetBrains Mono (variable, weight axis) | 2.304 | OFL-1.1 | `web/vendor/fonts/OFL-JetBrainsMono.txt` |

The fonts are served from `web/vendor/fonts/`, so the page looks the same on any OS and fetches nothing at runtime. Archivo is `ofl/archivo/Archivo[wdth,wght].ttf` from github.com/google/fonts at commit 95f4904; JetBrains Mono is `fonts/variable/JetBrainsMono[wght].ttf` from the v2.304 release at github.com/JetBrains/JetBrainsMono. Both were cut to a Latin subset and converted to woff2 with fontTools `pyftsubset`, keeping every OpenType feature. OFL-1.1 allows bundling them with software under any license, provided the license file travels with them.

The chart sheet (wave 3 A) adds one face and one small data file, both inlined in `web/index.html` so a load stays at 29 requests; `tests/web/inline.test.mjs` checks each inlined copy against its file. Newsreader 1.003 (OFL-1.1, `web/vendor/fonts/OFL-Newsreader.txt`, The Newsreader Project Authors, github.com/productiontype/Newsreader) sets the headlines and the river and town names. Its 16pt roman and italic were cut to weights 400 to 650 with fontTools `varLib.instancer` and to ASCII plus a few marks with `pyftsubset`; the woff2 files sit beside the licence. The town names on the map are not placed by hand: `web/data/places.json` holds each town's internal point from the US Census Bureau's 2025 Gazetteer Files (NC places, `2025_gaz_place_37.txt`, fetched 2026-11-26), and river names follow the named NHDPlus reaches already in `rivers.geojson`. `web/map.js` sets each name in the first spot clear of the lit river, the other names, the sheet edge and the map furniture, and `make layout` checks that on the Asheboro, Greensboro and Coats sheets at 1440 and 390 px. The water below a start is navy with a cream casing and arrowheads pointing downstream; the legend says what that means: "Downstream from this start; not a water-quality reading."

The npm package for relate-wasm ships no LICENSE or NOTICE file, so the Apache-2.0 text beside it is copied from the same project's `relate-db` 1.0.1 Python package (Relate Authors, github.com/relatedb/relate). There is no NOTICE file upstream to carry.

## Source check: the graph against EPA and USGS

"Check against EPA and USGS" asks the agency that owns each fact on the list on screen, live, on a press (`web/second.js`, loaded only then).

- **Sale hops.** A hop "buyer buys water from seller" matches when EPA Envirofacts lists a consecutive connection (`CC`) from that seller to that buyer with the facility and the buying system both active. The page makes one call per seller, 8 at a time, with a 15 s timeout and one retry after 2 s.
- **River hops.** A river hop matches when USGS NLDI lists its NHDPlus reach downstream of the start, diversions included: the outfall's own reach, the reach where each segment edge enters the next segment, and the reach each intake is snapped to. That confirms each reach on a row's path is downstream of the outfall. It does not confirm the route between them. The page asks NLDI once per press, from the start most rows share; in storm mode the counter says how many river hops from other starts it leaves out.
- **When an agency doesn't answer,** the page uses the responses recorded on Dec 2 (`web/data/second-opinion.json`, trimmed to the fields the check reads) and says so, seller by seller.
- **Dec 2.** Asheboro: 139 of 139 hops passed (67 sale, 72 river, 18 sellers): each sale active in EPA's SDWIS record, each river reach downstream of the start on USGS's river network. Without Johnston Co-West's purchase from Harnett Regional: 123 of 123 on 61 rows. The tour's storm box (29 major outfalls): 119 of 119, with 53 river hops from 5 other starts left out. `node tools/second_opinion.mjs` reruns the check; `/usr/bin/python3 tools/check_second.py` checks every number on the page against the recording, with no agency requests.
- **It can say no.** "Try a sale that isn't on record" asks EPA about Fayetteville PWC (NC0326010) buying from Chatham Co-SW (NC0319050): two community water systems on the list, with no such record in the graph or, on Dec 2, at EPA.
- **Every sale record in the store.** On Dec 2 `tools/epa_sweep.py` asked Envirofacts about all 340 sellers in the graph, one at a time, 0.5 s apart. All 879 sale records (`BUYS_FROM`, any availability) were on EPA's record as active, and EPA listed no active North Carolina connection from those sellers that the graph lacks. 7 sellers returned HTTP 500 on the first pass and answered on a retry. EPA's responses are committed as `eval/second/epa-sweep-2026-12-02.json`, and `tests/eval/test_epa_sweep.py` recomputes the tally from that file and `graph.json` with no network:

```sh
.venv/bin/python tools/epa_sweep.py --tally eval/second/epa-sweep-2026-12-02.json
```

```text
879 of 879 sale records confirmed active at EPA; 0 active NC CC rows at EPA missing from the graph
```

Where the graph and an agency differ, the page says "EPA's record says X; the graph says Y" and leaves it there.

## Sales links checked against outside sources

The sales chain comes from SDWIS. Three links on the Asheboro list were checked against utility and county pages on 2026-11-13. All three agree with the store, where each is a permanent (`P`) link.

| Link in the store | What the outside page says | Page |
|---|---|---|
| Holly Springs (NC0392050) buys from Harnett Regional Water (NC0343045) | "The Town of Holly Springs purchases water from the Cape Fear River, which is treated at Harnett County's Regional Water Treatment Plant." It lists Cary and Apex as emergency connections, matching the `E` links in SDWIS. | [Town of Holly Springs, Drinking Water](https://hollyspringsnc.gov/2191), accessed 2026-11-13 |
| Oak Island (NC0410020) buys from Brunswick County (NC0410045) | "As of December 2024, Brunswick County's current wholesale customers include Bald Head Island, Holden Beach, Oak Island, and Ocean Isle Beach." Oak Island gets a blend of the Northwest plant (Cape Fear River) and the 211 groundwater plant. | [Brunswick County 2024 Annual Drinking Water Quality Report](https://brunswickcountync.gov/DocumentCenter/View/6738) (PDF), accessed 2026-11-13 |
| CFPUA - Wrightsville Beach (NC0465020) buys from CFPUA-Wilmington (NC0465010) | "Wrightsville Beach has been a wholesale customer of CFPUA for years, receiving nearly half of its drinking water from the company," from the Sweeney plant; CFPUA took over the town's system in September 2025 and some water still comes from the town's wells. | [Town of Wrightsville Beach, CFPUA consolidation](https://townofwrightsvillebeach.com/543/Town-of-Wrightsville-Beach-Cape-Fear-Pub), accessed 2026-11-13 |

Johnston Co-West (NC0351070), the buyer in the sale record the page takes away (77 to 61), also has its own source. Its 2025 water report, [CCRWE2025.pdf](https://johnstonnc.gov/files/utils/waterqualityreports/CCRWE2025.pdf), says "The water that is used by this system is surface water from the Neuse River" and "the Harnett County supply is the Cape Fear River." Read by a person on 2026-12-07; johnstonnc.gov's robots.txt keeps automated clients out of `/files/`, so no tool here fetches it.

Two of the three pages also back the people-count caveat above: Oak Island and Wrightsville Beach get part of their water from wells.

### In the utilities' own words, on the page

`web/data/receipts.json` holds one quote per sale for eight sales, read again on 2026-12-08 from the buyer's or the seller's own page (robots.txt checked on each host; nothing from ncwater.org or johnstonnc.gov/files/). An opened buyer row shows the quote under its "Sold to" step, as "In its own words" when the page is the buyer's and "In its seller's words" when it is the seller's (`web/receipts.js`). `tests/web/receipts.test.mjs` checks that each pair is a `BUYS_FROM` link in the store. A quote says what that page says; no utility reviewed First Call.

| Link in the store | What the page says | Page |
|---|---|---|
| Holly Springs (NC0392050) buys from Harnett Regional Water (NC0343045) | "Currently, the Town gets its drinking water from Harnett Regional Water, which uses the Cape Fear River as its source." | [Town of Holly Springs, Water and Wastewater Expansions](https://www.hollyspringsnc.gov/2627/Water-Wastewater-Expansions), accessed 2026-12-08 |
| Bald Head Island (NC0410130), Holden Beach (NC0410060), Oak Island (NC0410020) and Ocean Isle Beach (NC0410035) buy from Brunswick County (NC0410045) | "As of December 2024, Brunswick County’s current wholesale customers include Bald Head Island, Holden Beach, Oak Island, and Ocean Isle Beach." | [Brunswick County 2024 Annual Drinking Water Quality Report](https://brunswickcountync.gov/DocumentCenter/View/6738) (PDF), accessed 2026-12-08, unchanged since 2026-11-13 |
| CFPUA - Wrightsville Beach (NC0465020) buys from CFPUA-Wilmington (NC0465010) | "This system receives water from the CFPUA-Wilmington Water System, but also relies upon groundwater wells located within Wrightsville Beach." The same report: "In September 2025, CFPUA officially assumed management of Wrightsville Beach’s water and sewer systems following a utility consolidation with the Town." | [CFPUA 2025 Drinking Water Quality Report](https://www.cfpua.org/2025waterquality) (PDF), accessed 2026-12-08 |
| Spring Lake (NC0326020) buys from Fayetteville PWC (NC0326010) and from Harnett Regional Water (NC0343045) | "The water that is used by this system is surface water and is purchased from Fayetteville Public Works Commission and Harnett Regional Water." | [Town of Spring Lake 2025 Water Quality Report](https://www.townofspringlake.com/wp-content/uploads/2026/06/2025-Spring-Lake-CCR-Water-Quality-Report.pdf) (PDF), linked from the town's [public works page](https://www.townofspringlake.com/general-public-works/), accessed 2026-12-08 |

The Holly Springs Drinking Water page and the Wrightsville Beach town page above still said the same on 2026-12-08.

### Against the 2025 local water supply plans

Each buyer's 2025 local water supply plan (NC DWR, WUDC) lists its purchases with a use type, average MGD and days used. Claude fetched these on 2026-11-26. "Type" is the plan's use type; "Store" is the SDWIS availability the call list reads. The default call list follows only `P` links; with Asheboro as the start, every sales link it uses is `P` (`test_default_call_list_follows_only_permanent_sales`).

| Edge (buyer buys from seller) | Plan | Type | Avg MGD, days used | Store |
|---|---|---|---|---|
| Harnett Regional Water (NC0343045) buys from Dunn (NC0343010) | [Harnett 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-43-045&year=2025) | Regular | 0.0261, 365 | `E` |
| Dunn (NC0343010) buys from Harnett Regional Water (NC0343045) | [Harnett 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-43-045&year=2025), its sales table | Emergency | 0.0000, 0 | `E` |
| Oak Island (NC0410020) buys from Brunswick County (NC0410045) | [Oak Island 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=04-10-020&year=2025) | Regular | 1.3357, 365 | `P` |
| Holly Springs (NC0392050) buys from Harnett Regional Water | [Holly Springs 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-92-050&year=2025) | Regular | 3.7763, 365 | `P` |
| Fuquay-Varina (NC0392055) buys from Harnett Regional Water | [Fuquay-Varina 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-92-055&year=2025) | Regular | 1.9860, 365 | `P` |
| Angier (NC0343015) buys from Harnett Regional Water | [Angier 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-43-015&year=2025) | Regular | 0.7940, 365 | `P` |
| Benson (NC0351025) buys from Dunn (NC0343010) | [Benson 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-51-025&year=2025) | Regular | 0.7800, 365 | `P` |

The five spot checks agree with the store. The Harnett and Dunn pair is the one difference: SDWIS marks both directions `E`, while Harnett's plan lists its purchase from Dunn as a regular one ("Dunn Water System 03-43-010 is the only system that we purchase water from daily"). So the default list never reaches Harnett through Dunn; Harnett appears only where the river reaches its own intake. The store keeps SDWIS as the one source for sales; `test_harnett_dunn_pair_is_emergency_both_ways_in_the_store` pins the encoding. A plan's numbers are 2025 averages; they don't show that a link carried water on any given day. (Spring Lake's 2025 plan page has no purchase table, so it isn't in this list; its own 2025 water report names both sellers, above.)

## Prior research

Short spikes explored Relate and the data before this repo existed, in earlier spike folders (not in this repo): `alibi`, `dirstore`, `firstcall`, `license`, `upstream` and `wasm`. The `firstcall` spike first checked that a river walk from Asheboro reproduces the notice's ten names. No code was copied from any of them; this repo was written fresh from November 12, 2026. The relate-wasm browser spike written for this repo is kept in `spike/` (docs/decisions/wasm.md). The spike's verified totals (spec section 3) were used as test expectations, and the store reproduces them.

The river half of this is not new. [ICWater](https://research.fs.usda.gov/pnw/products/dataandtools/incident-command-tool-protecting-drinking-water-icwater-v-3) (the Incident Command Tool for Protecting Drinking Water, now run by the Defense Threat Reduction Agency for government agencies) traces spills down NHDPlus to every surface drinking-water intake, estimates leading-edge and peak arrival from live gauges, and was used in the 2014 Elk River spill. It does that part better than First Call does. We found no public description of it following purchased-water sales between utilities, which is the part First Call adds.

First Call is close to two ideas on Neo4j's [relate-ideas](https://github.com/jexp/relate-ideas) list: the water half of [Power/Water Grid Twins](https://github.com/jexp/relate-ideas/blob/main/Project/power-water-grid-twins.md), on real permits and real sales, and [Graph Overlay on Leaflet/Mapbox](https://github.com/jexp/relate-ideas/blob/main/Project/graph-overlay-on-leaflet-mapbox.md).

