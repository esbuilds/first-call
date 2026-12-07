# Headline numbers: how the store reproduces the spike

Task 6, 2026-11-13. Store: whole Cape Fear basin, bbox (-80.1, 33.7, -77.4, 36.4), built by `make store`. Re-run on 2026-11-13 after the box was widened from 36.0 N and 77.6 W; every total below is unchanged.
Start: Asheboro WWTP outfall NC0026123001. Checked by tests/pipeline/test_hero.py.

## Totals

| Variant | Spike (spec section 3) | Store |
|---|---|---|
| River walk only | 10 systems, 806,849 people | 10, 806,849 (the same ten PWSIDs) |
| Plus permanent buyers, up to 3 sales deep | 77, 1,322,885 | 77, 1,322,885 |
| Buyers by depth | 40 / 25 / 2 | 40 / 25 / 2 |
| Conservative | 47, 1,069,372 | 47, 1,069,372 |
| Emergency links followed too | 114, 2,319,049 | 114, 2,319,049 |

No expected value was changed.

## Which sales edges

The spike reached 77 only with sales whose buyer is an active system of any type: the 879-edge set (452 P / 424 E / 3 S), `load_sales(..., cws_only=False)`. With the sdwa.py default (`cws_only=True`, active community systems only, 864 edges) the same walk gives 73 / 1,317,410, and 110 / 2,313,574 with emergency links. The store loads the 879-edge set.

## Conservative variant

The spec's line is "direct buyers whose only permanent sellers are river systems". The store counts the ten river systems plus every buyer whose sellers over the links followed are all river systems of this walk. With permanent links that is 37 direct buyers and 262,523 people, so 47 systems and 1,069,372 people. The spike's RESULT.md:78 "37 sole-source direct buyers, 262,523 people" is the buyers-only half of the same figure, not a different definition. With emergency links followed the same rule gives 44 / 1,054,082 (not a contract number).

## River route and km

Following every downstream path is impossible here: from the Asheboro segment there are more than two billion distinct paths through the braided reaches (2,300,735,603 on the committed graph, counted in tests/pipeline/test_route_honesty.py; an earlier build's estimate was 4.8 billion). The first query that enumerated all paths was killed by the OS (exit 137) before returning. Relate has no weighted shortest path, so `call_list_river` uses `ALL SHORTEST` (fewest segment hops, 1 to 4 paths per intake) and Python keeps the least km among them. That route is 0.25 to 0.26 km longer than the least-km route for each of the ten, because of one braid above Pilgrim's Pride (the offset is the same for every intake). Every river km includes the outfall's own reach (Hasketts Creek, 1.488 km, carried on DISCHARGES_TO).

| System | PWSID | Store km | Least-km route | Spike km | Store hours | Spike hours | Clock | People |
|---|---|---|---|---|---|---|---|---|
| Pilgrim's Pride Water System | NC0353130 | 115.07 | 114.82 | 114.7 | 85.2 | 85 | ok | 1,040 |
| City of Sanford | NC0353010 | 149.73 | 149.47 | 149.3 | 109.9 | 110 | ok | 48,350 |
| Harnett Regional Water | NC0343045 | 174.42 | 174.17 | 174.0 | 122.9 | 123 | ok | 121,885 |
| City of Dunn | NC0343010 | 190.05 | 189.79 | 189.7 | 132.6 | 130 | ok | 12,497 |
| Fayetteville PWC | NC0326010 | 230.92 | 230.66 | 230.6 | 159.7 | 157 | ok | 226,441 |
| Bladen Bluffs Water System | NC5009012 | 275.36 | 275.10 | 275.0 | 188.5 | 186 | warning | not reported |
| Brunswick County | NC0410045 | 357.69 | 357.43 | 357.4 | none | refused | refused | 151,357 |
| CFPUA | NC0465010 | 357.69 | 357.43 | 357.4 | none | refused | refused | 212,227 |
| Pender County | NC7071011 | 357.69 | 357.43 | 357.4 | none | refused | refused | 32,302 |
| International Paper (SDWIS: Global Cellulose Fiber-Riegelwood) | NC0424820 | 368.68 | 368.42 | 368.4 | none | refused | refused | 750 |

Tidal starts at km 327.6 on the store's route (spike: 329.7 on the NLDI mainstem; Task 2's reach walk: 327.4). The test allows 0.05 km.

