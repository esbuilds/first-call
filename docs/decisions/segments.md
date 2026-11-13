# Segment merge

Task 3 collapses the reach network from Task 2 into segments so graph paths stay short. The browser engine caps path patterns at 500 hops and the plan targets under 200.

## Result

Longest Asheboro path: 68 segment hops (longest simple path from the Asheboro outfall segment to any of the ten notice systems' intake segments, Pilgrim's Pride to International Paper). The shortest-hop path to the same intake is 40 hops. The same walks at reach level are 313 reach hops, so the merge cuts the longest path by about a factor of five and clears the 200 target with room to spare.

| Area | Reaches | Reach edges | Segments | Segment edges |
|---|---|---|---|---|
| Cape Fear bbox (-80.1, 33.7, -77.6, 36.0), the box at Task 3; the build now uses (-80.1, 33.7, -77.4, 36.4), 45,205 reaches before the basin filter | 35,777 | 36,985 | 16,069 | 17,277 |
| All NC bbox (-84.4, 33.8, -75.4, 36.6) | 127,379 | 130,499 | 54,223 | 57,342 |

The Cape Fear row is built with the Asheboro outfall, the ten intakes and the two dams as breakpoints. The all-NC row uses only the Asheboro outfall and the two dams as breakpoints, since intakes for the rest of the state are not matched yet (Task 4), so a few more segments will appear once they are. Loading all NC took 362 seconds to fetch (114.6 MB cached in data/raw, 30 MB for Cape Fear) and about 2 seconds to merge.

Reach-walk versus segment-walk for the ten systems, from the Asheboro outfall (comid 8869804). Totals match to the hundredth of a km and a tenth of an hour once the outfall reach itself is added back (see edge semantics):

| System | Intake comid | Reach km | Segment km | Segment hops |
|---|---|---|---|---|
| Pilgrim's Pride | 8872136 | 114.82 | 114.82 | 17 |
| Sanford | 8844765 | 149.47 | 149.47 | 21 |
| Harnett Regional | 8846889 | 174.17 | 174.17 | 24 |
| Dunn | 8846985 | 189.79 | 189.79 | 29 |
| Fayetteville PWC | 8847195 | 230.66 | 230.66 | 34 |
| Bladen Bluffs | 8831734 | 275.11 | 275.11 | 36 |
| Brunswick, CFPUA, Pender | 8834930 | 357.43 | 357.43 | 39 |
| International Paper | 8834962 | 368.42 | 368.42 | 40 |

## Merge rules

A segment is a chain of reaches ending at the first reach where any of these is true:

1. The reach is a breakpoint comid: the Asheboro outfall, an intake, or a dam in `DAMS`.
2. The reach does not have exactly one downstream reach (a divergence or the network edge).
3. Its tidal flag differs from the next reach, so every segment is wholly tidal or wholly not.
4. The next reach is not this reach's main-stem successor.

Rule 4 is where this departs from a literal reading of "break at every confluence". NHDPlus medium resolution has a tributary joining almost every reach on the Asheboro path (248 confluences along 314 reaches), so breaking the main stem at each one left 281 to 284 segment hops, over the target. Instead, where several reaches join into one, the main stem is the upstream reach sharing the downstream reach's name (then the longer one). Only it merges forward. The tributaries still end their own segments at the confluence, and their edge enters the main-stem segment part way along. The edge's km and hours count only from the entry reach to the end of that segment, so a path that starts on a tributary is still measured exactly. Paths from the Asheboro outfall meet partial entries too: on the path to International Paper, 6 of the 40 edges enter part way along a segment. The Asheboro test therefore exercises partial entry, and its totals still match the reach walk exactly.

A breakpoint reach is the last reach of its segment, so water leaving an outfall, an intake or a dam always crosses a segment edge, and the intake's own reach is counted in the segment that ends at it.

Edge semantics. Edge a to b carries the reaches of the segment it enters, b: km is the sum of their length_km, hours the sum of their non-None hours, velocity_missing is true when any had no hours, tidal is b's flag. Summed along a path from the segment that holds an outfall, this equals the reach-level cumulative of Task 2 (both ends inclusive) minus the outfall reach, because the outfall is the last reach of the segment it starts from. The test adds that reach back before comparing. The store adds it back too: DISCHARGES_TO carries the outfall reach's km and hours, and the hero query adds them to every row (Ruling AC). Each edge also carries `entry`, the comid where it enters b, so the map can light only the part of b below a partial entry. The store makes every outfall a breakpoint, so its hop counts are higher than the table above; see docs/decisions/numbers.md.

Segment id is `s<first comid>`, name is the gnis_name with the most length in the segment, and `km_to_mouth` is the shortest km from the segment's downstream end to a segment with no outgoing edge, counting each segment entered. It is None for 185 of the all-NC segments (25 in the Cape Fear bbox) that sit in closed loops of reaches with no outflow, which are swamp and tidal braid artifacts in the geometry.

## Loops in the data

