# Devpost gallery: images and captions

The current set is the 14 files in `~/Desktop/first-call-gallery-1.6/` (made 2026-12-08, relate-wasm 1.6.0). Devpost shows the video first; upload the 14 in name order, 01 to 14, and paste each caption under its image (the same text is in that folder's `CAPTIONS-140.txt`). Each caption is one sentence or two, 140 characters or fewer (Devpost's caption limit, checked with `wc -c`), and every number in it is on screen in its image. The stills are 1440 x 960 (3:2, the shape Devpost shows its gallery in) and under 400 KB. The three GIFs (02, 04, 11) are 900 x 600, 1200 x 800 and 1200 x 800; Devpost shows a GIF's first frame as a still and plays it on click, so 02 opens on the finished list and 04 and 11 on their end frames.

Four images were made on 2026-12-08 from main 4eeabac (published as 1cee14a, relate-wasm 1.6.0) by `tools/gallery.py` and `tools/gifs.py` on branch wave13/gallery: 09 (Source check, run live), 10 (the Plan view), 11 (the race GIF, from `web/upstream.html`) and 13 (Supporting records). The race GIF isn't in git; its source clip is in `build-2026-12-08/gallery-g/gifs/`. The other ten are the 2026-12-07 files (main 7584e95, published as ec3d8c9), unchanged: reshot on 4eeabac and compared, they differ only in timers and a few pixels of layout. Every main-page request other than the local server is aborted (no key, no model calls); 09 also lets through EPA and USGS, the only hosts Source check asks, and refuses to save if any answer came from the recorded file. Each frame waits on the page's own done signal and refuses to save if its key line isn't on screen. 03 is the call sheet printed from the live site with `page.pdf`, so it shows the live URL. Nothing in any frame was edited.

