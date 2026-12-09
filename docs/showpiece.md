# The showpiece: the water's route, lit from the rows

## 1. What a frame can draw from

Every frame of the moment is drawn from the rows `callListOne` returns (`web/calllist.js`, the `call_list_one`
statement on relate-wasm 1.6.0) and from the page's own static map files. Nothing else feeds a number on screen.

### A row

`show()` in `web/app.js` gets `cl = { rows, systems, people, systemsConservative, peopleConservative, emptyMessage }`.
Each row has:

| Field | What it is | What a frame can draw from it |
|---|---|---|
| `pwsid`, `name` | the water system (SDWIS) | a label |
| `kind` | `"intake"` (draws from the river) or `"buyer"` (buys water through a sale record) | which beat it belongs to |
| `riverKm` | km of river from the start to this system's intake; a buyer carries its river seller's | when the water reaches it (list order is `riverKm` order, then `pwsid`) |
| `hours` | hours at mean annual flow to the intake; `null` on a tidal path | the hour label |
| `clock` | `"ok"`, `"warning"` (an "at least" hour: lock pools or lake km with no velocity) or `"refused"` (tidal: no hour) | how the hour reads: `85 h`, `at least 188 h`, or no hour |
| `reason` | the warning or tidal line, e.g. `tidal reach from km 327.6: NHDPlus has no travel time there` | the km where the timed river ends (app.js parses it into `tidalKm`) |
| `people` | people served; `null` where SDWIS has no count (Bladen Bluffs) | the running total |
| `path` | `[start, seg ids..., intake id, pwsid]` for an intake row; a buyer adds each buyer pwsid after its seller's | the geometry: `path.slice(1, -2)` are `rivers.geojson` segment ids, `path.at(-2)` the `intakes.geojson` id |
| `via` | a buyer's seller (`null` for intake rows) | the sale line's start |
| `salesDeep` | 0 for intake rows, 1 to 3 for buyers (sales hops) | the wave a sale line belongs to |
| `phone`, `phoneExt` | the SDWIS contact | not drawn on the map |

Map geometry those ids point to, all already loaded by the page (no new requests):

- `rivers.geojson`: feature `properties.id` (segment), `name`, `comids`, per-reach `km` and `hours` (`null` where
  NHDPlus has no velocity), `geometry.coordinates` one line per reach, running downstream.
  `schedule(cl, sid, index)` in app.js turns the rows' segments into reaches with entry and exit km (`a`, `b`),
  sorted by `a`: that is the order the river lights in today.
- `intakes.geojson`: feature `properties.id` (`NC0353010-S01`) with lat/lon; `map.intakeLatLng(id)` returns it.
- `utilities.json` (`place` in app.js): a buyer's lat/lon, where SDWIS has one. A buyer with none gets no sale line.

### Asheboro, `NC0026123001`

77 rows: 10 intake, 67 buyer (sales 1 deep 40, 2 deep 25, 3 deep 2). 1,322,885 people (intake rows 806,849).
62 river segments, at most 323 reaches, 879 points. 56 of the 67 buyers have a place; 11 do not
(Graystone S/D, Eastover SD, Eastgate SD, Smithfield Fresh Meats Tar Heel, Port of Wilmington, Wilmington Clinic,
White Oak Plantation, Willowbrook, Winston Plantation, Blawell S/D, Moore Co Highfalls: 15,161 people between them).
The timed river ends at km 327.6; below it is tidal.

