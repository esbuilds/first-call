# Reported upstream: the overflow watch

`web/watch.html?watch=<pwsid>` lists NC DEQ's public overflow reports upstream of one water system's sources: its own intake, or a seller's up to three permanent sales away. Each row gives DEQ's record number, when the overflow started, when the record entered DEQ's feed, the stream and county, the volume, the river km above the intake, the hours at mean annual flow, and a link to the call list from that report's point. A row is where that reach's water goes, by the river and the sale records. It is not a finding about anyone's water.

## Where the reports come from

`tools/watch_snapshot.py` makes one query to DEQ's Survey123 layer of reported discharges (the layer the Coats start cites) for reports that started in the last 90 days, and writes `web/data/reports.json`. The page shows that copy first; "Refresh from DEQ" makes the same keyless query from the browser. The feed also holds the names of the people who submitted and reported each record. Both requests name the fields they ask for and never those: `tests/web/watch_page.test.mjs` checks the script, the page module and the snapshot.

```sh
python3 tools/watch_snapshot.py
```

The copy committed on 2026-11-28 holds 104 reports. A report is routed only when DEQ's own stream index puts it in the Cape Fear basin: index numbers starting 16- (Haw River), 17- (Deep River) or 18- (Cape Fear River), per 15A NCAC 02B .0311, the basin's schedule of classifications. 9 are routed; 65 are indexed to another basin, 29 give no stream index, and 1 has a Cape Fear index but no reach within 2 km. A routed report snaps to the nearest reach within 2 km, as a dropped pin does.

## One statement

`watch_starts` takes the routed reports as starting points and walks the same edges as `upstream_of`: from the system out to its sellers over permanent sales, then from each report down `FLOWS_TO` to their intakes. `tests/web/watch.test.mjs` checks it against `call_list_one_seg` from every routed report: for all 700 utilities, with emergency links off and on, a report is on a system's watch if and only if that report's call list has the system, at the same river km.

## When a record exists

State law asks the owner of a discharge of 1,000 gallons or more to report it "no later than 24 hours after the owner or operator has determined that the discharge has reached the surface waters" (G.S. 143-215.1C(a1)). The page computes, from the copy on screen, how many hours the routed reports that started after DEQ loaded the layer in bulk (Nov 1, 2026) took to enter the feed. In the 2026-11-28 copy, its 3 such reports took 22 to 26 hours. Reports that started before the bulk load carry the load's time, so the page shows "in DEQ's Nov 1 bulk load" for them instead of a time.

The river can pass the nearest intakes below a report before DEQ's record of it exists. A record is most use to systems further down the river and to the buyers behind them.
