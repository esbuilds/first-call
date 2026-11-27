# Elk River 2014 replay

Date: 2026-11-18
Code: `pipeline/replay.py`, `pipeline/fetch.py` (three new fetchers), `tests/pipeline/test_replay.py`.
Run it: `.venv/bin/python -m pipeline.replay`. It reads only `data/raw/`, so it needs no network.

## What it is

The Cape Fear walk, run on a second river. It starts at the Freedom Industries tank on the Elk River (West Virginia, January 9, 2014), walks the downstream mainstem to the Ohio, and lists the drinking-water intakes it reaches in Kentucky. Each row is an intake system with its river km from the start and its hours at mean annual flow.

The walk is the same one the page runs for a dropped pin. The corridor is loaded into an in-memory Relate database (`relate.connect(":memory:")` in `replay.open_store`, nothing written to disk) with the same loader the Cape Fear store uses (`build_store.load_graph`). The query is `QUERIES["call_list_river_seg"]` from `pipeline/queries.py`, unchanged. The Python code builds the graph and takes the first row per system, nothing more.

## Sources

- NLDI downstream mainstem from comid 19325143, 1,400 km, 687 reaches: https://api.water.usgs.gov/nldi/linked-data/comid/19325143/navigation/DM/flowlines (cached as `data/raw/nldi_dm_19325143_1400km.geojson`).
- NHDPlus V2.1 attributes and geometry for those 687 comids, from the service and fields the Cape Fear store uses (cached as `data/raw/nhdplus_attrs_687_1a4b7f3e05d9.geojson`).
- Kentucky DOW Drinking Water System Intakes, 183 points: https://services3.arcgis.com/ghsX9CKghMvyYjBU/arcgis/rest/services/DOW_Drinking_Water_System_Intakes/FeatureServer/0 (cached as `data/raw/ky_surface_intakes.geojson`).
- Start pin and first numbers: `moonshots-night/real-world.md`, section A; the K6 kill test is in `moonshots-night/WAVE0-RESULTS.md`.

## Method

1. Load the 687 reaches and their edges with `pipeline.nhd`.
2. Snap the Kentucky intakes to the corridor reaches at 0.3 km with `pipeline.intakes.snap_intakes`, the pipeline default.
3. Merge reaches into segments with `pipeline.segments.merge_segments`, breaking at every snapped intake, so each intake is the last reach of its segment.
4. Load Seg, Intake and Utility nodes, and FLOWS_TO, DRAWS_FROM and OPERATES relationships, in the shape of the Cape Fear store.
5. Start from the segment that holds comid 19325143, with the offset to its end (`pin_offset`), and run the pin query. Keep the least-km path to each system.

A test checks the Relate walk against a plain Python walk of the reach chain. They agree within 0.01 km for every system.

## Result at 0.3 km (the default)

| System | Intake | River km | Hours at mean annual flow |
|---|---|---|---|
| KY0100011 (Ashland) | KY0100011-0071 | 185.6 | 86.1 |
| KY0450376 | KY0450376-0269 | 198.4 | 90.8 |
| KY0810275 | KY0810275-0043 | 326.7 | 140.6 |
| KY0590220 | KY0590220-0176 | 414.9 | 174.7 |
| KY0560258 (Louisville Water) | KY0560258-0786 | 626.7 | 253.5 |

Kentucky side only; Ohio, West Virginia and Indiana publish no intake points.

At 0.5 km, the tolerance the first spike used, the same walk lists three more systems: KY0510188 at 958.8 km, KY1130293 at 1,016.4 km and KY1130422 at 1,067.8 km. The count is therefore 5 at 0.3 km and 8 at 0.5 km. Any count published from this replay has to name its tolerance. This replay does not decide which tolerance is right.

## Comparison with USGS (km only)

Foreman and others (2015), https://pubs.usgs.gov/publication/70188370, sampled the Ohio River at Louisville, Kentucky, on January 17, 2014, "~630 km downriver from the spill." The walk puts Louisville Water's intake at 626.7 km, about 3 km short of that figure. The start reach is 1.17 km long, so the pin choice alone cannot move the result by more than that.

The comparison is on distance only. The hours are not compared with USGS (see Limits).

## Limits

- **Kentucky side only.** Ohio, West Virginia and Indiana publish no intake points, so no system on those banks appears. Every number from this replay carries "Kentucky side only; Ohio, West Virginia and Indiana publish no intake points."
- **The start is a hand-picked pin.** Comid 19325143 is an Elk River reach 1.17 km long, chosen as the spike's pin for the Freedom Industries tank. Its position against the tank has not been checked against the source coordinates.
- **The clock runs slow in high water.** The mean-flow clock gives 253.5 hours, 10.6 days, to Louisville. USGS sampled the chemical there on day 8 (January 9 to January 17). If the chemical arrived on that day, it moved faster than the mean-flow clock assumes, which would fit high water in January. This replay has no January flow data to confirm that. The hours are not a match, and they are not presented as one.
- **No sales chain.** Only intake systems are listed. No buyers, populations or Kentucky utility names are loaded. The Kentucky layer carries no SDWIS names or population.
- **Every intake is treated as permanent.** The Kentucky layer has no availability field, so `availability` is set to Permanent for all 183 points. Emergency-only intakes, if the state records any, are not separated.
- **No pool or lock clock.** The Cape Fear lock-and-dam list (`pipeline.segments.DAMS`) is specific to that river and has no effect here. Ohio River locks and dams are not modeled as pools; NHDPlus velocity is used as it stands.
- **Hop bound.** The page's query allows up to 200 segment hops. The walk to the farthest intake in the 0.5 km run fits within it. A longer corridor would need the bound raised.
- **Tolerance-dependent count.** Five systems at 0.3 km and eight at 0.5 km. Nothing here decides which is right.

Dropped: the arrival did not meet the pre-registered line.