International Paper's PWSID is in SDWIS as an active non-community system (cws false), so it gets an ordinary Utility node. No intake PWSID is missing from SDWIS; the build stops with an error if one ever is, rather than inventing a utility.

## Other build facts

- Segment hops in the store: 61 on the fewest-hop path to International Paper, 94 on the longest path to any of the ten (both unchanged by the whole-basin build). Across all 1,557 outfalls the fewest-hop path to the river mouth is at most 96 hops (also 96 before the box was widened); the longest simple path from the Asheboro outfall segment to the mouth is 105 hops and the longest from any outfall segment is 232, neither of which any query walks, since the river queries use `ALL SHORTEST` with a 200 bound. The 61 and 94 are above Task 3's 40 / 68 because every outfall is now a segment breakpoint; they and the 96 are under the 200 bound in the queries and the 500 cap in the browser.
- Hero query time in Python (Apple silicon, store opened read-only). On relate-db 1.1.0, which the pipeline and tests now run: `call_list_one` for the Asheboro outfall, median 12.5 ms over 30 runs (13.1 ms on 1.0.1). The figures in the rest of this item were measured on relate-db 1.0.1 and have not been re-timed: `call_list_river` median 11.5 ms over 20 runs; the whole `call_list` (both queries and the post-processing) median 14.6 ms. Across all 1,230 outfalls the slowest `call_list` took 211 ms; after the basin filter, across all 1,219, 233 ms; with the whole basin, across all 1,557, 244 ms.
- Radius contrast (spec section 6), 50 miles around the Asheboro outfall: 51 NC surface intakes inside the circle, 2 of them downstream of the outfall, and 2 of the 10 river systems inside it. Computed by `radius_contrast` from the store at build time.

## Clock: lakes and reservoirs (final review, 2026-11-13)

Hours skip reaches with no NHDPlus velocity. Spec section 6 calls Asheboro's 4.9 km of such lake reaches "slight" (4.89 km on every Asheboro row above the tide), but a path through a reservoir can skip far more: South Durham WRF to Sanford is 52.4 km, 29.3 km of it New Hope Creek, New Hope River (Jordan Lake) and Haw River reaches with no velocity, and it used to show a plain "19 h". (A review note gave 41.7 km for that path; the edges it crosses that are flagged `velocity_missing` add up to 35.2 km, and the reaches inside them that have no velocity add up to 29.3 km, which is what the hours skip.)

So DISCHARGES_TO and FLOWS_TO carry `missing_km` (the length of their reaches with no velocity; for a pin, `pin_offset` adds it from the snapped reach on), the river queries sum it, and a row with more than `MISSING_KM_WARN` = 5 km gets clock "warning": "at least N hours at mean annual flow; X km of lake or reservoir have no NHDPlus velocity". With a lock pool too, the two reasons are joined: "at least N hours at mean annual flow; lock pools slow the river and NHDPlus velocity ignores them, and X km of lake or reservoir have no NHDPlus velocity". The tide still wins over both.

Effect across the store, compared with the build before this change, for the 1,165 outfalls whose call list was otherwise unchanged: 341 outfalls changed clocks on 1,676 river rows (1,335 from "ok" to the lake warning, 341 from the pool wording to the combined one), plus the buyer rows that inherit them (21,385 rows in all). Every Asheboro clock is unchanged. With the 54 outfalls that the basin filter's gap bridging reconnected (segments.md), 1,926 river rows across 391 outfalls carried the lake warning; with the whole basin (1,557 outfalls) it is 3,728 river rows across 726 outfalls, counted the same way.
