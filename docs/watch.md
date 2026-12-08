# Reported upstream: the overflow watch

`web/watch.html` is for a water system looking upstream at its own sources. It reads NC DEQ's public overflow reports, routes the ones it can to a reach of the Cape Fear, and shows where that reach's water goes: to which intakes, and to the systems that buy water from them. A row is where that reach's water goes, by the river and the sale records. It is not a finding about anyone's water.

## The default view: reported in 90 days

With no `?watch=`, the page opens on every routed report in the copy on screen that is upstream of a drinking water intake, largest reported volume first. In the copy read 2026-11-28 the header reads:

> At least eight reported overflows in 90 days of DEQ reports were upstream of a drinking water intake

The count is the row count of `watch_lists` on that copy, spelled out up to ten. The line under it gives the copy's own window (the first and last start date in it, Aug 31 to Nov 26, 2026 here) and the date it was read, so after "Refresh from DEQ" the header and that line describe the live copy instead. "At least" because the page routes only reports whose record gives a stream index; the others are listed under "Reports in this copy that are not routed".

Each row gives DEQ's record number, the start date, the stream and county as DEQ files them, the volume as reported, the systems on that report's call list, and a link, "Open the call list", to `./?start=pin:<lat>,<lon>` at the report's own point. The volume cell uses DEQ's two estimates, the fields DEQ labels "Estimated Total Incident Volume (Gallons)" and "Estimated Volume Reaching Surface Water (Gallons)": for 202601587, "58,000 gal total, 58,000 gal reaching surface water". The call list cell splits the systems into those with an intake downstream and those that buy water from them: for 202601587, "33 systems: 7 with an intake downstream, 26 that buy water from them".

Under the table a dark bar, "Relate computed this table: one statement over the 8 routed reports' reaches, 8 rows in N ms", opens the statement. The row count and the milliseconds are measured on that load. The statement is shown with the reports' reaches written in as a list, so it needs no parameters and pastes into the Edit tab on the call list page.

## Since the seal

Above the 90-day table sits `<section id="since" data-seal-date="">`. While that attribute is empty, the section is hidden and the page makes no request for it (`tools/check_watch.py` checks that nothing asks DEQ's feed). On stamp day `tools/seal.mjs` writes the seal date into it, the one `data-seal-date` in the file. From then on the section reads DEQ's feed itself, once per view, with the same keyless query and fields as "Refresh from DEQ", and routes those reports for itself; the 90-day table keeps the committed Nov 28 copy.

The reports that started on a day (ET) after the seal and are upstream of an intake are checked by `web/sinceseal.js` against `data/seal.json`: the graph, the two call-list statements and the relate-wasm version must match the sealed ones, and each report's reach list is hashed as the seal hashed it and shown beside the sealed hash. The section says one of:

- "N reported overflows that started after <seal> were upstream of a drinking water intake", with "From DEQ's feed as read <time>. Each call list below comes from a graph sealed on <seal>, before the report was filed." and a link to `docs/proof.md`. Each row gives the record, start date, stream and county, the volume as reported, the systems on the call list from the report's point, and "its reach's list <12 hex>, sealed <12 hex>: matched" (or "not matched"), with the full hashes in a title. A row adds "Call list from the report's point: N systems; sealed list for its reach: M." only when those counts differ.
- "No report that started after <seal> has been upstream of a drinking water intake, in DEQ's feed as read <time>."
- "This page's <input> doesn't match the seal (sealed <x>, here <y>), so no list here is checked against it.", when an input differs; no table.
- "The graph was sealed <seal>. DEQ's feed didn't answer just now, so reports since then aren't listed; Refresh from DEQ to try again.", when the read fails or takes over 20 s.

`tests/web/watch_since.test.mjs` pins each of those lines and the row, and, when `web/sinceseal.js` is in the tree, runs the whole path on a provisional Nov 8 seal with the committed copy standing in for the live read: every input and every reach list matches, and a changed relate-wasm version gives the mismatch line.

## One system: `?watch=<pwsid>`

`watch.html?watch=<pwsid>` lists the routed reports upstream of one system's sources: its own intake, or a seller's up to three permanent sales away. Each row gives DEQ's record number, when the overflow started, the stream and county, the volume as reported, the river km above the intake, the hours at mean annual flow, and a link to the call list from that report's point. In the 2026-11-28 copy, `?watch=NC0465010` (CFPUA-Wilmington) has 8 rows and `?watch=NC0343045` (Harnett Regional Water) has 4. A link at the top, "All reports upstream of an intake", goes back to the default view.

## Where the reports come from

`tools/watch_snapshot.py` makes one query to DEQ's Survey123 layer of reported discharges (the layer the Coats start cites) for reports that started in the last 90 days, and writes `web/data/reports.json`. The page shows that copy first; "Refresh from DEQ" makes the same keyless query from the browser. The feed also holds the names of the people who submitted and reported each record. Both requests name the fields they ask for and never those: `tests/web/watch_page.test.mjs` checks the script, the page module and the snapshot.

```sh
python3 tools/watch_snapshot.py
```

## Routing

The copy committed on 2026-11-28 holds 104 reports. A report is routed only when DEQ's own stream index puts it in the Cape Fear basin: index numbers starting 16- (Haw River), 17- (Deep River) or 18- (Cape Fear River), per 15A NCAC 02B .0311, the basin's schedule of classifications. A routed report snaps to the nearest reach within 2 km, as a dropped pin does.

That reach must then drain the way DEQ's index says: through the Haw River for 16-, the Deep River and not the Haw for 17-, neither for 18-. `DRAINS_THROUGH` in `web/watch.js` walks `FLOWS_TO` from each snapped reach and returns whether it passes a reach named Haw River or Deep River. In the store the Haw's last reach flows into the Deep's last reach, so a Haw-side reach passes both names. A report that fails is listed as not routed and gets no call list.

Of the 104: 8 are routed, 65 are indexed to another basin, 29 give no stream index, 1 has a Cape Fear index but no reach within 2 km, and 1 snaps across a divide inside the basin. That one is 202601713, filed on South Buffalo Creek (16-11-14-2, Haw side): its point is 216 m from a reach that drains to Bull Run and the Deep River, and 3.1 km from the nearest Haw-side reach. Of the 8 routed, 6 snap to a reach that drains through the stream DEQ names; the other 2 (Beartree Creek, Cedar Fork) are streams the store doesn't name, and their reaches drain on the side their index says.

## The statements and their tests

- `watch_lists` (`pipeline/queries.py`, copied to `agent/queries.json` and `web/data/queries.json`) takes the routed reports' reaches and returns, per report with an intake below, the systems with an intake downstream and the systems that buy water from them, over permanent sales up to three deep, as the call list counts them. `tests/web/watch.test.mjs` checks it and its pasteable literal form against `call_list_one_seg`, report by report, over every routed report in the Nov 28 fixture and the shipped copy, and pins the shipped copy's eight and the header.
- `watch_starts` takes the routed reports as starting points and walks the same edges as `upstream_of`: from the system out to its sellers over permanent sales, then from each report down `FLOWS_TO` to their intakes. The same test file checks it against `call_list_one_seg` from every routed report: for all 700 utilities, with emergency links off and on, a report is on a system's watch if and only if that report's call list has the system, at the same river km.
- `DRAINS_THROUGH` lives in `web/watch.js`. The test pins 202601713 as the only report, over the fixture and the shipped copy, whose reach drains to another side than its index.

## Gallery frame

`tools/gallery.py --only 16-reported` shoots the default view at 1440x960 and checks the header is on the page. It is `15-reported.png` in `~/Desktop/first-call-gallery-1.6/`.