| # | System | pwsid | Intake | Segments | River km | Hours | Clock | People | Intake lat, lon |
|---|---|---|---|---|---|---|---|---|---|
| 1 | PILGRIM'S PRIDE WATER SYSTEM | NC0353130 | NC0353130-S01 | 22 | 115.1 | 85.2 | ok | 1,040 | 35.556, -79.244 |
| 2 | SANFORD, CITY OF | NC0353010 | NC0353010-S01 | 31 | 149.7 | 109.9 | ok | 48,350 | 35.549, -79.025 |
| 3 | HARNETT REGIONAL WATER | NC0343045 | NC0343045-S01 | 35 | 174.4 | 122.9 | ok | 121,885 | 35.409, -78.819 |
| 4 | DUNN, CITY OF | NC0343010 | NC0343010-S01 | 42 | 190.0 | 132.6 | ok | 12,497 | 35.328, -78.699 |
| 5 | FAYETTEVILLE PUBLIC WORKS COMM | NC0326010 | NC0326010-S01 | 48 | 230.9 | 159.7 | ok | 226,441 | 35.083, -78.864 |
| 6 | BLADEN BLUFFS WATER SYSTEM | NC5009012 | NC5009012-S01 | 56 | 275.4 | 188.5 | warning (lock pools) | null | 34.767, -78.798 |
| 7 | BRUNSWICK COUNTY WATER SYSTEM | NC0410045 | NC0410045-S01 | 61 | 357.7 | null | refused (tidal) | 151,357 | 34.405, -78.295 |
| 8 | CFPUA-WILMINGTON | NC0465010 | NC0465010-KB1 | 61 | 357.7 | null | refused (tidal) | 212,227 | 34.405, -78.294 |
| 9 | PENDER COUNTY UTILITIES | NC7071011 | NC7071011-S02 | 61 | 357.7 | null | refused (tidal) | 32,302 | 34.405, -78.295 |
| 10 | GLOBAL CELLULOSE FIBER-RIEGELWOOD | NC0424820 | NC0424820-S01 | 62 | 368.7 | null | refused (tidal) | 750 | 34.360, -78.211 |

Buyers per seller: Harnett Regional 16, Johnston Co-West (NC0351070, itself a buyer) 14, Fayetteville 8, Sanford 4,
Dunn 4, Brunswick County 4, East Moore Water District (NC5063011) 4, CFPUA 3, ten others 1 each.

### Outfall 002, `NC0003573002`

14 rows: 5 intake, 9 buyer (1 deep 8, 2 deep 1). 452,109 people (intake rows 396,636). 8 segments, at most 48
reaches, 198 points. 6 of 9 buyers have a place (no place: Smithfield Fresh Meats Tar Heel, Port of Wilmington,
Wilmington Clinic). The timed river ends at km 62.1.

| # | System | pwsid | Intake | Segments | River km | Hours | Clock | People |
|---|---|---|---|---|---|---|---|---|
| 1 | BLADEN BLUFFS WATER SYSTEM | NC5009012 | NC5009012-S01 | 2 | 9.9 | 5.5 | warning (lock pools) | null |
| 2 | BRUNSWICK COUNTY WATER SYSTEM | NC0410045 | NC0410045-S01 | 7 | 92.2 | null | refused (tidal) | 151,357 |
| 3 | CFPUA-WILMINGTON | NC0465010 | NC0465010-KB1 | 7 | 92.2 | null | refused (tidal) | 212,227 |
| 4 | PENDER COUNTY UTILITIES | NC7071011 | NC7071011-S02 | 7 | 92.2 | null | refused (tidal) | 32,302 |
| 5 | GLOBAL CELLULOSE FIBER-RIEGELWOOD | NC0424820 | NC0424820-S01 | 8 | 103.2 | null | refused (tidal) | 750 |

### What the rows mean for the moment

- Hours: Asheboro has 5 plain hours, one "at least" hour and 4 tidal rows with no hour. Outfall 002 has one
  "at least 5 h" and 4 with no hour. An hour label per intake needs a no-hour form (the km, or "tidal, no estimate").
- Three Asheboro intakes (rows 7 to 9) sit at km 357.7: Brunswick County's and Pender County's share one point,
  CFPUA's is 169 m away. On the map they are one spot at any zoom the full path fits. Their glows and labels land together.
- The total must be summed from the rows, not from the lines drawn: 11 Asheboro buyers (15,161 people) have no
  place and so no sale line.
