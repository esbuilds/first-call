# Devpost gallery: images and captions

Upload in file order, 01 to 13, and paste each caption under its image. Each caption is 20 words or fewer. Every image is 1440 x 960 (3:2, the shape Devpost shows its gallery in) and under 400 KB. All thirteen were captured on 2026-12-02 (wave 7 J), after the calm layout, the dark map plate and the de-AI pass, by one command:

    /usr/bin/python3 tools/gallery.py

It serves web/ on 127.0.0.1, opens each frame in headless Chrome with every other request aborted (no key, no network, no model calls), waits on the page's own done signal, and refuses to save a frame whose key line isn't on screen. Image 02 runs with the browser reporting itself offline, so Source check answers from its recorded responses and says so. Image 09 is the schema figure, rendered from docs/img/schema.svg by `tools/schema_figure.py --png`. Nothing in any frame was edited. The thumbnail (`thumbnail.png`, `/usr/bin/python3 tools/logo.py --thumbnail`) is separate: the river Asheboro's list walks, 10 and 77 with their labels and the people served, no text under 13 px at the gallery's 268 px width.

| File | Caption | The number, and the test that pins it |
|---|---|---|
| `01.png` | The notice named 10 systems downstream of Asheboro's outfall; the other 67 of 77 are reached through water sales. | 10: `test_asheboro_river_only` (tests/pipeline/test_hero.py, the 10 river systems are the notice's); 77, and 67 as 40 + 25 + 2 by sales depth: `test_asheboro_with_buyers` (same file) |
| `02.png` | Source check, with the network off: 139 of 139 links match EPA and USGS responses recorded December 2. | 139 of 139 and the date: tools/check_second.py (counter line with EPA and USGS aborted) and tools/check_cro.py (card and proof line against web/data/second-opinion.json) |
| `03.png` | One minimal set: 143 of 19,046 relationships give the same list. With only those 143 left, removing any changes it. | 19,046 and 143: "Asheboro: 19,046 relationships, 143 hold up the list (66 / 10 / 67), 143 of 143 change it" (tests/web/holds.test.mjs) |
| `04.png` | As EPA's records stood on July 23, 2021: 77 systems, but not the same 77; 6 joined since, 6 left. | 77, 6 and 6, and Jul 23, 2021: "each change on Asheboro's list names the record that differs, and the headline is built from the runs" (tests/web/time.test.mjs) |
| `05.png` | Notice chain: 10 systems draw from the river; 72 sale records reach 67 more. | 10, 67 (40 + 25 + 2 by depth) and 72: "Asheboro: the tree's roots are the ten systems the DEQ notice names" (tests/web/tree.test.mjs) |
| `06.png` | A 50-mile circle around the outfall holds 51 intakes, and only 2 of the 10 systems the notice named. | 51, 2 and 2 of 10: "reachCheck: no path to Raleigh, path to a reached utility; radiusContrast numbers" (tests/web/calllist.test.mjs) |
| `07.png` | Holly Springs' row: it buys water from Harnett Regional Water, whose Cape Fear intake sits 174.4 river km and 123 hours below the outfall; beside the path, the town's own page and Harnett's 2024 report. | 174.4 km, 123 h, 51,947 people, one sale: "Holly Springs (NC0392050): 51,947 people served, one sale from Harnett Regional Water..." (tests/web/calllist.test.mjs) |
| `08.png` | From Oak Island's tap, up the sales and back up the river: 609 permitted outfalls upstream, 46 major. | 609 and 46: `test_upstream_of_oak_island_numbers` (tests/pipeline/test_hero.py) and "upstreamOf: Oak Island has 609 permitted outfalls upstream, 46 major" (tests/web/calllist.test.mjs) |
| `09.png` | The whole graph in one picture: 9 labels and 11 relationship types, each count read from the store and tested. | every count: tests/pipeline/test_schema_figure.py (regenerates docs/img/schema.svg from store/first-call.rl) |
| `10.png` | Relate's PROFILE plan for the call list, run in the browser tab: 16 operators, 77 rows, each with its time. | 16 operators, 77 rows: "PROFILE call_list_one for Asheboro: 77 rows and a relate.plan/v1 tree" (tests/web/wasm_smoke.test.mjs) |
| `11.png` | 21 call lists cover the basin; Asheboro's list of 77 systems is shared by 757 river reaches. | 21 lists, 757 reaches: "Asheboro's zone has the 77 systems of callListOne, pwsid for pwsid, and 757 reaches" and "the call_zones statement in relate-wasm gives the same 21 lists as zones.json" (tests/web), and tests/pipeline/test_zones.py |
| `12.png` | Storm mode: one statement starts from 29 major outfalls in a box and reaches 94 systems, 2,129,292 people served. | 29, 94 and 2,129,292: "the README's storm link, ?start=box:35.5,-80.3,36.4,-78.8: 29 sources, 94 systems, 2,129,292 people" (tests/web/calllist.test.mjs) |
| `13.png` | Diesel in a Greensboro creek, November 16: at November 24's flow Pittsboro is 7.4 days downstream, 3.4 at mean flow. | 7.4 and 3.4 days: "clockAt: the Greensboro diesel pin at November 24's flow puts Pittsboro at 7.4 days (3.4 at mean flow)" (tests/web/calllist.test.mjs) |

## What each frame shows

1. `?start=NC0026123001`, the List tab as the page opens.
2. Same start, the Source check card pressed with the browser offline; the right pane scrolled to the tab row.
3. Same start, the Supporting records card pressed, after the run reports done.
4. Same start, the Past records card pressed (2021, the first archived file).
5. Same start, the Notice chain tab opened.
6. `?start=NC0026123001&pace=slow` (a cold load lands on the finished list; `?pace=slow` plays the story on load), the story's first beat, two seconds after the radius circle appears.
7. Same start, Harnett Regional Water's buyers opened and Holly Springs' row clicked: its path, and the town's own documents beside it.
8. As 7, then "What's upstream of this tap?".
9. The schema figure.
10. Same start, the systems count opens the Cypher drawer, then Plan.
11. Same start, the Tools tab, the basin sweep opened, then "Color the river by call list".
12. `?start=box:35.5,-80.3,36.4,-78.8`, storm mode.
13. `?start=pin:36.08587,-79.79704`, the Tools tab, with "Hours at" set to "November 24's flow, if it holds".

A file over 400 KB would be reduced to a 256-color palette with no dithering. On 2026-12-02 none needed it.

## Earlier set

The 2026-11-26 set (01 to 14, with 06 held for an agent replay) showed the page before wave 7 and is in git history. Dropped from it: Raleigh's no-path check, Sanford's intake closed, the printed call sheet, the drill and the July 10 flows.
