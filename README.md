# First Call

Open it in a browser, with nothing to install: [esbuilds.github.io/first-call](https://esbuilds.github.io/first-call/). Deep links: [Asheboro](https://esbuilds.github.io/first-call/?start=NC0026123001) (77 systems), [Chemours Fayetteville Works](https://esbuilds.github.io/first-call/?start=NC0003573002) (14 systems), [a pin on the Cape Fear near Lillington](https://esbuilds.github.io/first-call/?start=pin:35.405,-78.81) (33 systems), [the November 16 diesel spill in Greensboro's North Buffalo Creek](https://esbuilds.github.io/first-call/?start=pin:36.08587,-79.79704) (78 systems), [the November 22 sewer overflow to Thorntons Creek at Coats](https://esbuilds.github.io/first-call/?start=pin:35.40662,-78.68063) (33 systems) and [storm mode over the upper basin](https://esbuilds.github.io/first-call/?start=box:35.5,-80.3,36.4,-78.8) (29 major outfalls at once, 86 systems).

1.3 million people are served by water systems fed by the river below one NC outfall. The state's notice named 10. Following the river and the pipes finds 77.

Judges: [four clicks](#run-it), [open the store with the relate CLI](#explore-the-store-with-relate), [how Relate is used](#how-relate-is-used).

The strongest check to rerun: `.venv/bin/pytest -q tests/pipeline/test_oracle.py` compares a plain-Python breadth-first walk of `web/data/graph.json`, with no Relate and no Cypher, against `call_list_one`'s river systems, buyers and summed people served for all 759 non-stormwater outfalls (as `web/data/sweep.json` records them; `tests/pipeline/test_sweep.py` pins that file to the store), and checks that the walk from Asheboro names exactly the ten systems in DEQ's notice. It needs only pytest and the committed files, and runs in under a second.

Oak Island buys water from Brunswick County, which draws from the Cape Fear. It is downstream of the Asheboro outfall, and no river map shows it. First Call finds towns like it.

What the graph does here: one Cypher statement, `call_list_one`, builds the whole list. It walks the river from the outfall (`FLOWS_TO`, up to 200 reaches), follows water sales up to three deep (`BUYS_FROM`, 0 to 3), and returns the exact path behind every row. Relate runs that statement in your browser tab, and the "Relate ran this" box shows its pattern, rows and milliseconds. In SQL, each leg would be a recursive query that builds its own path.

Checked against outside sources: from public data alone, the river walk returns the same ten systems the state's notice names. Replayed on the 2014 Elk River spill (Kentucky side only), it puts Louisville at river km 627, where USGS measured the chemical about 630 km downriver. At that January's flows the flow clock reads 8.1 days to Louisville; USGS first detected the chemical there about day 8.

![First Call with the Asheboro story finished (77 systems, 1,322,885 people) and Oak Island's row open: its path from the outfall and the reach_check_row statement that proves it](docs/img/first-call.png)

## Where each criterion is answered

| Criterion | Where to look | A test that pins it |
|---|---|---|
| Relate and connected context (30) | [How Relate is used](#how-relate-is-used). One Cypher statement, `call_list_one`, walks the river over `FLOWS_TO` and then up to three `BUYS_FROM` sales; `upstream_of` runs the same edges backwards from a town, `call_list_many` from many outfalls at once, and the Plan button shows Relate's own `PROFILE` tree for each. | `test_call_list_one_counts_the_77`, `test_upstream_of_oak_island_is_the_call_list_flipped` (tests/pipeline/test_hero.py) |
| Functionality and completeness (25) | [Run it](#run-it). The hosted page or `make demo`, with no install and no key; any outfall, pin or storm box opens from a link. "Hours at" reruns every clock at the flows 11 USGS gauges recorded: Sanford is 285 h at July 10's, not 110. A plain-Python walk with no Relate agrees with the Cypher on all 759 outfalls. | `test_oracle_agrees_with_the_cypher_sweep_on_every_outfall` (tests/pipeline/test_oracle.py); `test_sanford_at_july_flows` (tests/pipeline/test_flow.py) |
| Usefulness (20) | [What each row may claim](#what-each-row-may-claim). 77 systems in arrival order with river km, hours, people served and an SDWIS contact, printable as a call sheet. It isn't one bad day: 609 of the 610 outfalls that reach an intake also reach towns off the river. [Five DEQ notices, replayed](#five-deq-notices-replayed): every system they name is on the list. A [communication drill](#communication-drill) tracks who has acknowledged a message, on any list; nothing is sent. | `test_sweep_numbers` (tests/pipeline/test_sweep.py); `test_every_named_system_is_a_river_intake_on_the_list` (tests/pipeline/test_notices.py); "drill: each system closes only on its own acknowledgment..." (tests/web/drill.test.mjs) |
| Documentation and reproducibility (15) | [The numbers](#the-numbers-and-where-each-one-comes-from) maps every figure to its query and its test. [Rebuild and test](#rebuild-and-test) rebuilds the store from public data; decision records are in `docs/decisions/`. | `test_counts_in_graph_json_match_the_store` (tests/pipeline/test_build_store.py) |
| Creativity (10) | [What it does, and why](#what-it-does-and-why). A 50-mile circle holds 2 of the 10 notice systems; the river walk finds all ten, then the path leaves the river for the towns that buy the water. | `test_louisville_water_is_at_river_km_626_7` (tests/pipeline/test_replay.py) |
| AI and agentic capabilities (not scored on its own) | [The agent](#the-agent-optional-needs-a-key-or-a-claude-client-and-network). Five tools run the same templates in the tab, and Relate's MCP server gives Claude Desktop or Claude Code the store; the graph checks every system an answer names and marks it "path" or "no path in the graph". With no key, recorded questions replay their tool calls in the tab (no recording is committed yet). | "checkClaims: Oak Island has a path at river km 357.7 via Brunswick County, Raleigh has none" (tests/web/agent.test.mjs) |

<!-- HELD (lane A, contract A2): the "AI and agentic capabilities" row above is filled. Still to do once a recording is committed: add a ?ask=<id> replay link to the link line at the top of this file, and drop "no recording is committed yet" from the row. web/data/runs/index.json is [] today, so no link is claimed. -->
<!-- LANE-B PLACEHOLDER (eval, contract B1): the "With and without Relate" table row goes here, as the last row of the table above. Add it only after eval/results/ exists and passes its pre-registered line. -->
<!-- REPORTED-UPSTREAM PLACEHOLDER: a "Reported upstream" list goes under "How Relate is used" once the issue URLs exist (see the marker there). -->

Built for the Relate by Neo4j Hackathon. The committed Relate store is `store/first-call.rl`. relate-wasm can't open `.rl` bytes, so the page rebuilds the same graph in its tab from `web/data/graph.json`, which `make store` writes from the same build (docs/decisions/wasm.md). NLDI places each outfall on a reach once, at build time. Every walk after that is Cypher over the Relate store. The page works offline with no keys; the one exception is the live choice under "Hours at", which reads USGS and the NWS only when picked.

## Run it

You need `git`, `make`, `python3` (3.9 or later, tested with 3.9.6, the one macOS ships) and a current browser. Nothing gets installed, no key is needed, and nothing the page loads comes from outside your machine.

```sh
git clone https://github.com/esbuilds/first-call.git first-call
cd first-call
make demo
```

Then open http://127.0.0.1:8000/. The answer, 77 systems, is on screen at once, and the map plays the river walk for about ten seconds (or press "Skip to the full list"). Then click four things:

1. The 77 in the counter. The Cypher drawer opens on `call_list_one`, the one statement behind the whole list: the river walk over `FLOWS_TO`, then up to three `BUYS_FROM` sales, in arrival order.
2. "Plan" in that drawer: relate-wasm runs the statement again as `PROFILE` and draws its operator tree.
3. Scroll to row 7, Brunswick County Water System, and open "+5 buyers" on that row (row 4, Dunn, has a "+5 buyers" too; Oak Island isn't under it). Then click Oak Island's row. Its path opens, outfall to river km to intake to utility to each sale, with `reach_check_row`, the statement that proves it.
4. "What's upstream of this tap?" under that path: the same edges, backwards, to 609 permitted outfalls upstream.

Also on the page, with no key:

- "Check a system": type Raleigh. No path, because Raleigh draws from the Neuse.
- "Include emergency connections" takes the count from 77 to 114 and shows why the default leaves those links out.

- Any number in the call list opens the query that produced it, with its run time. The drawer's Edit tab lets you change and rerun it, read-only.
- "What if this intake closed?" in an opened river row (click the row first): it marks that intake closed in the tab's own database, then lists the buyers left with no other permanent seller in SDWIS. Undo, or a reload, puts it back. Nothing outside the tab changes.
- Phone numbers are SDWIS administrative contacts, not duty lines. The page prints as a call sheet on two letter pages.
- Deep links: `?start=NC0003573002` opens an outfall (this one is Chemours Fayetteville Works), `?start=pin:35.405,-78.81` drops a pin on the Cape Fear near Lillington (33 systems downstream), and `?start=box:35.5,-80.3,36.4,-78.8` opens storm mode over the upper basin. Storm mode is also the "Storm: draw a box" button, or Shift-drag on the map: every major outfall in the box becomes a starting point of one statement, `call_list_many`, capped at 100 (the basin has 63 major outfalls).

The Asheboro story plays on its own; "Skip to the full list" jumps to the end. After it, press "Next" in the caption card six times for a walk through the features, or open `?tour=1`. `make demo` checks that the store and the page's data files are in the checkout and current, then serves `web/` on 127.0.0.1 only. If port 8000 is taken, run `make demo PORT=8001`. Ctrl+C stops it.

The strip under the header carries the answer and its proof. The 77 / 1,322,885 shows at first paint from a copy saved into the page at build time (`pipeline/saved_answer.py`; `tests/pipeline/test_saved_answer.py` fails if it drifts from the store), and the line under it reads "Checked in your browser: same 77 systems" only after relate-wasm returns the same PWSIDs. "River only" and "Include water sales" rerun `call_list_one` with `max_sales` 0 or 3: 10 systems with an intake on the river, 77 with the systems that buy from them, which then arrive one sale at a time. "Relate ran this" shows the statement's graph pattern, its rows and query time, and a Rerun button. Oak Island's path ends in one public source for its sale: the town's 2025 Local Water Supply Plan, "Town of Oak Island contract with Brunswick County to supply all water needs." `?pace=slow` plays the story at its old, slower pace for recording.

## Explore the store with Relate

The committed store is `store/first-call.rl`, a Relate bundle. The page reads its own copy of the graph in the tab. The `relate` CLI opens the store file itself, and `--read-only` writes nothing and checkpoints nothing. Install the CLI with `curl -sSfL https://relatedb.ai/install.sh | bash`, then run these from the repo root. The store needs CLI 1.1.0 or later (it is written by relate-db 1.1.0); `tests/pipeline/test_readme_commands.py` runs every command below against the committed store and checks the output shown (last on CLI 1.3.0, 2026-11-26).

```sh
# Node counts by label
relate -d store/first-call.rl --read-only --mode table -c "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS nodes ORDER BY nodes DESC"
```

```text
+------------+-------+
| label      | nodes |
+------------+-------+
| "Seg"      | 6521  |
| "Outfall"  | 1557  |
| "Permit"   | 1522  |
| "Facility" | 1365  |
| "Reading"  | 1012  |
| "Utility"  | 700   |
| "Intake"   | 185   |
| "Gauge"    | 11    |
| "Notice"   | 1     |
+------------+-------+
```

```sh
# The ten river systems below the Asheboro outfall (the river walk, without buyers)
relate -d store/first-call.rl --read-only --mode table -c "MATCH (o:Outfall {id: 'NC0026123001'})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN DISTINCT u.pwsid AS pwsid, u.name AS name ORDER BY name"
```

```text
+-------------+-------------------------------------+
| pwsid       | name                                |
+-------------+-------------------------------------+
| "NC5009012" | "BLADEN BLUFFS WATER SYSTEM"        |
| "NC0410045" | "BRUNSWICK COUNTY WATER SYSTEM"     |
| "NC0465010" | "CFPUA-WILMINGTON"                  |
| "NC0343010" | "DUNN, CITY OF"                     |
| "NC0326010" | "FAYETTEVILLE PUBLIC WORKS COMM"    |
| "NC0424820" | "GLOBAL CELLULOSE FIBER-RIEGELWOOD" |
| "NC0343045" | "HARNETT REGIONAL WATER"            |
| "NC7071011" | "PENDER COUNTY UTILITIES"           |
| "NC0353130" | "PILGRIM'S PRIDE WATER SYSTEM"      |
| "NC0353010" | "SANFORD, CITY OF"                  |
+-------------+-------------------------------------+
```

```sh
# The full call list in one statement: 77 systems and 1,322,885 people
relate -d store/first-call.rl --read-only --mode jsonl --param start_id=NC0026123001 --param include_emergency=false --param max_sales=3 -c "$(python3 -c 'import json; print(json.load(open("web/data/queries.json"))["call_list_one"])')" | python3 -c 'import json, sys; rows = [json.loads(l) for l in sys.stdin if l.startswith("{")]; print(len(rows), "systems,", format(sum(r["people"] or 0 for r in rows), ","), "people")'
```

```text
77 systems, 1,322,885 people
```

```sh
# The July 22, 2026 DEQ notice and the ten systems it names
relate -d store/first-call.rl --read-only --mode table -c "MATCH (n:Notice {id: 'deq-2026-07-22-asheboro'})-[:NAMED]->(u:Utility) RETURN n.date AS date, u.name AS named ORDER BY named"
```

```text
+--------------+-------------------------------------+
| date         | named                               |
+--------------+-------------------------------------+
| "2026-07-22" | "BLADEN BLUFFS WATER SYSTEM"        |
| "2026-07-22" | "BRUNSWICK COUNTY WATER SYSTEM"     |
| "2026-07-22" | "CFPUA-WILMINGTON"                  |
| "2026-07-22" | "DUNN, CITY OF"                     |
| "2026-07-22" | "FAYETTEVILLE PUBLIC WORKS COMM"    |
| "2026-07-22" | "GLOBAL CELLULOSE FIBER-RIEGELWOOD" |
| "2026-07-22" | "HARNETT REGIONAL WATER"            |
| "2026-07-22" | "PENDER COUNTY UTILITIES"           |
| "2026-07-22" | "PILGRIM'S PRIDE WATER SYSTEM"      |
| "2026-07-22" | "SANFORD, CITY OF"                  |
+--------------+-------------------------------------+
```

```sh
# The flip: permitted outfalls upstream of Oak Island's water, counted with no paths bound (0.07 s)
relate -d store/first-call.rl --read-only --mode table --param pwsid=NC0410020 --param include_emergency=false -c "$(python3 -c 'import json; print(json.load(open("web/data/queries.json"))["upstream_count"])')"
```

```text
+----------+-------+
| outfalls | major |
+----------+-------+
| 609      | 46    |
+----------+-------+
```

```sh
# Every river reach grouped by the call list downstream of it: one line per distinct list (1.6 s)
relate -d store/first-call.rl --read-only --mode jsonl -c "$(python3 -c 'import json; print(json.load(open("web/data/queries.json"))["call_zones"])')" | wc -l
```

```text
      19
```

```sh
# The flow clock: hours to the first three river systems at the flows USGS recorded from July 10, 2026, against mean annual flow
relate -d store/first-call.rl --read-only --mode jsonl --param start_id=NC0026123001 --param date='"2026-07-10"' -c "$(python3 -c 'import json; print(json.load(open("web/data/queries.json"))["clock_at"])')" | head -3
```

```text
{"pwsid":"NC0353130","intake":"NC0353130-S01","river_km":115.07,"hours":85.17819999999999,"hours_at":226.90101356999998,"gauges":["Deep River at Ramseur","Deep River at Moncure"]}
{"pwsid":"NC0353010","intake":"NC0353010-S01","river_km":149.726,"hours":109.9375,"hours_at":284.53980103,"gauges":["Deep River at Ramseur","Deep River at Moncure","Cape Fear River at Lillington"]}
{"pwsid":"NC0343045","intake":"NC0343045-S01","river_km":174.42499999999998,"hours":122.87700000000001,"hours_at":308.62753857999996,"gauges":["Deep River at Ramseur","Deep River at Moncure","Cape Fear River at Lillington"]}
```

The third command onward are the page's own statements, from `web/data/queries.json`. `--param` values are read as JSON, so `include_emergency=true` turns on the emergency links, `max_sales=0` gives the page's "River only" list (10 systems; the page's default is 3) and a date needs its quotes (`date='"2026-07-10"'`).

**The what-if, in a real transaction.** relate-wasm has no transactions (`BEGIN` is a parse error, and the JS API has no commit or rollback), so the page sets a flag and offers Undo. The Python package is DB-API 2.0, so `pipeline/whatif.py` runs the same two templates inside one transaction on a temporary copy of the store. It closes the intake, reads the stranded buyers from the uncommitted write, rolls back, and reads again to show the write is gone. It needs the venv from "Rebuild and test".

```sh
.venv/bin/python -m pipeline.whatif NC0353010
```

```text
Inside one transaction: closed NC0353010-S01 of NC0353010.
  NC0319025  GOLDSTON-GULF SANITARY DIST  people 1187  depth 1
  NC0353015  BROADWAY, TOWN OF  people 1783  depth 1
  NC0353101  CAROLINA TRACE WATER SYSTEM  people 4516  depth 1
  NC4019010  CHATHAM CO-ASBURY  people 1540  depth 1
4 buyers with no other permanent seller in SDWIS, 9,026 people served.
Rolled back: closed flags now [False], stranded 0. The committed store was never opened for writing.
```

**Over Bolt, with the official Neo4j driver.** `relate serve` puts the same store on Bolt, read-only. The Neo4j Python driver 5.x refuses a server that doesn't identify as Neo4j, so pass `--bolt-identity`. Pass `--auth` too: without it, `serve` writes a generated token file next to the store.

```sh
relate serve --database store/first-call.rl --read-only --bolt 7687 --bolt-identity Neo4j/5.26.0 --auth neo4j:firstcall
```

```python
from neo4j import GraphDatabase  # pip install neo4j (tested with 5.28.8)

with GraphDatabase.driver("bolt://127.0.0.1:7687", auth=("neo4j", "firstcall")) as driver:
    rows, _, _ = driver.execute_query(
        "MATCH (n:Notice)-[:NAMED]->(u:Utility) RETURN n.date AS date, count(u) AS named")
    print(rows[0]["date"], rows[0]["named"])
```

```text
2026-07-22 10
```

## Open it in Neo4j's tools

Two ways to look at the store with nothing but the `relate` CLI (install line above), and no clone. Both load `store/first-call.rl` straight from GitHub at a fixed commit, so the bytes you query are the ones the tests ran on.

**Query it from its URL.** `--load` fetches the store into memory, read-only, and runs the statement. This one is the river walk: the ten systems with an intake below the Asheboro outfall.

```sh
STORE=https://raw.githubusercontent.com/esbuilds/first-call/PUBLISH_COMMIT/store/first-call.rl
curl -sL "$STORE" | shasum -a 256   # sha256sum on Linux; should print PUBLISH_SHA256
relate --load "$STORE" --mode table -c "MATCH (o:Outfall {id: 'NC0026123001'})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN DISTINCT u.pwsid AS pwsid, u.name AS name ORDER BY name"
```

It prints the same ten rows as the river walk above, Bladen Bluffs to Sanford.

**See the call list as a graph in Neo4j Browser.** Serve the same store over Bolt, read-only, on your own machine:

```sh
relate serve --database :memory: --load "$STORE" --read-only --bolt 7687 --auth none --ws-allow-origin https://browser.neo4j.io
```

Then open [this Neo4j Browser link](https://browser.neo4j.io/?connectURL=bolt%3A%2F%2F127.0.0.1%3A7687&cmd=edit&arg=MATCH%20outfall%20%3D%20%28%3AOutfall%20%7Bid%3A%20%27NC0026123001%27%7D%29-%5B%3ADISCHARGES_TO%5D-%3E%28s0%3ASeg%29%0AMATCH%20intake%20%3D%20%28s%3ASeg%29%3C-%5B%3ADRAWS_FROM%5D-%28%3AIntake%29%3C-%5B%3AOPERATES%5D-%28u%3AUtility%29%0AMATCH%20river%20%3D%20ALL%20SHORTEST%20%28s0%29-%5B%3AFLOWS_TO%5D-%3E%7B0%2C200%7D%28s%29%0AMATCH%20sales%20%3D%20%28u%29%3C-%5B%3ABUYS_FROM%5D-%7B0%2C3%7D%28b%3AUtility%29%0AWHERE%20all%28l%20IN%20relationships%28sales%29%20WHERE%20l.availability%20%3D%20%27P%27%29%0A%20%20AND%20all%28x%20IN%20nodes%28sales%29%5B1..-1%5D%20WHERE%20x.active%29%0A%20%20AND%20%28size%28relationships%28sales%29%29%20%3D%200%20OR%20b.active%29%0ARETURN%20outfall%2C%20river%2C%20intake%2C%20sales). It fills in the connection and this statement:

```cypher
MATCH outfall = (:Outfall {id: 'NC0026123001'})-[:DISCHARGES_TO]->(s0:Seg)
MATCH intake = (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH river = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
MATCH sales = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(sales) WHERE l.availability = 'P')
  AND all(x IN nodes(sales)[1..-1] WHERE x.active)
  AND (size(relationships(sales)) = 0 OR b.active)
RETURN outfall, river, intake, sales
```

Press Connect (leave the password empty; the server checks none), then Run. The graph shows 154 nodes (the outfall, 65 river reaches, 11 intakes and the 77 systems) and 161 relationships: the river from the outfall to each intake, then the permanent water sales out to every buyer. It's the page's call list (permanent sales, up to three deep), drawn instead of listed.

- Chrome asks once to let browser.neo4j.io reach devices on your local network, because the page is on the web and the server is on your machine. Allow it, or Connect fails with "Connection to instance failed". Checked on 2026-11-26 in Chrome 158 on macOS, headless, with that check switched off (a headless Chrome can't show the prompt), so the prompt itself wasn't seen. Safari and Firefox weren't checked.
- Without `--ws-allow-origin`, `serve` turns the Browser away. If port 7687 is taken (by a local Neo4j, say), pick another and change it in the link's `connectURL` too.
- From a clone, use `--database store/first-call.rl --read-only` in place of `--database :memory: --load "$STORE"`. Either way nothing is written: `tests/agent/test_serve_readonly.py` checks that a read-only serve has no write tool, refuses a `CREATE` and leaves the store's bytes unchanged.
- `python3 tools/check_neo4j_tools.py` runs this section's commands as written, in a fresh shell, and drives the link in Chrome.

## What it does, and why

On July 22, 2026, NC DEQ announced that the City of Asheboro's wastewater treatment plant measured 2,010 parts per billion of 1,4-dioxane, a likely human carcinogen, on July 10, and that it had notified downstream water systems. DEQ's safe level for the discharge is 22 ppb as a monthly average (the release: "the average monthly concentration of 1,4-dioxane in the Asheboro discharge safe for downstream water supplies is 22 ppb or less"). The release names ten systems, saying "including": Bladen Bluffs Water System, Brunswick County, Cape Fear Public Utility Authority, City of Dunn, Fayetteville PWC, Harnett Regional Water, International Paper Co., Pender County, Pilgrim's Pride Water System and City of Sanford.

Release: [DEQ notifies water systems of elevated 1,4-dioxane levels in Asheboro's wastewater](https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater) (NC DEQ, July 22, 2026).

The notice names ten. The release says "including," so DEQ may have called others. Working out that list today is a manual job. First Call does it as a graph walk: start at the permitted outfall, follow the river network downstream to every drinking-water intake below it, then leave the river and follow the pipe to every utility that buys water from those intakes, up to three sales deep. Each row has river km, hours of travel at mean annual flow, and people served.

From the Asheboro outfall the river walk returns the same ten systems the notice names, none missing and none added. The sales chain adds 67 more systems serving 516,036 more people that no river map shows.

Across the whole basin, 19 distinct call lists cover every reach with a water system downstream: a coordinator could print 19 sheets ahead of time. The page colors the river by which list each reach leads to.

First Call answers "who is downstream of this outfall." It does not say who caused anything, and it says nothing about concentrations at anyone's tap.

An outside check on the river walk, from another state: replayed on the 2014 Elk River spill (Kentucky side only; Ohio, West Virginia and Indiana publish no intake points), the same kind of Relate walk puts Louisville Water's intake at river km 626.7. USGS measured the chemical at Louisville about 630 km downriver. The mean-flow clock is slower than that river was in January high water. Details and limits are in docs/decisions/replays.md; `make replay` runs it from cached public data.

## The numbers, and where each one comes from

Every system count, people count, km and hour below is computed from the committed store (`store/first-call.rl`); the notice figures are quoted from the dated DEQ release. The tests named here check them, so `.venv/bin/pytest -q` and `npm test` fail if the store stops reproducing them. How tightly: system and people counts, buyers by depth, and which ten systems the river walk returns are exact. The tidal start, km 327.6, is checked to 0.05 km. River km and hours are checked against the spike's figures, not to the decimal shown: km to within 1% for Sanford, Fayetteville PWC, the Kings Bluff intake and International Paper, and hours to within 3% for Sanford and Fayetteville PWC (Sanford's 110 h is checked exactly in `npm test`). The other km and hours in the river table are what the store returns, and are not pinned by a test.

| From the Asheboro outfall (NC0026123001) | Systems | People | Query | Test |
|---|---|---|---|---|
| River walk only | 10 | 806,849 | `call_list_one`, river rows (`kind` is `intake`) | `test_asheboro_river_only` (tests/pipeline/test_hero.py) |
| Plus permanent buyers, up to 3 sales deep (the headline) | 77 | 1,322,885 | `call_list_one`, one statement (the page's call list) | `test_call_list_one_counts_the_77` (tests/pipeline/test_hero.py); JS: "callListOne matches callList in full" (tests/web/calllist.test.mjs) |
| Conservative | 47 | 1,069,372 | `call_list_one`, the `conservative` column | `test_call_list_one_counts_the_77` |
| Emergency links followed too (wrong, shown to explain the filter) | 114 | 2,319,049 | `call_list_one`, `include_emergency: true` | `test_call_list_one_counts_the_77` (114 systems); `test_emergency_toggle` (2,319,049, on the stitched walk that `call_list_one` matches); JS: "emergency toggle: 114 systems..." |

The 77 break down as the 10 river systems, 40 buyers one sale deep, 25 two deep and 2 three deep (`test_asheboro_with_buyers`).

### Starts

The page's preset starts. The two November starts come from inside the contest window. Each is a pin that snaps to the nearest NHDPlus reach, and the list is where that reach's water goes; it is not a finding that anyone downstream was affected. Counts are permanent sales only, pinned in `tests/web/pages.test.mjs` ("the README's deep links").

| Start | What happened | Source | Snaps to | Systems, people served |
|---|---|---|---|---|
| [Asheboro, July 2026](https://esbuilds.github.io/first-call/?start=NC0026123001) | 2,010 ppb 1,4-dioxane measured at the Asheboro WWTP outfall, July 10, 2026 | [NC DEQ release, July 22, 2026](https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater) | outfall NC0026123001 (a permitted outfall) | 77, 1,322,885 |
| [Greensboro, Nov 2026](https://esbuilds.github.io/first-call/?start=pin:36.08587,-79.79704) | About 205 gallons of diesel into North Buffalo Creek, Monday, Nov 16, 2026 | [WXII, Nov 17, 2026](https://www.wxii12.com/article/greensboro-buffalo-creek-diesel-spill-fisher-park-roads-closed/74456215) | reach 8890656, North Buffalo Creek | 78, 1,330,651 |
| [Coats, Nov 2026](https://esbuilds.github.io/first-call/?start=pin:35.40662,-78.68063) | Reported overflow (DEQ incident 202601886): a sanitary sewer overflow from Harnett County's collection system at 455 Fleming Road, Coats. About 900 gallons on Sunday, Nov 22, 2026, about 500 of them to Thorntons Creek; reported Nov 23. Modeled route from the nearest reach. | [NC DEQ incident record 202601886](https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/survey123_1766d0b5d5294b05a27751560c1f1f97_results/FeatureServer/0/query?where=objectid%3D3365&outFields=incident_number,program,county,municipality,waterbody,volume,volume_waterbody,start_date,report_date,latitude,longitude&returnGeometry=false&f=json) (Survey123 FeatureServer, objectid 3365; read 2026-11-26) | reach 8845551, unnamed, which runs to Thorntons Creek and the Cape Fear; Dunn's intake is first | 33, 804,864 |

The Coats pin is the record's point (35.406621, -78.680628) rounded to the five decimals a `?start=pin:` link carries, under a metre away. It is a reported incident, not a permitted outfall, and the route is modeled from the nearest reach. Its list matches the Lillington pin's (33 systems), because both enter the Cape Fear between Harnett Regional Water's intake and Dunn's. With Harnett's purchase from Dunn counted as permanent, as Harnett's 2025 plan lists it (see "Against the 2025 local water supply plans"), the Coats list would be 68 systems and 1,261,453 people served; the store follows SDWIS, which marks that link emergency. Ticking "Include emergency connections" is a different thing: it follows every emergency and seasonal link, Harnett's purchase from Dunn among them, and the Coats list grows to 94 systems and 1,781,440 people served (checked in the page on 2026-11-26).

Other numbers the page shows, each from the committed store or a dated release:

| Number | Value | Query or source | Test |
|---|---|---|---|
| Sanford's what-if: buyers left with no other permanent seller if Sanford's intake closed | 4 buyers, 9,026 people, all one sale from Sanford | `stranded_buyers` with `closed` set to Sanford (NC0353010) and `use_flags` false; the page's what-if runs the same template with the tab's flags | `test_stranded_buyers_of_sanford_are_the_direct_four` (tests/pipeline/test_hero.py) |
| Upstream of Oak Island (NC0410020): permitted outfalls above its water, which it buys from Brunswick County | 609 outfalls, 46 major; the nearest 7.8 river km above Brunswick County's intake; Asheboro's outfall among them | `upstream_count` gives the two counts the moment a row's path opens (about 25 ms: it binds no path); `upstream_of` with `pwsid` NC0410020 draws them on the page's "What's upstream of this tap?" (about 1.1 s). Placed outfalls that are not stormwater-only. Each outfall's km equals the km on its own `call_list_one` for Oak Island. Raleigh returns none: its source is outside this basin's graph. | `test_upstream_of_oak_island_numbers` and `test_upstream_of_oak_island_is_the_call_list_flipped` (symmetry over all 759 placed outfalls; tests/pipeline/test_hero.py); `test_upstream_count_is_upstream_of_without_paths` (all 700 utilities, both toggles); JS: "upstreamOf: Oak Island has 609 permitted outfalls upstream..." and "upstreamCount: Oak Island 609 outfalls, 46 major..." (tests/web/calllist.test.mjs) |
| Basin sweep: the call list from every placed outfall that is not stormwater-only | 759 outfalls swept; 610 reach a drinking-water intake; 609 of those also reach systems that buy from a river system, a median of 67 each. The one that reaches an intake and no buyer is NC0043796001, which reaches only Riegelwood's mill intake. | `sweep_all`, one statement over all 759 outfalls: `pipeline/sweep.py` writes `web/data/sweep.json` with it (`make store`; `python -m pipeline.sweep --check` reruns `call_list_one` 759 times and compares), the page states the sentence from that file, and "Run it in this tab" runs `sweep_all` in relate-wasm (about 0.6 s, down from about 23 s for 759 separate statements) and compares every outfall with the file. Permanent sales only. | `test_shipped_sweep_matches_a_rebuild_from_the_store`, `test_sweep_numbers`, `test_sweep_all_equals_the_call_list_one_loop_row_for_row` (tests/pipeline/test_sweep.py); `test_oracle_agrees_with_the_cypher_sweep_on_every_outfall` (a plain-Python walk, tests/pipeline/test_oracle.py); JS: "sweepRow in relate-wasm matches web/data/sweep.json..." (tests/web/calllist.test.mjs) |
| Storm mode over the upper basin, `?start=box:35.5,-80.3,36.4,-78.8` | 29 major outfalls as starting points; 86 systems, 1,793,911 people; Sanford first at 7.8 river km, from Cape Fear Steam Electric's outfall, reached from 23 of the 29. Over all 63 major outfalls, Sanford is still first at 7.8 km, reached from 24. | `call_list_many` with `ids` the major outfalls in the box: each system at the river km of its nearest starting point, with the count of starting points that reach it; buyers as in `call_list_one`. A what-if over the graph: no event is modeled. With one id it returns `call_list_one`'s rows. | `test_call_list_many_with_one_source_is_call_list_one` and `test_call_list_many_keeps_the_nearest_source_per_system` (tests/pipeline/test_hero.py); JS: "the README's storm link..." and "storm mode over every major outfall..." (tests/web/calllist.test.mjs) |
| Call-list zones: river reaches grouped by the call list downstream of them | 19 distinct call lists; 4,045 of 6,521 segments have a system downstream; Asheboro's list (77 systems, 1,322,885 people) is the list for 757 of them and 47 outfalls | `call_zones` (permanent sales); `pipeline/sweep.py` writes `web/data/zones.json` and the page's "Color the river by call list" draws it. Each placed outfall's zone holds exactly the pwsids its `call_list_one` returns. | `tests/pipeline/test_zones.py` (the set-equality gate over all 610 outfalls that reach an intake, and the pins); tests/web/zones.test.mjs |
| Louisville Water's intake, river km on the 2014 Elk River replay | 626.7 km | `pipeline/replay.py`, the walk in an in-memory Relate store (`make replay`). Kentucky side only; Ohio, West Virginia and Indiana publish no intake points. Distance only: no system or people counts for Kentucky. | `test_louisville_water_is_at_river_km_626_7` (tests/pipeline/test_replay.py) |
| Flow clock, Asheboro to Sanford's intake | 110 h at mean annual flow; 285 h (11.9 days) at the flows USGS recorded from July 10, 2026; 241 h if November 24's flow holds | `clock_at` with `date`: each segment's mean-flow hours times a Jobson (1996) factor for its gauge's flow that day, stepped day by day (docs/decisions/flowclock.md) | `test_sanford_at_july_flows` and `test_clock_at_matches_the_call_list_and_a_python_oracle` (tests/pipeline/test_flow.py); JS: "clockAt: Asheboro..." (tests/web/calllist.test.mjs) |
| Flow clock on the 2014 Elk River replay, Louisville | 8.1 days at the January 2014 flows, against USGS's first detection about day 8; 10.6 days at mean flow | `clock_at_seg` in the replay's in-memory Relate store, with the Kanawha at Charleston, Ohio at Greenup Dam and Ohio at Louisville gauges | `test_elk_river_gate_louisville_near_usgs_day_8` (tests/pipeline/test_flow.py) |
| Nodes and relationships in the store | 12,874 and 19,042 | `counts` in `web/data/graph.json`, written by `build_store` from the store | `test_counts_in_graph_json_match_the_store` (tests/pipeline/test_build_store.py) |

What the variants mean:

- **Headline (77 / 1,322,885).** Every active system that buys water from a river system over a permanent (`P`) link in SDWIS, up to three sales deep. A buyer reachable through several sellers is listed once, under the nearest seller.
- **Conservative (47 / 1,069,372).** The ten river systems plus the 37 direct buyers whose permanent sellers are all river systems from this walk (262,523 people). It drops buyers two or three sales deep, and direct buyers that also buy from a system outside this walk. Defined in docs/decisions/numbers.md.
- **Emergency (114 / 2,319,049).** Following SDWIS emergency (`E`) links as well. This is wrong for a call list: an emergency interconnect is normally closed, so those systems are not drinking this water on an ordinary day. Following them adds 37 systems, among them the City of Durham and Orange Water and Sewer Authority (`call_list_one` with `include_emergency`).

The river rows (from `call_list_one`, which matches the stitched `call_list` row for row; checked by `test_asheboro_river_only` and `test_clock_rules`):

| System | River km | Hours at mean annual flow | People (SDWIS) |
|---|---|---|---|
| Pilgrim's Pride Water System | 115.1 | 85 | 1,040 |
| City of Sanford | 149.7 | 110 | 48,350 |
| Harnett Regional Water | 174.4 | 123 | 121,885 |
| City of Dunn | 190.0 | 133 | 12,497 |
| Fayetteville PWC | 230.9 | 160 | 226,441 |
| Bladen Bluffs Water System | 275.4 | at least 188 (lock pools) | not reported |
| Brunswick County | 357.7 | no estimate, tidal | 151,357 |
| Cape Fear Public Utility Authority | 357.7 | no estimate, tidal | 212,227 |
| Pender County | 357.7 | no estimate, tidal | 32,302 |
| Global Cellulose Fiber-Riegelwood (named in the notice as International Paper Co.) | 368.7 | no estimate, tidal | 750 |

The 50-mile circle at the start of the story (query `radius_contrast`, test "reachCheck: no path to Raleigh... radiusContrast numbers" in tests/web/calllist.test.mjs): 51 NC surface-water intakes fall inside a 50-mile circle around the outfall, 2 of them are downstream of it, and 2 of the 10 notice systems are inside it.

**The two 609s are one set.** The basin sweep's "609 of those also reach systems that buy" and the 609 permitted outfalls upstream of Oak Island (`upstream_count`, 46 major) are the same 609 outfall IDs, and `upstream_of` for CFPUA (NC0465010) returns that set too. All but one of the 610 outfalls that reach an intake reach the river reach Brunswick County, CFPUA and Pender County share at river km 357.7, and those systems sell water, so each of the 609 has buyers. The exception, NC0043796001, enters below that reach and reaches only Riegelwood's mill intake. Test: `test_basin_609_and_upstream_609_are_the_same_outfalls` (tests/pipeline/test_audit.py), which compares the IDs, not the counts.

### Reading the numbers honestly

- **People are not "people drinking Cape Fear water."** 516,036 is people served by systems that buy from a river system. Some buyers also have their own intakes, wells or other sellers, so not all of their water comes from this river. Oak Island, for example, gets a blend of Brunswick County's Cape Fear River plant and its groundwater plant (see the outside checks below). That is why the page shows the conservative 47 / 1,069,372 next to the headline.
- **One population source.** Every population figure is SDWIS's, on every screen. EPA's service-area layer gives different numbers (the design spike on 2026-11-12 found CFPUA at 181,242 there against 212,227 in SDWIS), so it is not used for counts.
- **Bladen Bluffs reports 0 people in SDWIS.** The page shows "not reported," never "0 people," and the system still counts as one of the ten.
- **International Paper's intake is listed under its SDWIS name,** Global Cellulose Fiber-Riegelwood (PWSID NC0424820), with a note that the notice calls it International Paper Co.
- **Hours are at mean annual flow** (NHDPlus V2.1 `TOTMA`) unless "Hours at" picks a flow. Summer low flow is slower: on July 10, 2026 the Deep River at Moncure ran at about a fifth of its long-term mean, and the flow clock puts Sanford at 285 h, not 110. The flow clock is an estimate of the peak's arrival from a published regression, not a forecast; see docs/decisions/flowclock.md for its limits. A few small lake reaches above every intake (4.9 km in all) have no velocity in NHDPlus and are skipped in the hours sum, so hours are a slight underestimate.
- **The live choice under "Hours at" reads two public sources when it is picked, and only then.** Day 0 at each of the 11 gauges is the mean of the last 24 hours of USGS instantaneous discharge (provisional). The days after follow the National Weather Service forecast from `api.water.noaa.gov/nwps/v1`, applied as a change from the NWS's own latest flow at that gauge, because on 2026-11-25 the two agencies' flows at Lillington were 272 and 127 cfs at the same moment. Haw River near Moncure and Deep River at Ramseur have no NWS flow, so they hold today's flow; so does any gauge with no forecast that day, and every gauge after its last forecast day. The days go into the tab's graph as `Reading` nodes from today and run through the same `clock_at` statement; picking another choice removes them. The line under the selector says when the forecast was issued and how many gauges had one. It is an estimate at a flow forecast, not a forecast of when anything arrives. `tests/web/nwps.test.mjs` holds the JavaScript factor to the Python one on all 1,012 stored readings and runs the whole path on responses saved on 2026-11-25; `make tour` runs it in the browser with those responses and with USGS answering 503.
- **The gauges are on the map while a flow is picked:** 11 triangles, filled where the shown list's clock crosses that gauge's reaches, each with that day's flow as a share of its long-term mean.
- **Lakes and reservoirs get a warning.** Lake reaches with no NHDPlus velocity count no time at all, so when a path has more than 5 km of them (`MISSING_KM_WARN` in `pipeline/queries.py`), the row reads "at least N hours at mean annual flow; X km of lake or reservoir have no NHDPlus velocity". From South Durham WRF, for example, Sanford is 52.4 km away and 29.3 km of that is New Hope Creek, Jordan Lake and Haw River reaches with no velocity, so it reads "at least 19 hours" (`test_reservoir_path_gets_a_warning`). Asheboro's 4.9 km stays under the threshold, so its rows keep the clocks in the table above (the tidal rows also cross lake and tidal reaches with no velocity, but the tide comes first and they get no estimate). A path past a lock pool with more than 5 km of lake gives both reasons, joined by ", and ". Across the 1,557 outfalls in the store, 3,728 river rows (from 726 outfalls) carry the lake warning.
- **Tidal water gets no clock.** NHDPlus flags the lower Cape Fear as tidal from **km 327.6** on the store's route from Asheboro. (The design spec said 329.7, measured on the USGS NLDI mainstem during an earlier spike; the number on screen is the store's.) Any row whose path crosses a tidal reach shows "no estimate, tidal" and no number, because NHDPlus has no travel time there. That covers the Kings Bluff intake (Brunswick County, CFPUA, Pender County) and Global Cellulose Fiber-Riegelwood.
- **Lock pools get a warning.** Bladen Bluffs is below William O. Huske Lock and Dam, and NHDPlus velocity ignores the pool, so the row says "at least 188 h" with a lock pools tag, and its tooltip gives the full reason ("at least 188 hours at mean annual flow; lock pools slow the river and NHDPlus velocity ignores them").
- **The route is the fewest-hop route, not quite the shortest in km.** The basin's lower reaches are braided: from Asheboro there are about 4.8 billion distinct downstream paths, so enumerating them all never finishes, and Relate has no weighted shortest path. The walk uses `ALL SHORTEST` (fewest segment hops) and keeps the one with the least km among those. For the ten Asheboro rows that route is 0.25 to 0.26 km (about 0.3 km) longer than the true least-km route (docs/decisions/numbers.md). Across all 1,557 outfalls in the store the worst case is 1.345 km (permit NCG550123 and 19 other outfalls tie at that figure). In the same comparison against a least-km walk, every river row got the same clock (tidal, lock pool and the lake warning), so no clock changes. That comparison is now in the test suite, run from `graph.json` with no engine, along with a check that no intake is more than 75 hops from anywhere, well inside the statements' 200-hop bound (tests/pipeline/test_route_honesty.py).
- **Three sales deep is measured.** `call_list_one` follows sales chains up to three links, `(u)<-[:BUYS_FROM]-{0,3}(b:Utility)`, and `$max_sales` caps that from 0 (the page's "River only") to 3. Past 3 the statement can't go, so `tools/sales_depth.py` runs a copy with only that bound raised to `{0,5}`, from Asheboro's outfall, at each depth. Depth 3 is the default because 4 and 5 add nothing for Asheboro: the list stays at 77 systems and 1,322,885 people served (summed population served, as reported by each system in SDWIS). That is measured for Asheboro's start only. Every row is pinned in tests/pipeline/test_sales_depth.py.

| Sales depth | Systems | People served |
|---|---|---|
| 0 (river only) | 10 | 806,849 |
| 1 | 50 | 1,216,155 |
| 2 | 75 | 1,322,339 |
| 3 (the default) | 77 | 1,322,885 |
| 4 | 77 | 1,322,885 |
| 5 | 77 | 1,322,885 |

### What each row may claim

These wordings hold on the page, on the call sheet and in the agent's answers.

| Field | May say | May not say |
|---|---|---|
| River row | The system draws from a river reach below the outfall, at this river km. | That its water came from this outfall. |
| Buyer row | The system buys water from the seller shown, over a permanent (`P`) SDWIS link, and that seller draws from the river below the outfall. | That all of its water comes from this river. It may have wells or other sellers. |
| Hours | The mean-annual-flow travel time when there is a number. "At least N hours" for lock pools or lake reaches. "No estimate, tidal" where the river is tidal. | A real travel time or a forecast. Summer low flow is slower. |
| People | People served by this system, from SDWIS. "Not reported" when SDWIS has no figure. | "People drinking Cape Fear water," or anyone's exposure. |
| Phone | The SDWIS administrative contact for that system. Several systems often share one number. | A duty line, an emergency number or a 24-hour line. |
| What-if (intake closed) | Buyers with no other permanent seller in SDWIS. The tab only; nothing outside it changes. | That those buyers have no water, or that their water is unsafe. |

### Scope

This build covers the **whole Cape Fear River basin**, from the upper Haw River at Greensboro and Burlington to the river mouth. `make store` fetches NHDPlus inside a bounding box (-80.1, 33.7, -77.4, 36.4, `BBOX` in `pipeline/build_store.py`, imported by the tests), then keeps only the reaches that drain to the Cape Fear outlet: 14,854 of the box's 45,205. The basin spans -80.065 to -77.496 and 34.208 to 36.349, so the box contains it, and the same filter run over the all-NC flowlines gives the identical 14,854 reaches. The Neuse, Tar, Lumber and Pee Dee reaches inside the box are left out of the store, the map and the pin snap. Nine places where an NHDPlus flowline stops 0.8 to 1.8 m short of the reach it flows into are joined first (`bridge_gaps` in `pipeline/nhd.py`), so Northeast Creek, Barbecue Creek and Stony Creek stay connected to the Cape Fear.

The store holds 1,557 outfalls, 185 NC surface-water intakes (27 of them snapped to a Cape Fear basin reach) and 700 utilities. Every one of the 1,557 outfalls USGS NLDI lists upstream of the Cape Fear outlet (884 distinct reaches) sits on a basin reach, so none is left out; 330 of them are north of 36.0° N (upper Haw River, Greensboro and Burlington), which an earlier build with the box ending at 36.0° N could not reach. An outfall or pin in another basin is not in the store, and the page will not find it: a pin on the Tar River near Rocky Mount (35.95, -77.80) gets "No stream within 2 km of this point" (tests/web/snap.test.mjs). This build does not cover the rest of the state. Ask "will it reach Raleigh?" and the answer is no path (`test_no_path_to_raleigh`). Raleigh draws from the Neuse basin, so its intakes are in the store but snapped to no reach, and no FLOWS_TO path can reach them.

Snapped intakes whose reach name does not match their source name are listed for a check by hand in [docs/decisions/intake-review.md](docs/decisions/intake-review.md), which `make store` regenerates (13 of the 27 today, among them Randleman Lake on the Deep River and University Lake on Morgan Creek).

## How Relate is used

![First Call's graph model: 9 labels and 11 relationship types, each with its count in the store](docs/img/schema.svg)

*In navy, the walk every call list takes: outfall to river (`DISCHARGES_TO`, `FLOWS_TO`) to intake (`DRAWS_FROM`) to utility (`OPERATES`) to buyers (`BUYS_FROM`). Drawn from the store by `tools/schema_figure.py`.*

- **The committed store.** `store/first-call.rl` (0.94 MB) is the whole graph: 12,874 nodes and 19,042 relationships, under 9 labels and 11 relationship types. Open it with the `relate` CLI or the Python package to inspect it.

  ```
  (:Facility {uin, name})-[:HOLDS]->(:Permit {npdes_id, name, type, major, stormwater})
  (:Permit)-[:HAS_OUTFALL]->(:Outfall {id, name})-[:DISCHARGES_TO {km, hours, tidal, velocity_missing, missing_km}]->(:Seg)
  (:Seg {id, name, river_km_to_mouth, tidal})-[:FLOWS_TO {km, hours, tidal, pool, velocity_missing, missing_km, entry}]->(:Seg)
  (:Intake {id, name, lat, lon})-[:DRAWS_FROM]->(:Seg)
  (:Utility {pwsid, name, population, active, cws, phone, phone_ext})-[:OPERATES]->(:Intake)
  (:Utility)-[:BUYS_FROM {availability}]->(:Utility)      // availability P, E or S
  (:Notice {id, date, title, url})-[:NAMED]->(:Utility)   // the July 22, 2026 DEQ release
  (:Notice)-[:ABOUT]->(:Outfall)
  (:Seg)-[:GAUGED_BY]->(:Gauge {site, name, qa_cfs, da_sqmi})   // the first USGS gauge downstream, for the flow clock
  (:Gauge)-[:READ]->(:Reading {id, date, cfs, ratio, factor, filled})   // one per gauge per stored day
  ```

  Counts in the store (`tools/schema_figure.py --counts`): Facility 1,365, Permit 1,522, Outfall 1,557, Seg 6,521, Intake 185, Utility 700, Notice 1, Gauge 11, Reading 1,012; HOLDS 1,510, HAS_OUTFALL 1,557, DISCHARGES_TO 1,557, FLOWS_TO 7,272, DRAWS_FROM 27, OPERATES 185, BUYS_FROM 879, NAMED 10, ABOUT 1, GAUGED_BY 5,032, READ 1,012.

  `Seg` is a chain of NHDPlus reaches merged so paths stay short (docs/decisions/segments.md); the edge properties carry the reasons a clock is refused or flagged, so those answers come from data.
- **Quantified path patterns with `ALL SHORTEST`.** The river walk is one anchored pattern, `MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)`, with km, hours, tidal and pool folded over the path's relationships in Cypher. The sales chain is `(u)<-[:BUYS_FROM]-{0,3}(b:Utility)` from each river utility. `call_list_one` puts both in one statement: the whole call list, river and sales, in arrival order, and that is what the page runs. `reach_check_row` (a row's path, and the "will it reach Raleigh?" answer) does the same for one utility. Every template is in `pipeline/queries.py` and is written verbatim to `agent/queries.json` and `web/data/queries.json`, so the page, the agent and the tests run the same Cypher.
- **Full-text indexes.** `outfall_name_ft`, `facility_name_ft` and `utility_name_ft` back the search box and the agent's `find_start` tool.
- **relate-wasm in the tab.** The page runs `@relate/relate-wasm` 1.1.0 (vendored in `web/vendor/relate-wasm/`). relate-wasm has no way to open `.rl` bytes (tried in docs/decisions/wasm.md), so the page rebuilds the same graph in memory from `web/data/graph.json`, which `make store` writes from the same build as the `.rl` file. In headless Chrome the load took 0.7 to 0.8 s on 2026-11-13; the Asheboro river query took about 20 ms when it was last timed, on the larger graph before the basin filter. The Python pipeline and tests run `relate-db` 1.1.0, the same engine version as the page's relate-wasm. The store built on 1.0.1 opens read-only on 1.1.0 with every pinned number unchanged.
- **The engine's own plan, in the tab.** The Cypher drawer's "Plan" button reruns the shown statement as `PROFILE` in relate-wasm and draws the operator tree it returns (`relate.plan/v1`), with each operator's rows, db hits and ms, names unchanged. For `call_list_one` from Asheboro that is 14 operators, from `ProduceResults` down to a `NodeIndexSeek` on `Outfall(id)`. It runs only on that click, and never for `set_intake_closed`, because `PROFILE` executes the statement and that one writes (test "PROFILE call_list_one for Asheboro...", tests/web/wasm_smoke.test.mjs).
- **Statements shaped by the engine's plan.** Reading `PROFILE` showed that binding the path (`p = ALL SHORTEST`) costs far more than the walk itself. So where no path is shown, the statement binds none: `upstream_count` gives the upstream headline in about 25 ms against about 1.1 s for `upstream_of`, and `sweep_all` runs the basin sweep as one statement in about 0.6 s, where 759 separate `call_list_one` runs took about 23 s. Both are tested equal to the statements they stand in for.
- **Your own Cypher, read-only, in the tab.** The Cypher drawer's Edit tab opens the shown statement and its params in editable fields; Run executes the edit against the in-tab graph and Plan profiles it. Edits never write: each is checked with `EXPLAIN` first and refused if its plan holds a write operator (Create, Merge, SetProperty, Delete, LoadCSV, ProcedureCall and the rest), and refused again if CREATE, SET, DELETE or a similar word appears outside a string literal, because `EXPLAIN` shows only the wrapper for writes inside `CALL {...}` and `FOREACH` (tests/web/cypher_edit.test.mjs).
- **The MCP server.** `relate serve -d store/first-call.work.rl --mcp stdio` gives a Claude client `read_cypher`, `write_cypher` and `get_schema` on a copy of the store (see below).

The earlier two-query walk (river rows, then buyers, joined in code) stays in `pipeline/queries.py` and `web/calllist.js` as the tested reference: the tests check that `call_list_one` returns the same rows, row for row, in Python and in relate-wasm, for outfalls, pins and tidal starts (test "parity with Python call_list...").

<!-- REPORTED-UPSTREAM PLACEHOLDER: "### Reported upstream" goes here, one line per issue with its URL, once the owner has filed them. -->

### Why a graph and not SQL

A recursive SQL query could return these rows as well. The case for the graph is that one statement walks the river and the sales chain together and returns each path: `call_list_one` runs the whole call list in a single Cypher query, and `reach_check_row` returns the path behind any one utility. The path is the deliverable: the breadcrumb a duty officer reads out on the phone.

## The same question with and without the graph (pre-registered, not yet run)

`eval/` holds a pre-registered comparison. One model (`claude-sonnet-5-5`) gets the same spill question two ways: with file tools over the raw public files the pipeline reads, and with Relate's MCP server on the committed store. Three outfalls, three runs each, 18 runs. Code grades every answer against `pipeline.queries.call_list`. The pass line, the budgets and what happens on a miss were committed in `eval/PREREGISTRATION.md` before any live run, and every result row carries that commit's hash.

`make eval-dry` (`python -m eval.harness --dry-run`) runs all 18 with a scripted stub and no API calls (`test_dry_run_completes_18_runs_with_zero_network_calls`, tests/eval/test_eval.py). A live run needs `pip install -r eval/requirements.txt` and your own key. `make demo` needs neither.

No live run has been made, so there is no result to report: `eval/results/` does not exist yet.

<!-- HELD (lane B, contract B1): after the live run, retitle this section "Measured: the same question with and without the graph", replace the sentence above with the results from eval/results/REPORT.md, and add the judge-table row (see the LANE-B placeholder under the table). -->

## The agent (optional; needs a key or a Claude client, and network)

The map and call list work with neither. The agent drafts a call sheet from the graph's paths, declines questions the graph can't answer ("is my water safe?") and anything off-topic in one line, and answers "no path" with the query when there isn't one. A human sends every notice.

**In the page (bring your own key).** Open "Ask" in the right column, paste an Anthropic API key, and ask, for example, "Who do I call about the Asheboro discharge?" or "Will it reach Raleigh?". The key stays in that tab's memory: it is not stored, logged, or sent anywhere except `api.anthropic.com`. Reloading clears it. The default model is `claude-sonnet-5-5` (Opus 5.5 and Haiku 5.5 are in the menu). Each request may take up to 120 s (docs/decisions/agent.md), the panel shows elapsed seconds while it waits, and a run is capped at 6 tool calls. Its tools are `find_start`, `downstream_call_list`, `explain_path`, `upstream_outfalls` and `what_if_intake_closed`, which run the same templates against the in-tab database. Under every answer, live or replayed, the panel checks each system the answer names with `reach_check_row` from the answer's outfall and shows a chip: a path with its river km and the river system it comes through, "no path in the graph", or "not checked" when a name matches no system or more than one. A chip opens its `reach_check_row` run in the Cypher drawer. The checks run in the tab when the answer is shown, call no model, and never change the answer's text ("checkClaims: Oak Island has a path at river km 357.7 via Brunswick County, Raleigh has none", tests/web/agent.test.mjs; "a replayed answer gets its path chips...", tests/web/replay.test.mjs). It writes nothing. The agent's call list is `call_list_one` for an outfall and `call_list_one_seg` for a point, the statements the page runs; a withdrawal from a utility's intake stays on the two-query walk. `downstream_call_list` starts from an outfall (a discharge), a utility's river intake (a withdrawal, for example "Fuquay-Varina wants 6 million gallons a day from Sanford's plant. Who is downstream of that?") or a lat/lon (a proposed site, snapped like Drop a pin). Claude Desktop takes the first two; a map point needs the page.

**Ask without a key (built; no recordings committed yet).** `web/data/runs/index.json` is an empty list today, so the panel's recorded-question list stays hidden and there is nothing to replay. Once runs are recorded, the Ask panel with its key field empty lists the recorded questions. Clicking one runs the recorded tool calls again in your tab and compares each result's SHA-256 with the recording, then shows the recorded answer, labelled with its model and date. The queries are live; only the wording is a recording. `?ask=<id>` opens one directly (the ids will be in `web/data/runs/index.json`). Recordings come from `tools/record_runs.mjs` (`make record`), which reads `ANTHROPIC_API_KEY` from the environment and never writes it. `make record-dry` runs the same script with a scripted stand-in: no key, no network, seven recordings written to a temp folder. The seventh, "Does the Asheboro discharge reach Raleigh or Oak Island?", replays with both path chips. A test re-runs every committed recording and fails if the graph has moved; with none committed it passes ("guard: every recording in web/data/runs/ still matches the graph and its index hash (passes with none)", tests/web/replay.test.mjs).

<!-- HELD (lane A, contract A2): when recordings are committed, retitle the paragraph above "Ask without a key." and replace its first two sentences with "With the key field empty, the Ask panel lists recorded questions." -->

**Through Relate's MCP server (Claude Desktop or Claude Code).** Needs the `relate` CLI and the Python setup below, plus your own Claude client and network.

```sh
make agent
```

This copies the shipped store to `store/first-call.work.rl` (once) and prints a Claude Desktop config with this checkout's absolute paths. Paste it under `mcpServers` in `claude_desktop_config.json`, restart Claude Desktop, and paste `agent/prompt.md` into a Project's instructions. For Claude Code, run `claude --append-system-prompt-file agent/prompt.md` in the repo and approve the `.mcp.json` server. Claude Desktop serves the store `--read-only`, because it starts a second server for Cowork and Code sessions and a writer would lock the file. The agent only reads; the shipped store is never written (`test_mcp_tools_and_hero` checks its hash). A rebuild with `make store` leaves the work copy alone, so delete it after a rebuild and run `make agent` again.

## Rebuild and test

Only needed to rebuild the store or run the tests. The demo needs none of it.

Requirements: Python 3.10 or later, Node 22 or later (tested with 23), network access, and the `relate` CLI.

```sh
python3.12 -m venv .venv                    # any Python 3.10 or later; see the note below
.venv/bin/pip install -r requirements.txt   # pytest, relate-db 1.1.0
npm ci                                      # @relate/relate-wasm 1.1.0, for the Node tests
curl -sSfL https://relatedb.ai/install.sh | bash   # relate CLI into ~/.local/bin (1.1.0 or later; tested with 1.3.0)
```

The venv must not be built from macOS's own `python3`, which is 3.9: the pipeline uses `str | None` annotations that 3.9 rejects, and `npm test` then fails in its Python parity test. Use Homebrew's (`brew install python@3.12`) or one from python.org. `make demo` is unaffected and runs on 3.9.

Then:

```sh
npm test                 # page logic in Node; needs .venv for the Python parity test
make data                # fetch the raw files into data/raw/ (cached; network)
.venv/bin/pytest -q      # pipeline, hero query, eval harness and MCP tests; needs data/raw and the relate CLI
make store               # rebuild store/first-call.rl, web/data/* (prompt.md copied from agent/prompt.md),
                         # agent/queries.json and docs/decisions/intake-review.md from data/raw
```

`make data` reads live public services. ECHO's bulk files are replaced over time, so a rebuild on a later date can give different counts than the committed store; `git diff web/data` and the tests will show it. (`store/first-call.rl` always shows as modified after a rebuild, because its bytes differ on every build; `git checkout store` restores it.) The committed store was built from files fetched on 2026-11-13.

## Data sources and licenses

All raw data was fetched on 2026-11-13 by `pipeline/fetch.py`. None of it is committed except what `make store` derives from it.

| Layer | Used for | Where it comes from | Terms |
|---|---|---|---|
| NHDPlus V2.1 medium-resolution flowlines | River network, length, travel time (`TOTMA`, `VA_MA`), tidal flag | US EPA and USGS; read from Esri's hosted copy (ArcGIS Online, "National_Hydrography_Dataset_Plus_Medium_Resolution", layer 2) | US government data, public domain |
| NC DEQ public water supply surface-water intakes | The 185 intakes, their PWSIDs and locations | NC DEQ Division of Water Resources ArcGIS layer `DWR_PWS_SurfaceWaterSources_NoDoD` | NC public record; the layer states no license |
| SDWIS, via EPA ECHO (`SDWA_latest_downloads.zip`, NC rows) | Utilities, population, active status, the sales chain (`SELLER_PWSID`, availability P/E/S) | US EPA | US government data, public domain |
| ICIS-NPDES, via EPA ECHO (`npdes_downloads.zip`, NC rows) | Permit and facility names, permit types, major flag, stormwater flag | US EPA | US government data, public domain |
| USGS NLDI `npdes` features | Which river reach (COMID) each outfall discharges to | USGS, `api.water.usgs.gov/nldi`, navigated upstream from the Cape Fear outlet | US government data, public domain |
| EPA Community Water System Service Area Boundaries | Only the end points of the buyer lines on the map (service-area centroids). Not used for any count. 11 of the 67 Asheboro buyers have no boundary there and are listed without a line. | US EPA ArcGIS layer `Water_System_Boundaries` | US government data, public domain |
| Census 2024 cartographic boundary file, states, 1:5,000,000 | The North Carolina outline on the map | US Census Bureau | US government data, public domain |
| NC DEQ press release, July 22, 2026 | The ten notice names, 2,010 ppb, 22 ppb | Linked above | Quoted |

**Outfalls map through USGS NLDI `npdes`, not ECHO's NPDES_CATCHMENTS file,** because that file gives one point per permit and often the wrong reach: for Asheboro it points about 40 km away, near Ramseur, and it agrees with NLDI for only 466 of 1,476 NC permits (docs/decisions/outfalls.md).

Vendored code:

| Library | Version | License | File |
|---|---|---|---|
| relate-wasm (`@relate/relate-wasm`) | 1.1.0 | Apache-2.0 | `web/vendor/relate-wasm/LICENSE` |
| Leaflet | 1.9.4 | BSD-2-Clause | `web/vendor/leaflet/LICENSE` |
| Archivo (variable, width and weight axes) | 2.001 | OFL-1.1 | `web/vendor/fonts/OFL-Archivo.txt` |
| JetBrains Mono (variable, weight axis) | 2.304 | OFL-1.1 | `web/vendor/fonts/OFL-JetBrainsMono.txt` |

The fonts are served from `web/vendor/fonts/`, so the page looks the same on any OS and fetches nothing at runtime. Archivo is `ofl/archivo/Archivo[wdth,wght].ttf` from github.com/google/fonts at commit 95f4904; JetBrains Mono is `fonts/variable/JetBrainsMono[wght].ttf` from the v2.304 release at github.com/JetBrains/JetBrainsMono. Both were cut to a Latin subset and converted to woff2 with fontTools `pyftsubset`, keeping every OpenType feature. OFL-1.1 allows bundling them with software under any license, provided the license file travels with them.

The chart sheet (wave 3 A) adds one face and one small data file, both inlined in `web/index.html` so a load stays at 29 requests; `tests/web/inline.test.mjs` checks each inlined copy against its file. Newsreader 1.003 (OFL-1.1, `web/vendor/fonts/OFL-Newsreader.txt`, The Newsreader Project Authors, github.com/productiontype/Newsreader) sets the headlines and the river and town names. Its 16pt roman and italic were cut to weights 400 to 650 with fontTools `varLib.instancer` and to ASCII plus a few marks with `pyftsubset`; the woff2 files sit beside the licence. The town names on the map are not placed by hand: `web/data/places.json` holds each town's internal point from the US Census Bureau's 2025 Gazetteer Files (NC places, `2025_gaz_place_37.txt`, fetched 2026-11-26), and river names follow the named NHDPlus reaches already in `rivers.geojson`. `web/map.js` sets each name in the first spot clear of the lit river, the other names, the sheet edge and the map furniture, and `make layout` checks that on the Asheboro, Greensboro and Coats sheets at 1440 and 390 px. The water below a start is navy with a cream casing and arrowheads pointing downstream; the legend says what that means: "Downstream from this start; not a water-quality reading."

The npm package for relate-wasm ships no LICENSE or NOTICE file, so the Apache-2.0 text beside it is copied from the same project's `relate-db` 1.0.1 Python package (Relate Authors, github.com/relatedb/relate). There is no NOTICE file upstream to carry.

## Sales links checked against outside sources

The sales chain comes from SDWIS. Three links on the Asheboro list were checked against utility and county pages on 2026-11-13. All three agree with the store, where each is a permanent (`P`) link.

| Link in the store | What the outside page says | Page |
|---|---|---|
| Holly Springs (NC0392050) buys from Harnett Regional Water (NC0343045) | "The Town of Holly Springs purchases water from the Cape Fear River, which is treated at Harnett County's Regional Water Treatment Plant." It lists Cary and Apex as emergency connections, matching the `E` links in SDWIS. | [Town of Holly Springs, Drinking Water](https://hollyspringsnc.gov/2191), accessed 2026-11-13 |
| Oak Island (NC0410020) buys from Brunswick County (NC0410045) | "As of December 2024, Brunswick County's current wholesale customers include Bald Head Island, Holden Beach, Oak Island, and Ocean Isle Beach." Oak Island gets a blend of the Northwest plant (Cape Fear River) and the 211 groundwater plant. | [Brunswick County 2024 Annual Drinking Water Quality Report](https://brunswickcountync.gov/DocumentCenter/View/6738) (PDF), accessed 2026-11-13 |
| CFPUA - Wrightsville Beach (NC0465020) buys from CFPUA-Wilmington (NC0465010) | "Wrightsville Beach has been a wholesale customer of CFPUA for years, receiving nearly half of its drinking water from the company," from the Sweeney plant; CFPUA took over the town's system in September 2025 and some water still comes from the town's wells. | [Town of Wrightsville Beach, CFPUA consolidation](https://townofwrightsvillebeach.com/543/Town-of-Wrightsville-Beach-Cape-Fear-Pub), accessed 2026-11-13 |

Two of the three pages also back the people-count caveat above: Oak Island and Wrightsville Beach get part of their water from wells.

### Against the 2025 local water supply plans

Each buyer's 2025 local water supply plan (NC DWR, WUDC) lists its purchases with a use type, average MGD and days used. Claude fetched these on 2026-11-26. "Type" is the plan's use type; "Store" is the SDWIS availability the call list reads. The default call list follows only `P` links; with Asheboro as the start, every sales link it uses is `P` (`test_default_call_list_follows_only_permanent_sales`).

| Edge (buyer buys from seller) | Plan | Type | Avg MGD, days used | Store |
|---|---|---|---|---|
| Harnett Regional Water (NC0343045) buys from Dunn (NC0343010) | [Harnett 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-43-045&year=2025) | Regular | 0.0261, 365 | `E` |
| Dunn (NC0343010) buys from Harnett Regional Water (NC0343045) | [Harnett 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-43-045&year=2025), its sales table | Emergency | 0.0000, 0 | `E` |
| Oak Island (NC0410020) buys from Brunswick County (NC0410045) | [Oak Island 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=04-10-020&year=2025) | Regular | 1.3357, 365 | `P` |
| Holly Springs (NC0392050) buys from Harnett Regional Water | [Holly Springs 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-92-050&year=2025) | Regular | 3.7763, 365 | `P` |
| Fuquay-Varina (NC0392055) buys from Harnett Regional Water | [Fuquay-Varina 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-92-055&year=2025) | Regular | 1.9860, 365 | `P` |
| Angier (NC0343015) buys from Harnett Regional Water | [Angier 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-43-015&year=2025) | Regular | 0.7940, 365 | `P` |
| Benson (NC0351025) buys from Dunn (NC0343010) | [Benson 2025](https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=03-51-025&year=2025) | Regular | 0.7800, 365 | `P` |

The five spot checks agree with the store. The Harnett and Dunn pair is the one difference: SDWIS marks both directions `E`, while Harnett's plan lists its purchase from Dunn as a regular one ("Dunn Water System 03-43-010 is the only system that we purchase water from daily"). So the default list never reaches Harnett through Dunn; Harnett appears only where the river reaches its own intake. The store keeps SDWIS as the one source for sales; `test_harnett_dunn_pair_is_emergency_both_ways_in_the_store` pins the encoding. A plan's numbers are 2025 averages; they don't show that a link carried water on any given day. (Spring Lake's 2025 page has no purchase table, so it isn't in this list.)

## Five DEQ notices, replayed

Five DEQ press releases about a discharge into the basin name some of the downstream water systems that were notified. Each was replayed from its outfall: the walk takes only the outfall id, so the printed names can't shape the list. Every named system is on First Call's list, and every one is a river intake. Pages fetched and quotes checked on 2026-11-25.

| Release | Start (outfall) | Named | On the list | River intakes on the list not named in the release |
|---|---|---|---|---|
| [Asheboro, Jul 22, 2026](https://www.deq.nc.gov/news/press-releases/2026/07/22/deq-notifies-water-systems-elevated-14-dioxane-levels-asheboros-wastewater): "including Bladen Bluffs Water System, Brunswick County, ..." | Asheboro WWTP (NC0026123001) | 10 | 10, all river intakes | none |
| [Asheboro, Feb 7, 2025](https://www.deq.nc.gov/news/press-releases/2025/02/07/ncdeq-division-water-resources-identifies-elevated-14-dioxane-levels-asheboro-wwtps-wastewater): "Entities notified include the City of Sanford, ..." | Asheboro WWTP (NC0026123001) | 8 | 8, all river intakes | Brunswick County, City of Dunn |
| [Asheboro, May 8, 2025](https://www.deq.nc.gov/news/press-releases/2025/05/08/asheboro-wwtp-reports-elevated-14-dioxane-levels-ncdeq-division-water-resources): "Utilities notified included the City of Sanford, ..." | Asheboro WWTP (NC0026123001) | 4 | 4, all river intakes | 6 |
| [Greensboro, Jul 1, 2021](https://www.deq.nc.gov/news/press-releases/2021/07/01/greensboro-reports-elevated-level-14-dioxane-discharge-potential-impact-downstream-water-systems): "including Pittsboro and Fayetteville, have been notified" | T.Z. Osborne WWTP (NC0047384001) | 2 | 2, both river intakes | 8 |
| [Burlington, Jan 25, 2024](https://www.deq.nc.gov/news/press-releases/2024/01/25/burlington-reports-14-dioxane-discharge-wastewater): "including in the Town of Pittsboro" | South Burlington WWTP (NC0023876001) | 1 | 1, a river intake | 9 |

25 systems named, 25 on the list, 25 as river intakes. The printed names map to PWSIDs by hand: "International Paper Co." is Global Cellulose Fiber-Riegelwood (NC0424820), as in the river table above, and "Cape Fear Public Utility Authority in Wilmington" is CFPUA-Wilmington (NC0465010). The Burlington release names the plant, not an outfall; the city's other major plant, Eastside (NC0023868001), gives the same answer, and the test runs both.

What this does and doesn't show:

- **It checks the river walk only.** No release names a system that buys its water, so the sales chain (67 of Asheboro's 77) isn't backtested here. The buyer links are checked against utility pages in [Sales links checked against outside sources](#sales-links-checked-against-outside-sources) instead.
- **It is thin outside Asheboro.** The 2021 and 2024 releases name one or two systems each, and both say "including".
- **The Asheboro releases differ from each other, and the walk doesn't.** All three start at the same outfall, so the list is the same ten river intakes each time; the releases name 10, 8 and 4. That difference is in the releases' own wording, and the sources don't give a reason.
- **One snapshot.** The store is built from 2026 data. Whether every intake and link in it existed in 2021 or 2024 isn't checked.
- Releases from Reidsville (Oct 2019) and Asheboro (Nov 2025) mention notifying downstream utilities but name none, so they aren't in the table.

Test: `tests/pipeline/test_notices.py` pins each release's named PWSIDs against `call_list` from its outfall and checks that each is a river intake.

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

macOS 26.6.2 (Apple silicon), headless Chrome 157, Python 3.12 for the pipeline and the system Python 3.9 for `make demo`, Node 23. A clean clone with every request to another host blocked plays through to 77 systems; one load is 29 requests, all to 127.0.0.1 (`sweep.json` and `zones.json` wait until the first call list is on screen). Every dated run, including the clean-machine checks and the sub-path check for GitHub Pages, is in [docs/tested-on.md](docs/tested-on.md).

## AI use

- **The agent** uses Anthropic's Claude. The in-page panel defaults to `claude-sonnet-5-5`; the MCP route uses whatever Claude model the judge's own client runs. Its instructions are `agent/prompt.md`.
- **The project was built with AI coding tools.** Eric set the direction and made the decisions. Claude Code (Anthropic) drafted the spec and plan in `docs/` for his approval, then wrote most of the code, tests and docs task by task. Each task was reviewed, also with Claude, before the next one started.

## Prior research

Short spikes explored Relate and the data before this repo existed, in earlier spike folders (not in this repo): `alibi`, `dirstore`, `firstcall`, `license`, `upstream` and `wasm`. The `firstcall` spike first checked that a river walk from Asheboro reproduces the notice's ten names. No code was copied from any of them; this repo was written fresh from November 12, 2026. The relate-wasm browser spike written for this repo is kept in `spike/` (docs/decisions/wasm.md). The spike's verified totals (spec section 3) were used as test expectations, and the store reproduces them.

The river half of this is not new. [ICWater](https://research.fs.usda.gov/pnw/products/dataandtools/incident-command-tool-protecting-drinking-water-icwater-v-3) (the Incident Command Tool for Protecting Drinking Water, now run by the Defense Threat Reduction Agency for government agencies) traces spills down NHDPlus to every surface drinking-water intake, estimates leading-edge and peak arrival from live gauges, and was used in the 2014 Elk River spill. It does that part better than First Call does. We found no public description of it following purchased-water sales between utilities, which is the part First Call adds.

First Call is close to two ideas on Neo4j's [relate-ideas](https://github.com/jexp/relate-ideas) list: the water half of [Power/Water Grid Twins](https://github.com/jexp/relate-ideas/blob/main/Project/power-water-grid-twins.md), on real permits and real sales, and [Graph Overlay on Leaflet/Mapbox](https://github.com/jexp/relate-ideas/blob/main/Project/graph-overlay-on-leaflet-mapbox.md).

## License

MIT (see `LICENSE`). Vendored libraries keep their own licenses, listed above.