| Upload file | Repo name | Caption | The numbers, and the test that pins them |
|---|---|---|---|
| `01-list.png` | `01.png` | For the duty officer after a discharge into a river: 77 water systems and 1,322,885 people served, in the order the water arrives. | 77 and 1,322,885: "Asheboro: 77 systems, 1,322,885 people, conservative 47 / 1,069,372" (tests/web/calllist.test.mjs) |
| `02-river.gif` | not in git (`gif-1-river.gif`) | A 50-mile circle holds 51 intakes but only 2 of the 10 systems the notice named; the river and the water sales reach 77. | 51, 2 and 10: "reachCheck: no path to Raleigh, path to a reached utility; radiusContrast numbers" (tests/web/calllist.test.mjs); 77 as 01 |
| `03-sheet.png` | `02-sheet.png` | Printed call sheet: 77 systems in arrival order; 47 and 1,069,372 people counting buyers whose every permanent seller is a river system. | 77, 47 and 1,069,372: as 01 |
| `04-handoff.gif` | not in git (`gif-5-handoff.gif`) | Sample handoff, an exercise where nothing is sent or dialed: with one sale record set aside, 54 of 61 systems have not acknowledged. | 54 of 61: "sample handoff: shift 1 counts at every step, the strike recomputes with replies kept, and the closing line is the graph's" (tests/web/drill-play.test.mjs) and tools/check_drill.py |
| `05-order.png` | `04-order.png` | Outfall 002's 2019 consent order requires notice to downstream public water utilities within one hour and names none; First Call lists 14. | 14: "Outfall 002 (NC0003573002): river only 5 systems; with water sales 14 systems and 452,109 people served" (tests/web/calllist.test.mjs); the order's words: tests/web/page.test.mjs |
| `06-shift2.png` | `05-shift2.png` | Shift 2 opens from the handoff link: with one sale record set aside, 77 becomes 61, 7 replies still apply, and CFPUA-Wilmington is next. | 61, 7 and the next system: "sample handoff: the link carries retained, pending and removed to a fresh tab, and shift 2 resumes without repeating a reply" (tests/web/drill-play.test.mjs) |
| `07-holly-springs.png` | `07.png` | Holly Springs' row: it buys water from Harnett Regional Water, whose Cape Fear intake is 174.4 river km and 123 hours below the outfall. | 174.4 and 123: "Holly Springs (NC0392050): ... whose intake is 174.4 river km and 123 h below Asheboro" (tests/web/calllist.test.mjs) |
| `08-diesel.png` | `13.png` | Diesel in a Greensboro creek on November 16: 78 systems and 1,330,651 people served, Pittsboro first. | 78 and 1,330,651: "the README's deep links: ... the Greensboro diesel pin 78 / 1,330,651 ..." (tests/web/pages.test.mjs) |
| `09-source-check.png` | `02.png` | Source check, run live on December 8: 139 of 139 hops match EPA and USGS records, 67 sale hops and 72 river hops. | 139 and 67: "sourceCheck: Asheboro's 67 sale hops all on EPA's record ..." (tests/web/engine.test.mjs) and tools/check_second.py; 72 = 139 - 67; the date is the run's (the page shows the time, 8:44 AM) |
| `10-plan.png` | `10.png` | Relate's PROFILE plan for the call list, run in this tab: 17 operators and 77 rows, each operator with its rows, db hits and time. | 17 operators, 77 rows: "call_list_one from Asheboro: the three walks print the engine's own rung, decline, start and estimate" (tests/web/plan_fields.test.mjs). Reshot 2026-12-08 on call_list_one with the intake match from Intake and the sale filter inline; the 1.6.0 set's first 10 showed 16 operators, the statement now named call_list_one_before. |
| `11-race.gif` | not in git (`gif-4-fixes.gif`) | Four reports to Relate, raced here: relate-wasm 1.5.0 can't, refuses or stops at 5 s; 1.6.0, released Dec 8, answers all four. | both lane labels, the 5 s stop and every 1.6.0 answer under 1 s: `RACE_WANT` in tools/gifs.py (tests/pipeline/test_gifs.py); Dec 8 is the page's own note |
| `12-board.png` | `13-board.png` | Two agents, 25 questions, three runs each: the one asking the graph got 57 of 57 lists and counts right, the one searching the web 3 of 57. | 25, 57 of 57 and 3 of 57: tools/check_cro.py, recomputed from eval/web/SCORES.md |
| `13-supporting-records.png` | `03.png` | Supporting records: 143 of 19,046 relationships give the 77 systems. Each deletion runs in a transaction, rolled back when the list changes. | 19,046 and 143: "Asheboro: 19,046 relationships, 143 hold up the list (66 / 10 / 67), 143 of 143 change it, as the plain walk finds" (tests/web/holds.test.mjs); the rollback: "a failed statement inside a transaction: rollback() leaves the store as it was" (same file) |
| `14-judges.png` | `15-judges.png` | The judges page: a five-minute path, then one relate --load line that needs no clone and returns 77 systems and 1,322,885 people served. | 77 and 1322885: "judges page: the no-clone query's output is the one the README shows (test_readme_commands.py runs it)" (tests/web/judges.test.mjs) |

## What each frame shows

1. `?start=NC0026123001` (Asheboro), the List tab as the page opens.
2. Asheboro played step by step: the 50-mile circle, the river walk, then the full list; it opens on the full list.
3. Same start, printed from https://esbuilds.github.io/first-call/ to PDF; the top of page 1.
4. Same start, "Play a sample handoff" pressed, recorded to the end of shift 1; it opens on that end frame.
5. `?start=NC0003573002`, the Outfall 002 card, nothing pressed.
6. Shift 2's link from 04's run, opened in a fresh browser context.
7. Asheboro, Harnett Regional Water's buyers opened and Holly Springs' row clicked, with the Cypher drawer on `reach_check_row`.
8. `?start=pin:36.08587,-79.79704`, the List tab as the page opens.
9. Asheboro, Source check pressed with the network on: every EPA and USGS answer live.
10. Asheboro, the Cypher drawer's Plan view.
11. The race page (`web/upstream.html`), "Run all four on both builds", npm relate-wasm 1.5.0 against npm 1.6.0; it opens on the finished race.
12. `eval.html`, "Two agents, same 25 questions".
13. Asheboro, the Supporting records tab after its run.
14. `judges.html`, "Five minutes, nothing to install".

## Earlier sets

The 2026-12-07 set (15 files, on relate-wasm 1.5.0, in `build-2026-12-07/gallery2/set/`) had Source check from recorded responses, the race against Relate main 699e435 built from source, and a remedy slide (`11-remedy.png`, 7,403 to 1,036 db hits on 1.5.0; on 1.6.0 the page shows 1,360 to 1,021, so it was dropped). The 2026-12-02 set (01 to 13) and the 2026-11-26 set (01 to 14) are in git history.