- `people` can be `null` (Bladen Bluffs): it adds 0, as `cl.people` does.
- Today's story (`show()`, beats 1 to 3) empties the list and appends rows as the water reaches them, about 8 s in
  all, and at 390 px the caption changes height between beats, so the map strip and the list move. The brief wants
  the list whole from the first frame, so the moment cannot reuse `appendRow` pacing.
- S7 is rewriting `call_list_one` (wave13/store). Parity tests hold the rows to `callList`'s shape and order, so the
  fields above should hold; the moment's test should read them from `callListOne`, not from a copy.

## 2. The draw budget

`/usr/bin/python3 tools/showpiece_capture.py --measure`, Asheboro finished (915 canvas layers: the state, every
reach as one polyline of 46,452 points, 185 intake dots, the lit river, the sale lines), headless shell build 1254,
Apple silicon, ms median / p95 of 30 runs (10 for viewreset and moveend), each forced to raster:

| | Canvas px | Full redraw | Add one lit line | Reproject (viewreset) | moveend (redraw + lettering) | Today's story frames |
|---|---|---|---|---|---|---|
| 1440x900 | 1221x1194 | 5.2 / 5.7 | 2.1 / 2.6 | 16.6 / 19.2 | 12.4 / 13.8 | 16.7 / 16.7, none over 20 |
| 390x844 | 624x304 | 3.5 / 4.3 | 1.7 / 2.2 | 13.6 / 15.4 | 7.5 / 9.2 | 16.7 / 16.7, none over 20 |
| 390, CPU 4x slower | 624x304 | 19.8 / 21.5 | 11.9 / 12.8 | 56.3 / 68.4 | 38.1 / 40.8 | 16.7 / 16.7, 3 over 20 (max 67) |

Run to run, the 1440 full redraw moved between 5.2 and 7.3 ms. What it means for 60 fps (16.7 ms a frame):

- On a laptop, a full canvas redraw every frame fits three times over. On a slow phone it does not fit at all.
- Adding one line still costs 12 ms on the slow phone: Leaflet redraws the changed bounds, and the one polyline of
  every reach crosses any bounds. So the moment should not add Leaflet layers frame by frame.
- Cheapest path: draw the moment on its own small overlay (a second canvas or SVG over the map pane), with the path
  and sale lines pre-projected once per view, and only that overlay repainted per frame. The base map then draws
  once, and a frame costs the overlay alone.
- No zoom or fly during the moment: a reprojection is 56 ms on the slow phone, and the lettering pass (moveend)
  another 38. Fit once, then animate.

The route as built follows all four. `--measure` times its frames too (Replay on the finished Asheboro list):

| | Route frames, median / max ms | Over 20 ms | Base canvas redraws during the run |
|---|---|---|---|
| 1440x900 | 16.7 / 16.8 | 0 | 0 |

At 390 the route is the arrival line, one SVG revealed by a clip rectangle, with no canvas work; `check_arrive.py`
times it with the CPU 6x slower: done 2.4 s after it began, on the animated path, not the still one.

## 3. The capture harness

```
/usr/bin/python3 tools/showpiece_capture.py --trigger "[data-arrive-replay]"                       # Asheboro, 1440x900
/usr/bin/python3 tools/showpiece_capture.py --phone --scale 2                                      # the arrival line, 390x844
/usr/bin/python3 tools/showpiece_capture.py --trigger "[data-arrive-replay]" --start NC0003573002  # Outfall 002
/usr/bin/python3 tools/showpiece_capture.py --reduce                                               # reduced motion: the still
/usr/bin/python3 tools/showpiece_capture.py --measure                                              # section 2's tables
```

