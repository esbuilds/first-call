# The flow clock

**Decision (2026-11-25):** the river clock can run at the flows USGS gauges recorded, not only at mean annual flow. The store carries 11 Cape Fear gauges (Gauge nodes) and their daily discharge (Reading nodes) for July 1 to August 31, 2026 and October 26 to November 24, 2026; every segment is GAUGED_BY the first gauge downstream of it, or else the nearest upstream. `clock_at` (`clock_at_seg` for a pin) walks the same path as `call_list_one` and steps through it day by day.

## Method

NHDPlus gives each reach a travel time at mean annual flow (`TOTMA`), and that is the store's clock. Water moves slower when the river is low. Jobson (1996), *Prediction of traveltime and longitudinal dispersion in rivers and streams*, USGS Water-Resources Investigations Report 96-4013, eq. 12 (printed p. 14), gives the velocity of a spill's peak concentration as

    Vp = 0.094 + 0.0143 (D'a)^0.919 (Q'a)^-0.469 S^0.159 (Q / Da),   D'a = Da^1.25 sqrt(g) / Qa,   Q'a = Q / Qa

in SI units, fitted on 939 tracer measurements (R² 0.70). First Call uses only the ratio: a segment's hours at a day's flow are its mean-flow hours times Vp(Qa) / Vp(R·Qa), where R is that day's discharge at the segment's gauge over the gauge's long-term mean (NWIS annual statistics) and Da and Qa are the gauge's. So NHDPlus keeps the reach-by-reach shape of the clock, and the gauges say how much slower or faster the whole river is running. S is fixed at 10⁻³: between 10⁻⁴ and 10⁻² the answer moves under 8 percent (kill test, 2026-11-25).

The clock steps: the water reaches each segment at some hour t after 00:00 on the start date, and that segment's factor is its gauge's factor on day ⌊t / 24⌋. Past the last reading the last factor holds, which is what "November 24's flow, if it holds" means. Holding one day's flow is not enough for a past event: on the Elk River replay, January 9's flows held constant give 9.6 to 10.4 days to Louisville, and stepping through the days that followed gives 8.1.

## Checked

- **Elk River 2014 (the gate).** In the replay's in-memory Relate store, `clock_at_seg` from the Freedom Industries reach at the January 9 to 31, 2014 flows puts Louisville Water's intake at 195.1 h, 8.1 days. USGS first measured the chemical there about day 8; mean flow says 10.6 days. Nothing was fitted to this answer. (`test_elk_river_gate_louisville_near_usgs_day_8`.)
- **An oracle.** A plain-Python walk over `graph.json`, with no Relate, gives the same hours as `clock_at` from Asheboro for every intake, at July 10 and November 24 flows. (`test_clock_at_matches_the_call_list_and_a_python_oracle`.)
- **The mean-flow hours** `clock_at` returns are `call_list_one`'s, row for row.

## Limits, said on the page and here

- Eq. 12 is a regression, mostly on flows well above the Cape Fear's drought lows. Very low R is an extrapolation.
- One gauge stands for every segment assigned to it. Tributaries take the factor of the first gauge downstream of them.
- 1,489 of 6,521 segments have no gauge on either side (mostly tidal reaches and creeks below the lowest gauges). Tidal rows have no clock anyway; a timed path through one of the rest shows "no flow estimate".
- It is the arrival of the peak of a single release. A discharge that lasted days arrives over days.
- Fayetteville (02104000) has no daily values and Northeast Cape Fear near Burgaw (02108566) no annual statistics, so neither is a gauge here.

## Data

`pipeline/flow.py` fetches each gauge's NLDI comid, NWIS site record (drainage area, coordinates), annual mean discharge and daily discharge for the windows, cached under `data/raw/usgs/`. A day a gauge didn't report carries the last day it did (`filled: true` on the Reading). USGS daily values for 2026 are provisional.