The reach graph has 46 cycles in the Cape Fear bbox, from NHDPlus flow directions in swamps and in the braided tidal reaches near Wilmington. Pure loops (every reach has exactly one way in) are cut at the lowest comid into one segment with an edge back to itself. One loop of 16 segments is reachable from the Asheboro outfall, in the tidal river below Kings Bluff. No path from the outfall to any of the ten intakes goes through a loop (the test checks this with a topological sort of every segment a path can use), so the hop count is a true longest path. Task 6 should expect that a hero query with no intake end point could walk loops in that tidal stretch; every path there is clock-refused anyway.

## Dam comids

Pool dams are only Huske Lock and Dam and Lock and Dam 2, per spec section 6. Their comids are hand-curated in `pipeline/segments.py`:

| Dam | Comid | Cumulative km along the Asheboro walk |
|---|---|---|
| William O. Huske Lock and Dam | 8831710 | 267.7 (spec: 267.6) |
| Cape Fear River Lock and Dam 2 | 8831808 | 303.5 (spec: 303.4) |

Found by listing the spike's `data/nldi_DM_ref_dams.json` (USGS NLDI reference dams downstream of the outfall) by name, then checking each against the reach-level walk from the outfall: the cumulative km at the end of each reach agrees with the figures in the spike's RESULT.md "Travel time" section to 0.1 km. The ref_dams entry 8831798 (Green Lake Dam) sits next to Lock and Dam 2 but is an off-channel lake and is excluded. Lock and Dam 1 (8834930) is where the tidal clock is refused at the Kings Bluff intake, so it is not a pool. Buckhorn Dam is not a pool for the clock and NLDI does not list it.

pool is true on the segment edge that leaves a dam's segment, so any path past a dam carries it. Along the walk to International Paper exactly two edges have pool set, and Bladen Bluffs (below Huske, above Lock and Dam 2) has one.

## Basin filter (final review, 2026-11-13)

The bounding box holds Neuse, Tar, Lumber and Pee Dee reaches as well as the Cape Fear. A pin on one of them snapped to a river that could never reach the Cape Fear, and the call list came back cut short without saying so (a pin on the Tar above Rocky Mount listed only Rocky Mount). `make store` now keeps only the reaches with a downstream path to the outlet, comid 8832748 (`basin` in `pipeline/nhd.py`, called from `cape_fear_network` in `pipeline/build_store.py`), and builds the segments, the store, graph.json, rivers.geojson (so the pin snap index) and the intake snap from that set.

Before filtering, dead ends are bridged (`bridge_gaps`, `GAP_KM` = 5 m): a reach with no downstream reach is joined to the nearest reach that starts within 5 m of its end. With the box widened to the whole basin, nine such gaps, 0.81 to 1.83 m (1.21, 1.67, 0.81, 1.12, 0.81, 1.76, 0.81, 1.83 and 1.83 m), sit in the basin (reach comids that end short: 8846093, 8848865, 8871468, 8891540, 8891754, 8894494, 8895432, 10529001 and 10529101; the first, second, third, sixth and the last two were the six of the earlier 36.0 box). Without them the filter would drop 56 in-basin outfalls: 50 on Northeast Creek (the Triangle WWTP and the Research Triangle Park dischargers), 4 on Barbecue Creek and 2 on Stony Creek (the new bridge 8891540, in the upper Haw). Those outfalls would have an empty call list, because the exact endpoint join leaves them cut off from the river below; at the 36.0 box the first 54 of them returned 76 systems (50 of them) or 33 (4). Across the 45,205 box reaches `bridge_gaps` adds 22 bridges, but only these nine are in the basin. The next-nearest candidates are four unnamed reaches 20 to 25 m off, which stay unjoined.

| | Before | After |
|---|---|---|
| | Before | After, box to 36.0 N | After, whole basin |
|---|---|---|---|
| Reaches | 35,777 (bounding box) | 12,812 (drain to the outlet) | 14,854 of 45,205 |
| Segments / segment edges | 16,582 / 17,790 in the store | 5,761 / 6,509 | 6,521 / 7,272 |
| Outfalls | 1,230 | 1,219 | 1,557 |
| Intakes snapped to a reach | 40 | 20 | 27 |
| Segments with no `river_km_to_mouth` | 25 (closed loops) | 0 | 0 |

At the 36.0 box, 11 outfalls were lost because their streams left the box north of 36.0 N and came back (upper New Hope Creek, Stinking Quarter Creek, West Fork Deep River at High Point), and 327 more upper-Haw outfalls were never loaded. With the box widened to the whole basin all 1,557 NLDI outfalls are on the basin network. At the 36.0 box the 20 intakes no longer snapped were all outside the basin: Raleigh, Smithfield, Johnston County, Goldsboro, Wilson (Contentnea Creek) and the Neuse Regional authority on the Neuse; Rocky Mount on the Tar; Lumberton and Southern Pines (Drowning Creek) on the Lumber; and Anson County, Hamlet, Rockingham and Asheboro's own city lakes on the Pee Dee side. Asheboro's call list, the radius contrast and every contract number are unchanged.