It serves `web/` on `--port` (default 9460), opens `?start=<id>&arrive=1`, waits for the finished list and the
route's first run, freezes the page's clock with Playwright's clock (Date, timers, requestAnimationFrame,
performance.now), clicks `--trigger` (Replay) and steps the clock `--every` ms per screenshot, so frame k is the page
at exactly k x every ms. The phone has no Replay: there the clock is frozen before the load and stepped to the
page's own first run. Out: `f000.png...`, `moment.mp4`
(H.264), `moment.gif` (ffmpeg palettegen/paletteuse as `tools/gifs.py`, last frame held 2 s, at most 1200 px wide)
and `sheet.png` (every fifth frame) in `~/Desktop/Projects/relate-hackathon/build-2026-12-08/glow-captures/<start>-<width>`,
outside git.

## 4. The route

`web/map.js`, no new file and no new request (`check_layout` pins the page at 28). The call list's rows are the only
input: `app.js` calls `map.arrive(cl.rows)` when a list lands finished without its story playing (a cold load, a
start that opens finished such as Outfall 002, "Skip to the full list"; not after "Play it step by step", the River
only toggle, a struck sale or a URL that opens a row).

- **Pure, exported, tested in Node.** `arrivalPlan(rows)` is the schedule: each river row's time
  (300 + 2,500 ms x riverKm / the last river row's riverKm), its tag (the list's row number, "First call" for row 1,
  and `hourText`: "85 h", "at least 188 h", or "tidal, no estimate", the list's own words), rows at one river km on
  one tag ("7 to 9"), each buyer's sale line from its seller's time, and the running count. `arrivalSentence` is
  the readout's line, `arrivalLine` the 390 SVG.
- **At 600 px and wider** (any map 300 px tall or more): a canvas in its own pane over the finished map, projected
  once after the page's fit has flown (its zoomend, not a moveend: a layout settling mid-fly fires one), then a
  requestAnimationFrame loop for about 3.6 s. The plate dims, the white route runs the lit reaches at constant river
  km, each intake lights at its time with its tag, its buyers' sale lines leave it then, and the readout counts to
  the list's totals. Then the canvas fades and the base map underneath is today's finished drawing; tags, readout
  and "Replay the route" stay. Buyers never get an hour: the graph has no delivery time past an intake.
- **A map strip under 300 px tall** (a phone): the arrival line over the strip, revealed left to right in 2.4 s; a
  tap lifts it.
- **It never moves the map.** A move or a zoom ends it and drops the tags. A resize that puts a fitted point out of
  view refits the map and shows the route finished; one that leaves every point in view changes nothing.
- **Slow devices and reduced motion** get the finished frame at once: two frames over 20 ms in a row, or one over
  50, end the animation on it.
- `?arrive=1` turns it on where it is off by default, `hold` freezes on the lit frame (gallery 1, the GIF),
  `still` shows the finished frame, `0` draws nothing (every other still the capture tools take).
- `body[data-arrive]` is `run`, `hold`, `done` or empty; `data-arrive-path` says `run` or `still`;
  `data-arrive-rows` is the number of rows it drew.

## 5. Proof that it draws the rows

- `tests/web/arrive.test.mjs` (`npm test`) runs `callListOne` on the store for Asheboro, Outfall 002 and the
  Greensboro pin and holds the plan to the rows: the totals are the list's (77, 1,322,885; 14, 452,109), the river
  rows come in row order and never earlier than the row before, every tag reads its row's hour by the list's rule,
  every buyer starts after its seller, a null people count adds 0, and a swapped hour or a dropped buyer changes
  the drawing with it.
- `tools/check_arrive.py` (Playwright, every host but the local server aborted) reads the page: every tag's hour
  equals its row's Hours cell, the readout equals the headline and the Cypher bar's row count, the canvas is
  --map-water at each intake and at five buyers' points, the veil elsewhere, the tags sit on the discs the run drew,
  28 requests, no long task in the run, nothing on the page moving or resizing while it plays, Replay, a wheel zoom,
  a resize after and during the run, reduced motion, the 390 strip, a 6x slower CPU, and Outfall 002.
- Captures for the gallery, the README and the video come from `tools/gallery.py` (gallery 1 is `?arrive=hold`),
  `tools/gifs.py` (`g0-route`, opening on the lit frame) and `tools/showpiece_capture.py`.
