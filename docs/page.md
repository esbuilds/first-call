# The page in detail

Moved out of the README on 2026-11-28 so its first screens stay short. The words are unchanged.

## More on the page

The Asheboro story plays on its own; "Skip to the full list" jumps to the end. After it, press "Next" in the caption card six times for a walk through the features, or open `?tour=1`. `make demo` checks that the store and the page's data files are in the checkout and current, then serves `web/` on 127.0.0.1 only. If port 8000 is taken, run `make demo PORT=8001`. Ctrl+C stops it.

Also on the page, with no key:

- "Check a system": type Raleigh. No path, because Raleigh draws from the Neuse. A misspelled name, such as "Sanfrod", gets "Did you mean SANFORD, CITY OF?" as a button that checks it.
- "Include emergency connections" takes the count from 77 to 114 and shows why the default leaves those links out.

- Any number in the call list opens the query that produced it, with its run time. The drawer's Edit tab lets you change and rerun it, read-only.
- "What if this intake closed?" in an opened river row (click the row first): it marks that intake closed in the tab's own database, then lists the buyers left with no other permanent seller in SDWIS. Undo, or a reload, puts it back. Nothing outside the tab changes.
- Phone numbers are SDWIS administrative contacts, not duty lines. The page prints as a call sheet on two letter pages.
- Deep links: `?start=NC0003573002` opens an outfall (this one is Chemours Fayetteville Works), `?start=pin:35.405,-78.81` drops a pin on the Cape Fear near Lillington (33 systems downstream), and `?start=box:35.5,-80.3,36.4,-78.8` opens storm mode over the upper basin. Storm mode is also the "Storm: draw a box" button, or Shift-drag on the map: every major outfall in the box becomes a starting point of one statement, `call_list_many`, capped at 100 (the basin has 63 major outfalls). An open row rides in the URL as `&row=<pwsid>`, so `?start=NC0026123001&row=NC0410020` opens Oak Island's path.

The Asheboro story plays on its own; "Skip to the full list" jumps to the end. After it, press "Next" in the caption card six times for a walk through the features, or open `?tour=1`. `make demo` checks that the store and the page's data files are in the checkout and current, then serves `web/` on 127.0.0.1 only. If port 8000 is taken, run `make demo PORT=8001`. Ctrl+C stops it.

The strip under the header carries the answer and its proof. The 77 / 1,322,885 shows at first paint from a copy saved into the page at build time (`pipeline/saved_answer.py`; `tests/pipeline/test_saved_answer.py` fails if it drifts from the store), and the line under it reads "Checked in your browser: same 77 systems" only after relate-wasm returns the same PWSIDs. "River only" and "Include water sales" rerun `call_list_one` with `max_sales` 0 or 3: 10 systems with an intake on the river, 77 with the systems that buy from them, which then arrive one sale at a time. "Relate ran this" shows the statement's graph pattern, its rows and query time, and a Rerun button. Oak Island's path ends in one public source for its sale: the town's 2025 Local Water Supply Plan, "Town of Oak Island contract with Brunswick County to supply all water needs." `?pace=slow` plays the story at its old, slower pace for recording.

The page keeps answering with the network off. After one load, a service worker (`web/sw.js`) holds the page, `graph.json` and relate-wasm in the browser's cache, so a reload with wifi off rebuilds the same graph in the tab and reruns `call_list_one`: 77 systems and 1,322,885 people, with "Network off. Still answering: the graph and Relate are in this tab." in place of the line under the headline until the network is back. Rerun and other starts run the same way (Greensboro gives 78 and 1,330,651). The live choice under "Hours at" reads USGS and the NWS, so it needs the network and says so. Online, the worker fetches every file fresh before using its copy, so a redeploy is never served from the cache. `tools/check_offline.py` checks all of this in headless Chrome, and `tools/pages_rehearsal.py` runs it again under `/first-call/`.

## Communication drill

Cape Fear Public Utility Authority's [source water protection plan](https://www.deq.nc.gov/swppcape-fear-public-utility-authority/open) (dated 5/5/2023) sets, under Goal 3 on page 7, "Performance Metric: Development of a communication tree for the Cape Fear River." The drill tracks one part of that idea, who has acknowledged a message, on top of any call list: the panel under "Check a system" starts a drill on the list on screen, each row gets Called and Acknowledged, and one number says how many systems have not acknowledged the current message. It is a tracker. Nothing is sent from the page.

The rules, each checked in `tests/web/drill.test.mjs`:

- A system closes only on its own acknowledgment. Brunswick County acknowledging leaves Oak Island open, even though Oak Island buys water from Brunswick County.
- "Called" without "Acknowledged" leaves a system open. Recording the same mark twice writes nothing (one `MERGE` key per drill, revision, system and status); clicking a pressed button takes the mark back, for a mis-click.
- A new revision of the message reopens all 77, and the last revision's calls and acknowledgments don't carry over.
- The drill is saved in the browser after every change and comes back on reload. Export JSON and Import JSON move it between browsers; an imported file is checked field by field (revisions must run 1, 2, 3 with each superseding the one before, and its call list must run), and one that doesn't fit is refused before anything changes. A saved copy that won't restore stays saved, and the panel says so.

In the graph it is four labels next to the utilities:

```
(:Drill {label, query, params})-[:HAS]->(:Revision {n})
(:Revision)-[:SUPERSEDES]->(:Revision)                      // each new message
(:Attempt {status: 'called' | 'acknowledged'})-[:FOR_REVISION]->(:Revision)
(:Attempt)-[:TO]->(:Utility)
```

"Open now" is one statement: the drill's own call list (`call_list_one`, or the pin or storm statement it was started on) runs inside a `CALL { }` subquery, and the systems with an acknowledgment of the current revision are taken out. Click the number to see it in the Cypher drawer. In Node, on the Asheboro list, it takes about 30 to 34 ms warm, against about 30 ms for `call_list_one` alone; each Called or Acknowledged write takes under 2.1 ms (measured 2026-11-25, Apple silicon).

The drill's statements live in `web/drill.js`, not in `agent/queries.json`, and no agent template names these labels. The same test runs all five of the in-page agent's tools before and after a drill's writes and gets the same answers. The row buttons show only on the list the drill was started on; with emergency connections switched on, for example, the list is a different one (114 systems), so the buttons hide and the panel says where they show. The drill doesn't print.

## Tested on

macOS 26.6.2 (Apple silicon), headless Chrome 157, Python 3.12 for the pipeline and the system Python 3.9 for `make demo`, Node 23. A clean clone with every request to another host blocked plays through to 77 systems; one load is 28 requests, all to 127.0.0.1 (`sweep.json` and `zones.json` wait until the first call list is on screen). Every dated run, including the clean-machine checks and the sub-path check for GitHub Pages, is in [docs/tested-on.md](tested-on.md).
