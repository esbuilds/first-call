# Devpost gallery: images and captions

Upload the 15 files in `build-2026-12-07/gallery2/set/` in name order, 01 to 15, and paste each caption under its image. Each caption is one sentence of 140 characters or fewer (Devpost's caption limit), and every number in it is on screen in its image. The stills are 1440 x 960 (3:2, the shape Devpost shows its gallery in) and under 400 KB. The three GIFs (03, 06, 12) are 1200 x 800, 900 x 600 and 1200 x 800; Devpost shows a GIF's first frame as a still and plays it on click, so 03 and 12 open on their finished frame and 06 on the finished list.

All 15 were made on 2026-12-07 from main 7584e95 (published as ec3d8c9) by `tools/gallery.py` and `tools/gifs.py` on branch wave12/gallery2 (9c0ce90), which also holds the twelve stills under the names in the second column. The three GIFs aren't in git; their sources are in `build-2026-12-07/gallery2/gifs/`. Every main-page request other than the local server is aborted (no key, no network, no model calls), and each frame waits on the page's own done signal and refuses to save if its key line isn't on screen. 02 is the call sheet printed from the live site with `page.pdf`, so it shows the live URL. Nothing in any frame was edited.

| Upload file | Repo name | Caption | The numbers, and the test that pins them |
|---|---|---|---|
| `01-01.png` | `01.png` | For the duty officer after a discharge into a river: 77 water systems and 1,322,885 people served, in the order the water arrives. | 77 and 1,322,885: "Asheboro: 77 systems, 1,322,885 people, conservative 47 / 1,069,372" (tests/web/calllist.test.mjs) |
| `02-02-sheet.png` | `02-sheet.png` | Printed call sheet: 77 systems in arrival order; 47 and 1,069,372 people counting buyers whose every permanent seller is a river system. | 77, 47 and 1,069,372: the same test |
| `03-g5-handoff.gif` | not in git (`gif-5-handoff.gif`) | Sample handoff, an exercise where nothing is sent or dialed: with one sale record set aside, 54 of 61 systems have not acknowledged. | 54 of 61: "sample handoff: shift 1 counts at every step, the strike recomputes with replies kept, and the closing line is the graph's" (tests/web/drill-play.test.mjs) and tools/check_drill.py |
| `04-04-order.png` | `04-order.png` | Outfall 002's 2019 consent order requires notice to downstream public water utilities within one hour and names none; First Call lists 14. | 14: "Outfall 002 (NC0003573002): river only 5 systems; with water sales 14 systems and 452,109 people served" (tests/web/calllist.test.mjs); the order's words: "the Outfall 002 card: Eric's naming, the order's own words, two dates kept apart, one rerun (wave 12)" (tests/web/page.test.mjs) |
| `05-05-shift2.png` | `05-shift2.png` | Shift 2 opens from the handoff link: with one sale record set aside, 77 becomes 61, 7 replies still apply, and CFPUA-Wilmington is next. | 61, 7 and the next system: "sample handoff: the link carries retained, pending and removed to a fresh tab, and shift 2 resumes without repeating a reply" (tests/web/drill-play.test.mjs) |
| `06-a1-river.gif` | not in git (`gif-1-river.gif`) | A 50-mile circle holds 51 intakes but only 2 of the 10 systems the notice named; the river and the water sales reach 77. | 51, 2 and 10: "reachCheck: no path to Raleigh, path to a reached utility; radiusContrast numbers" (tests/web/calllist.test.mjs); 77 as 01 |
| `07-07.png` | `07.png` | Holly Springs' row: it buys water from Harnett Regional Water, whose Cape Fear intake is 174.4 river km and 123 hours below the outfall. | 174.4 and 123: "Holly Springs (NC0392050): 51,947 people served, one sale from Harnett Regional Water, whose intake is 174.4 river km and 123 h below Asheboro" (tests/web/calllist.test.mjs) |
| `08-13.png` | `13.png` | Diesel in a Greensboro creek on November 16: 78 systems and 1,330,651 people served, Pittsboro first. | 78 and 1,330,651: "the README's deep links: ... the Greensboro diesel pin 78 / 1,330,651 ..." (tests/web/pages.test.mjs) |
| `09-02.png` | `02.png` | Source check: 139 of 139 hops match EPA and USGS records, answered here from responses recorded December 2, not live. | 139 of 139 and the date: tools/check_second.py and tools/check_cro.py (against web/data/second-opinion.json) |
| `10-10.png` | `10.png` | Relate's PROFILE plan for the call list, run in this tab: 16 operators and 77 rows, each operator with its rows, db hits and time. | 16 operators, 77 rows: "call_list_one from Asheboro: the three walks print the engine's own rung, decline, start and estimate" (tests/web/plan_fields.test.mjs) |
| `11-11-remedy.png` | `11-remedy.png` | On relate-wasm 1.5.0, Relate's plan flagged an Estimation miss; a join reorder its remedy lists took 77 rows from 7,403 db hits to 1,036. | 77, 7,403 and 1,036, captured on relate-wasm 1.5.0; on 1.6.0 the same test pins 1,360 and 1,021: "the remedy: same 77 rows as call_list_one, fewer db hits and node reads, under the 10x line, and the engine's remedy text lists a reorder" (tests/web/remedy.test.mjs) |
| `12-a4-fixes-raced.gif` | not in git (`gif-4-fixes.gif`) | Four reports to Relate, raced here: relate-wasm 1.5.0 can't, refuses or stops at 5 s; Relate main, merged, not released, answers all four. | 1.5.0 and the 5 s stop are the page's; every right-lane answer under 1 s: `RACE_WANT` in tools/gifs.py |
| `13-13-board.png` | `13-board.png` | Two agents, 25 questions, three runs each: the one asking the graph got 57 of 57 lists and counts right, the one searching the web 3 of 57. | 25, 57 of 57 and 3 of 57: tools/check_cro.py, recomputed from eval/web/SCORES.md |
| `14-03.png` | `03.png` | Supporting records: 143 of 19,046 relationships give the same 77 systems; with only those left, removing any one changes the list. | 19,046 and 143: "Asheboro: 19,046 relationships, 143 hold up the list (66 / 10 / 67), 143 of 143 change it, as the plain walk finds" (tests/web/holds.test.mjs) |
| `15-15-judges.png` | `15-judges.png` | The judges page: a five-minute path, then one `relate --load` line that needs no clone and prints 77 systems and 1322885 people. | 77 and 1322885: "judges page: the no-clone query's output is the one the README shows (test_readme_commands.py runs it)" (tests/web/judges.test.mjs) |

## What each frame shows

1. `?start=NC0026123001` (Asheboro), the List tab as the page opens.
2. Same start, printed from https://esbuilds.github.io/first-call/ to PDF; the top of page 1.
3. Same start, "Play a sample handoff" pressed, recorded to the end of shift 1; it opens on that end frame.
4. `?start=NC0003573002`, the Outfall 002 card, nothing pressed.
5. Shift 2's link from 03's run, opened in a fresh browser context.
6. Asheboro played step by step: the 50-mile circle, the river walk, then the full list; it opens on the full list.
7. Asheboro, Harnett Regional Water's buyers opened and Holly Springs' row clicked, with the Cypher drawer on `reach_check_row`.
8. `?start=pin:36.08587,-79.79704`, the List tab as the page opens.
9. Asheboro, Source check pressed with the browser offline.
10. Asheboro, the Cypher drawer's Plan view.
11. Asheboro, the Cypher drawer's Edit view with the remedy run.
12. The race page (`tools/race/`), "Run all four on both builds", relate-wasm 1.5.0 against Relate main 699e435 built from source; it opens on the finished race.
13. `eval.html`, "Two agents, same 25 questions".
14. Asheboro, the Supporting records tab after its run.
15. `judges.html`, "Five minutes, nothing to install".

## Earlier sets

The 2026-12-02 set (01 to 13) and the 2026-11-26 set (01 to 14) are in git history. Dropped from the 12-02 set: the 2021 records, the notice chain, the 609 outfalls upstream of Oak Island, the schema figure, the 21 call lists and storm mode.
