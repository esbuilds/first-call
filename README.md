# First Call

Open it in a browser, with nothing to install: [esbuilds.github.io/first-call](https://esbuilds.github.io/first-call/). Deep links: [Asheboro](https://esbuilds.github.io/first-call/?start=NC0026123001) (77 systems), [Chemours Fayetteville Works](https://esbuilds.github.io/first-call/?start=NC0003573002) (14 systems), [a pin on the Cape Fear near Lillington](https://esbuilds.github.io/first-call/?start=pin:35.405,-78.81) (33 systems), [the November 16 diesel spill in Greensboro's North Buffalo Creek](https://esbuilds.github.io/first-call/?start=pin:36.08587,-79.79704) (78 systems), [the November 22 sewer overflow to Thorntons Creek at Coats](https://esbuilds.github.io/first-call/?start=pin:35.40662,-78.68063) (33 systems) and [storm mode over the upper basin](https://esbuilds.github.io/first-call/?start=box:35.5,-80.3,36.4,-78.8) (29 major outfalls at once, 86 systems).

1.3 million people are served by water systems fed by the river below one NC outfall. The state's notice named 10. Following the river and the pipes finds 77.

Judges: [where each criterion is answered](#where-each-criterion-is-answered), [four clicks](#run-it), [how Relate is used](#how-relate-is-used), [the store from the relate CLI](docs/relate.md#explore-the-store-with-relate).

Turn off your wifi and press Rerun: the graph and Relate are in the tab.

The strongest check to rerun: a plain-Python breadth-first walk of `web/data/graph.json`, with no Relate and no Cypher, agrees with `call_list_one`'s river systems, buyers and summed people served on all 759 non-stormwater outfalls, and from Asheboro names exactly the ten systems in DEQ's notice. It needs only pytest and the committed files, and runs in under a second. In a fresh clone, the first line sets it up (Python 3.10 or later; macOS's own `python3` is 3.9, so use Homebrew's):

```sh
python3 -m venv .venv && .venv/bin/pip install -q pytest
.venv/bin/pytest -q tests/pipeline/test_oracle.py
```

Oak Island buys water from Brunswick County, which draws from the Cape Fear. It is downstream of the Asheboro outfall, and no river map shows it. First Call finds towns like it.

What the graph does here: one Cypher statement, `call_list_one`, walks the river from the outfall (`FLOWS_TO`), then the water sales up to three deep (`BUYS_FROM`), and returns the path behind every row. Relate runs it in your browser tab, and the "Relate ran this" box shows its pattern, rows and milliseconds.

Checked against outside sources: from public data alone, the river walk returns the ten systems the state's notice names. Replayed on the 2014 Elk River spill, it puts Louisville at river km 627, where USGS measured the chemical about 630 km downriver.

Measured in a [pre-registered eval](docs/agent.md#the-same-question-with-and-without-the-graph): with the graph, every run named every system; with raw files, Osborne's median run named 39 of 78. 258 Python and 207 JavaScript tests pin the numbers.

![First Call with the Asheboro story finished (77 systems, 1,322,885 people) and Oak Island's row open: its path from the outfall and the reach_check_row statement that proves it](docs/img/first-call.png)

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

After the story, press "Next" six times for a tour of the features, or open `?tour=1`. If port 8000 is taken, run `make demo PORT=8001`.

Storm mode, the what-if, the emergency toggle, offline use and the communication drill are in [the page in detail](docs/page.md).

## Where each criterion is answered

| Criterion | Where to look | Rerun it |
|---|---|---|
| Relate and connected context (30) | [How Relate is used](#how-relate-is-used). One statement walks `FLOWS_TO`, then up to three `BUYS_FROM` sales. [Without one sale record](https://esbuilds.github.io/first-call/?start=NC0026123001&cut=NC0351070%3ENC0343045), Johnston Co-West's purchase from Harnett Regional Water, the list is 61 systems; Johnston Co-West also holds its own Neuse River intake and buys from Raleigh. | the full call list command in [Explore the store with Relate](docs/relate.md#explore-the-store-with-relate) prints `77 systems, 1,322,885 people`; `.venv/bin/pytest -q tests/pipeline/test_strike.py` |
| Functionality and completeness (25) | [Run it](#run-it). The hosted page or `make demo`, with no install and no key, online or off; any outfall, pin or storm box opens from a link. A plain-Python walk with no Relate agrees with the Cypher on all 759 outfalls, and "Check every number" reruns that in the tab. | `.venv/bin/pytest -q tests/pipeline/test_oracle.py` |
| Usefulness (20) | 77 systems in arrival order with river km, hours, people served and an SDWIS contact, printable as a call sheet. [Five DEQ notices, replayed](docs/numbers.md#five-deq-notices-replayed): every system they name is on the list. | `.venv/bin/pytest -q tests/pipeline/test_notices.py` |
| Documentation and reproducibility (15) | [The numbers](docs/numbers.md) maps every figure to its query and its test. Every command in this README and in `docs/` runs in the test suite against the committed store. [Rebuild and test](docs/relate.md#rebuild-and-test) rebuilds the store from public data. | `.venv/bin/pytest -q tests/pipeline/test_readme_commands.py` |
| Creativity (10) | A 50-mile circle holds 2 of the 10 notice systems; the river walk finds all ten, then the path leaves the river for the towns that buy the water. | `node --test tests/web/calllist.test.mjs` |
| AI and agentic capabilities (not scored on its own) | [The agent](docs/agent.md). Five tools run the same templates in the tab with your own key, and Relate's MCP server gives Claude Desktop or Claude Code the store; the graph checks every system an answer names and marks it "path" or "no path in the graph". | `node --test tests/web/agent.test.mjs` |

The same table, with each number checked against the store and a copy button per command, is the [judges page](https://esbuilds.github.io/first-call/judges.html). Apart from the oracle, the commands need the setup in [Rebuild and test](docs/relate.md#rebuild-and-test).

More in `docs/`: [numbers](docs/numbers.md), [Relate](docs/relate.md), [the page](docs/page.md), [sources](docs/sources.md), [the agent and eval](docs/agent.md), [a model in the tab](docs/agent.md#we-tried-a-model-in-the-tab), [decisions](docs/decisions/).

## How Relate is used

![First Call's graph model: 9 labels and 11 relationship types, each with its count in the store](docs/img/schema.svg)

*In navy, the walk every call list takes: outfall to river (`DISCHARGES_TO`, `FLOWS_TO`) to intake (`DRAWS_FROM`) to utility (`OPERATES`) to buyers (`BUYS_FROM`). Drawn from the store by `tools/schema_figure.py`.*

- **The committed store.** `store/first-call.rl` (0.94 MB) is the whole graph: 12,874 nodes and 19,042 relationships, under 9 labels and 11 relationship types. The `relate` CLI opens it read-only; [Explore the store with Relate](docs/relate.md#explore-the-store-with-relate) has the commands and their output, and [Open it in Neo4j's tools](docs/relate.md#open-it-in-neo4js-tools) puts it in Neo4j Browser over Bolt.
- **Quantified path patterns with `ALL SHORTEST`.** The river walk is `MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)`, the sales chain is `(u)<-[:BUYS_FROM]-{0,3}(b:Utility)`, and `call_list_one` puts both in one statement. Every template is in `pipeline/queries.py`, so the page, the agent and the tests run the same Cypher.
- **relate-wasm in the tab.** The page runs `@relate/relate-wasm` 1.1.0. It can't open `.rl` bytes, so the page rebuilds the same graph in memory from `web/data/graph.json`, which `make store` writes from the same build (docs/decisions/wasm.md).
- **The engine's own plan, and your own Cypher.** "Plan" reruns the shown statement as `PROFILE` and draws the operator tree Relate returns. The Edit tab runs your edit of it, read-only: a plan with a write operator is refused.
- **Each sale record, taken away in turn.** "Take each sale record away in turn" reruns `call_list_cut` in the tab once for every sale record on the list (72 for Asheboro, about 2 seconds); 63 of them change the list, and each count matches `rests_on`, a separate statement.
- **Trace it back from a tap.** Under "What's upstream of this tap?", "Narrow it down" lets the graph choose where to look: `trace_next` keeps the permitted outfalls still consistent with the river samples so far (two `EXISTS { MATCH ANY SHORTEST }` filters over `$found` and `$clear`) and names the reach whose next sample would split them most evenly. From Oak Island's 609, the answers DEQ's July 2026 notice implies end on 2 permitted outfalls on one reach in 9 samples. A permit is not a finding.
- **Check every number.** "Check every number" (the last link in "Relate ran this") reruns ten headline numbers from this README and [the numbers](docs/numbers.md) in the tab against values `tools/claims.py` read from the store at build time, each line saying what it ran, "matches" or "differs", and its ms; the last is a plain JavaScript walk of `graph.json`, with no Relate, that agrees with `sweep_all` on all 759 swept outfalls. It takes about a second and works offline.
- **Reported upstream.** [The watch page](https://esbuilds.github.io/first-call/watch.html?watch=NC0353010) lists DEQ's public overflow reports upstream of one system's sources with one statement, `watch_starts` ([docs/watch.md](docs/watch.md)).
- **The MCP server.** `relate serve --mcp stdio` gives a Claude client the store ([the agent](docs/agent.md)).

Why a graph and not SQL: a recursive SQL query could return these rows too, but one statement walks the river and the sales chain together and returns each path. The path is the deliverable: the breadcrumb a duty officer reads out on the phone. Without the graph, the eval's model needed 11 to 26 tool calls, not 2 or 3. More in [Relate in First Call](docs/relate.md).

## Limits

First Call answers "who is downstream of this outfall." It does not say who caused anything, and it says nothing about concentrations at anyone's tap.

- People are people served by each system, from SDWIS. A buyer may also have wells or other sellers, so not all of its water comes from this river. The page shows a conservative 47 systems and 1,069,372 people next to the headline for that reason.
- Hours are at mean annual flow unless "Hours at" picks a flow, and summer low flow is slower: Sanford is 285 h at July 10's flows, not 110. Tidal water gets no clock, and lock pools and lake reaches read "at least".
- The sales chain is SDWIS's, permanent links only. Against the 2025 local water supply plans, one pair differs: Harnett's purchase from Dunn, which SDWIS marks emergency.
- The build covers the Cape Fear basin only. Raleigh draws from the Neuse, so it gets no path.
- Phone numbers are SDWIS administrative contacts, not duty lines.
- A DEQ overflow record exists only after it is filed, and state law allows a report up to 24 hours after a discharge reaches surface water, so the river can pass the nearest intakes below a report before its record exists ([When a record exists](docs/watch.md#when-a-record-exists)).
- The store is one snapshot, built from files fetched on 2026-11-13.

The full list is in [Reading the numbers honestly](docs/numbers.md#reading-the-numbers-honestly) and [What each row may claim](docs/numbers.md#what-each-row-may-claim).

## AI use

- **The agent** uses Anthropic's Claude. The in-page panel defaults to `claude-sonnet-5-5`; the MCP route uses whatever Claude model the judge's own client runs. Its instructions are `agent/prompt.md`.
- **The project was built with AI coding tools.** Eric set the direction and made the decisions. Claude Code (Anthropic) drafted the spec and plan in `docs/` for his approval, then wrote most of the code, tests and docs task by task. Each task was reviewed, also with Claude, before the next one started.

## Sources and license

All raw data is public and was fetched on 2026-11-13 by `pipeline/fetch.py`: NHDPlus V2.1, SDWIS and ICIS-NPDES through EPA ECHO, USGS NLDI, EPA's water system boundaries and NC DEQ's surface-water intake layer. Vendored code keeps its own license: relate-wasm 1.1.0 (Apache-2.0), Leaflet 1.9.4 (BSD-2-Clause) and three OFL-1.1 fonts. Terms, the sales links checked against utility pages and 2025 plans, and prior work are in [sources and licenses](docs/sources.md). First Call is MIT licensed (see `LICENSE`).
