# Devpost gallery: images and captions

Upload in this order, simplest frame first: 03, 14, 07, 08, 10, 01, 12, 13, 11, 09, 02, 04, 05 (06 is held for an agent replay). Paste each caption under its image; each is 20 words or fewer. Every image is 1440 x 900 and under 400 KB. Images 11 to 13 use the fixed "Hours at" choices, never the live one. All twelve images were re-captured on 2026-11-26 after the chart restyle (wave 3 A), with builder B's answer strip in the screen frames. All come from the page served locally in headless Chrome, with no key and no network. Nothing in any frame was edited; image 5 places the two printed pages side by side on a plain background.

| File | Caption | The number, and the test that pins it |
|---|---|---|
| `01.png` | Oak Island buys water from Brunswick County, downstream of Asheboro: one click opens its path and the proving statement. | 77 systems: `test_call_list_one_counts_the_77` (tests/pipeline/test_hero.py) |
| `02.png` | Raleigh draws from the Neuse, so "Check a system" answers no path. | No path to Raleigh: `test_no_path_to_raleigh` (tests/pipeline/test_hero.py) and "reachCheck: no path to Raleigh, path to a reached utility; radiusContrast numbers" (tests/web/calllist.test.mjs) |
| `03.png` | A 50-mile circle around the outfall holds 51 intakes, and only 2 of the 10 systems the notice names. | 51, 2 and 2 of 10: "reachCheck: no path to Raleigh, path to a reached utility; radiusContrast numbers" (tests/web/calllist.test.mjs) |
| `04.png` | Close Sanford's intake in the tab: 4 buyers, 9,026 people served, have no other permanent seller in SDWIS. | 4 buyers and 9,026 people: `test_stranded_buyers_of_sanford_are_the_direct_four` (tests/pipeline/test_hero.py) |
| `05.png` | The call list prints as a two-page call sheet, each system with its public administrative contact from SDWIS. | 77 rows with a phone column: "callListOne rows carry the SDWIS phone: 77 for Asheboro, most with a number, all in the (919) 777-1800 form" (tests/web/calllist.test.mjs); letter paper: "the print sheet: US letter, the warning labels kept, and the footer counts from graph.json" (tests/web/page.test.mjs) |
| `06.png` | PENDING. A keyless agent replay, opened from a `?ask=` deep link. | Lane A's replay test, once its branch is merged. |
| `07.png` | Flip it: from Oak Island's tap, up the sales and back up the river, 609 permitted outfalls upstream. | 609 and 46: `test_upstream_of_oak_island_numbers` (tests/pipeline/test_hero.py) and "upstreamOf: Oak Island has 609 permitted outfalls upstream, 46 major, nearest 7.8 km above Brunswick County's intake" (tests/web/calllist.test.mjs) |
| `08.png` | Relate's own PROFILE plan for the call list, run in the browser tab: 14 operators, each with rows and time. | 14 operators, 77 rows: "PROFILE call_list_one for Asheboro: 77 rows and a relate.plan/v1 tree, ProduceResults down to a NodeIndexSeek on Outfall(id)" (tests/web/wasm_smoke.test.mjs) |
| `09.png` | Storm mode: 29 major outfalls as starting points of one statement reach 86 systems serving 1,793,911 people. | 29, 86, 1,793,911 and 23: "the README's storm link, ?start=box:35.5,-80.3,36.4,-78.8: 29 sources, 86 systems, 1,793,911 people, Sanford first, reached by 23" (tests/web/calllist.test.mjs) |
| `10.png` | Nineteen call lists cover the basin: the river colored by list, and Asheboro's 77 systems shared by 757 reaches. | 19 lists, 757 reaches: tests/pipeline/test_zones.py (the gate: every outfall's zone equals its call_list_one, pwsid for pwsid) |
| `11.png` | A drill on Asheboro's list: Brunswick County has acknowledged; Oak Island, which buys water from it, is still open. | Brunswick County acknowledged, Oak Island still open: "drill: each system closes only on its own acknowledgment, a new revision reopens all 77, and the agent's reads do not change" (tests/web/drill.test.mjs) |
| `12.png` | At July 10's recorded flows, Sanford's intake is 285 hours from the outfall, not 110. Gauges show on the map. | 285 h and 110 h: "clockAt: Asheboro at the flows from July 10, 2026 puts Sanford at 285 h (mean 110); a pin works too" (tests/web/calllist.test.mjs) and tests/pipeline/test_flow.py |
| `13.png` | Diesel in a Greensboro creek, November 16: 78 systems. At November 24's flow, Pittsboro is 7.4 days downstream, not 3.4. | 78 systems: "the README's deep links: ..." (tests/web/pages.test.mjs); 7.4 and 3.4 days: "clockAt: the Greensboro diesel pin at November 24's flow puts Pittsboro at 7.4 days (3.4 at mean flow), the video's numbers" (tests/web/calllist.test.mjs) |
| `14.png` | The whole graph in one picture: 9 labels and 11 relationship types, each count read from the store and tested. | every count: tests/pipeline/test_schema_figure.py (regenerates docs/img/schema.svg from store/first-call.rl) |

## Image 6 is pending

The sixth frame is a keyless agent replay. It needs the `?ask=` deep link from lane A (contract A2), which is not on main yet. Capture it after that merge with the same settings as the others, save it as `docs/img/devpost/06.png`, and replace the PENDING row with a one-sentence caption that states a number a test pins.

## How to capture them again

Start `make demo PORT=8733`, open each address in headless Chrome at 1440 x 900, click "Skip to the full list" unless the step says otherwise, and stop the server when done.

1. `http://127.0.0.1:8733/?start=NC0026123001`. Open Brunswick County's "+5 buyers" and click the Oak Island row.
2. `http://127.0.0.1:8733/?start=NC0026123001`. Type Raleigh into "Check a system" and press Check.
3. `http://127.0.0.1:8733/?start=NC0026123001`. Do not skip. Capture about two seconds after the circle appears.
4. `http://127.0.0.1:8733/?start=NC0026123001`. Click Sanford's row to open it, then "What if this intake closed?", and scroll the list so Sanford's row sits under its header.
5. `http://127.0.0.1:8733/?start=NC0026123001`. Print to PDF on US letter, then set the two pages side by side.
7. `http://127.0.0.1:8733/?start=NC0026123001`. Click "Expand all", click the Oak Island row, click "What's upstream of this tap?", wait for the 609 card.
8. `http://127.0.0.1:8733/?start=NC0026123001`. Open the Cypher drawer on `call_list_one` and click "Plan". On relate-wasm 1.2.0 the header reads 16 operators (two untimed parts of the fused seek); recapture and recaption if that version merges.
9. `http://127.0.0.1:8733/?start=box:35.5,-80.3,36.4,-78.8`. Do not skip. Capture once 1,793,911 is on screen.
10. `http://127.0.0.1:8733/?start=NC0026123001`. Open the sweep line under the incident card, then "Color the river by call list".
11. `http://127.0.0.1:8733/?start=NC0026123001`. Open "Communication drill" and click "Start a drill on this list". Click "Expand all", click Acknowledged on Brunswick County, and scroll its row into view. Click "End drill" afterwards: the drill is saved in the browser.
12. `http://127.0.0.1:8733/?start=NC0026123001`. Set "Hours at" to "the flows USGS recorded from July 10, 2026".
13. `http://127.0.0.1:8733/?start=pin:36.08587,-79.79704`. Set "Hours at" to "November 24's flow, if it holds".
14. Not a page capture: `python3 tools/schema_figure.py --png docs/img/devpost/14.png` renders docs/img/schema.svg (drawn from the store by `.venv/bin/python tools/schema_figure.py`) at 1440 x 900.

Files over 350 KB were reduced to a 256-color palette with no dithering to stay under the limit. The pixels are otherwise as captured.
