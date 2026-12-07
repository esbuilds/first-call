# First Call

Rivers and water sales, walked as one Relate graph.

Relate, Neo4j's embedded graph database, runs it in your browser tab.

1.3 million people are served by water systems fed by the river below one NC outfall. The state's notice named 10. Following the river and the pipes finds 77.

Asked the same 25 questions three times, Claude Sonnet 5.5 with this graph got all 57 list and count answers right. With web search it got 3 of 57 ([the board](docs/agent.md#two-agents-same-25-questions)).

Source check sends every hop on the list, live, to the agency that owns it: each water sale to EPA's SDWIS record, each river reach to USGS. On Dec 2 all 139 of Asheboro's hops matched, and so did all 879 sale records in the graph. And Supporting records names the records the answer rests on: 143 of 19,046.

Four Relate issues found here went upstream with repros; three were fixed and merged within 3 days ([the list](docs/relate.md#reported-upstream)).

[Open the page](https://esbuilds.github.io/first-call/), [the video](https://youtu.be/_j8Phscvm4g), [where each criterion is answered](#where-each-criterion-is-answered), [four clicks](#setup-and-run), [the same tools on any graph](#the-same-tools-on-any-graph), [how Relate is used](#how-relate-is-used).

To check the Cypher without Relate, 35 lines of plain Python walk `web/data/graph.json` and agree with `call_list_one` on all 759 non-stormwater outfalls, with only pytest:

```sh
python3 -m venv .venv && .venv/bin/pip install -q pytest
.venv/bin/pytest -q tests/pipeline/test_oracle.py
```

```text
759 of 759 outfalls agree with call_list_one
Asheboro: 10 of 10 notice systems; 77 systems, 1,322,885 people
```

## Use case

When something goes into a river, a duty officer has to work out which water systems to call. Oak Island buys water from Brunswick County, which draws from the Cape Fear. It is downstream of the Asheboro outfall, and no river map or sales table shows it. First Call finds towns like it.

Which relationships matter: one Cypher statement, `call_list_one`, walks the river from the outfall (`FLOWS_TO`), then the water sales up to three deep (`BUYS_FROM`), and returns the path behind every row.

Beside the list, three more tabs:

- **Supporting records.** 143 relationships are enough to give Asheboro's 77; with only those left, taking any one away changes the list. It is one such set: another order gives 142 ([how](docs/relate.md)).
- **Notice chain.** The list as the path a notice takes: at the top, the 10 river systems DEQ's notice named; under each, the systems that buy water from it, by SDWIS sale record. That is the channel the federal public-notice rule (40 CFR 141.201(c)(1)) sets for violations and the other situations it lists. A buyer with two sellers could sit under either; this is one way to draw it ([more](docs/numbers.md)).
- **Past records.** A slider replays the list on four archived EPA files, 2021 to 2025. As EPA's records stood on Jul 23, 2021, Asheboro had 77 systems; it has 77 now, but not the same 77: 6 joined and 6 left, each naming the record that changed ([more](docs/page.md)).

**Two agents, same 25 questions.** One answered with Cypher over the store, one with web search, scored against answers stamped in Bitcoin before the run. Yes/no: both 18 of 18. The key and the graph agent read the same store, so this measures agreement with it; Source check checks the store against the agencies. [Setup, caveats, transcripts](docs/agent.md#two-agents-same-25-questions).

Measured in a [pre-registered eval](docs/agent.md#the-same-question-with-and-without-the-graph): with the graph, every run named every system; with raw files, Osborne's median run named 39 of 78.

![First Call with the Asheboro story finished (77 systems, 1,322,885 people) and Oak Island's row open: its path from the outfall and the reach_check_row statement that proves it](docs/img/first-call.png)

## Setup and run

Open it in a browser, with nothing to install: [esbuilds.github.io/first-call](https://esbuilds.github.io/first-call/). Deep links: [Asheboro](https://esbuilds.github.io/first-call/?start=NC0026123001) (77 systems), [Chemours Fayetteville Works](https://esbuilds.github.io/first-call/?start=NC0003573002) (14), [a pin near Lillington](https://esbuilds.github.io/first-call/?start=pin:35.405,-78.81) (33), [Greensboro's Nov 16 diesel spill](https://esbuilds.github.io/first-call/?start=pin:36.08587,-79.79704) (78), [the Coats sewer overflow of Nov 22](https://esbuilds.github.io/first-call/?start=pin:35.40662,-78.68063) (33) and [storm mode over the upper basin](https://esbuilds.github.io/first-call/?start=box:35.5,-80.3,36.4,-78.8) (29 major outfalls at once, 94 systems).

From a clone you need `git`, `make`, `python3` 3.9 or later and a browser. Nothing gets installed, no key is needed, and only the live checks reach outside your machine.

```sh
git clone https://github.com/esbuilds/first-call.git first-call
cd first-call
make demo
```

Then open http://127.0.0.1:8000/. The answer, 77 systems, is on screen at once while the map plays the river walk. Then click four things:

1. The 77 in the counter. The Cypher drawer opens on `call_list_one`, the one statement behind the whole list.
2. "Plan" in that drawer: relate-wasm runs the statement again as `PROFILE` and draws its operator tree.
3. Scroll to row 7, Brunswick County Water System, open "+5 buyers" and click Oak Island's row. Its path opens with `reach_check_row`, the statement that proves it.
4. "What's upstream of this tap?" under that path: the same edges, backwards, to 609 permitted outfalls upstream.

Storm mode, the what-if, offline use and the communication drill are in [the page in detail](docs/page.md).

## Where each criterion is answered

| Criterion | Where to look | Rerun it |
|---|---|---|
| Relate and connected context (30) | [How Relate is used](#how-relate-is-used). Supporting records deletes and restores relationships in relate-wasm until 143 are left. [Without one sale record](https://esbuilds.github.io/first-call/?start=NC0026123001&cut=NC0351070%3ENC0343045), the list is 61 systems. | the full call list command in [Explore the store with Relate](docs/relate.md#explore-the-store-with-relate) prints `77 systems, 1,322,885 people`; `.venv/bin/pytest -q tests/pipeline/test_strike.py` |
| Functionality and completeness (25) | [Setup and run](#setup-and-run). The hosted page or `make demo`, no install or key, online or off. A plain-Python walk agrees with the Cypher on all 759 outfalls. | `.venv/bin/pytest -q tests/pipeline/test_oracle.py` |
| Usefulness (20) | 77 systems in arrival order with river km, hours, people served and an SDWIS contact, printable as a call sheet, each hop checked against EPA and USGS. [Five DEQ notices, replayed](docs/numbers.md#five-deq-notices-replayed): every system they name is on the list. | `.venv/bin/pytest -q tests/pipeline/test_notices.py` |
| Documentation and reproducibility (15) | [The numbers](docs/numbers.md) maps every figure to its query and its test; every command here and in `docs/` runs in the test suite. [Rebuild and test](docs/relate.md#rebuild-and-test) rebuilds the store from public data. | `.venv/bin/pytest -q tests/pipeline/test_readme_commands.py` |
| Creativity (10) | A 50-mile circle holds 2 of the 10 notice systems; the river walk finds all ten, then the path leaves the river for the towns that buy the water. The same list replays as EPA's records stood in 2021. | `node --test tests/web/calllist.test.mjs` |
| AI and agentic capabilities (not scored on its own) | [The agent](docs/agent.md): five tools in the tab with your own key, or Relate's MCP server from Claude Desktop or Claude Code; every system an answer names is marked "path" or "no path in the graph". | `node --test tests/web/agent.test.mjs` |

Apart from the oracle, the commands need [Rebuild and test](docs/relate.md#rebuild-and-test). The [judges page](https://esbuilds.github.io/first-call/judges.html) can copy each one.

## The same tools on any graph

[The any-graph page](https://esbuilds.github.io/first-call/anygraph.html) runs the list, Remove one, Supporting records, Notice chain, Source check and Past records on any graph you can describe in a short JSON profile. On NC water it gives the same 77 and 143. It opens three more examples:

- Relate's 43 crates just before rustls was fixed in 0.23.46 on Nov 16, with a weekly scan added: 1 declares rustls 0.23.45, 9 more reach it through dependencies and 12 more only through their own tests. Each is a path in the resolved lockfile, not a finding that the code is compiled in or called.
- Neo4j's 40 npm packages before Sep 8, 2025: 16 had a version range that admitted a compromised release, 4 directly.
- FDA predicate lineage: Draeger's 2008 recall names 2 clearances, and 15 later ones from 6 applicants cite them. Cites as a predicate. Not a finding about this device.

Load a graph takes your own graph.json, or copies one in from Neo4j, read-only, without saving the password. Tested on Neo4j Aura Free, where the copied NC graph gives 77 and 143 ([docs/neo4j.md](docs/neo4j.md)).

## How Relate is used

![First Call's graph model: 9 labels and 11 relationship types, each with its count in the store; in navy, the walk every call list takes](docs/img/schema.svg)

- **Mode: single file.** `store/first-call.rl` (0.97 MB, committed) is the whole graph: 12,874 nodes and 19,046 relationships, under the figure's 9 labels and 11 relationship types.
- **Why this mode.** A judge can open the one file read-only with the `relate` CLI, in Neo4j Browser over Bolt or from a Claude client over MCP ([Neo4j's tools](docs/relate.md#open-it-in-neo4js-tools), [the agent](docs/agent.md)), and the tests run on the same bytes.
- **In the page: in memory.** relate-wasm 1.5.0 can't open `.rl` bytes, so the tab rebuilds the same graph from `web/data/graph.json`, written by the same build (docs/decisions/wasm.md).
- **Quantified path patterns with `ALL SHORTEST`.** The river walk is `MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)`, the sales chain is `(u)<-[:BUYS_FROM]-{0,3}(b:Utility)`, and `call_list_one` puts both in one statement.
- **The engine's own plan, and your own Cypher.** "Plan" reruns the shown statement as `PROFILE` and draws the operator tree Relate returns. The Edit tab runs your edit of it, read-only: a plan with a write operator is refused.
- **Rollback deletion in a worker.** Supporting records deletes each relationship on a store copy, reruns the page's statement, and recreates it when the list changes. The two Relate gaps that forced this are fixed upstream ([issues](docs/relate.md#reported-upstream)).

Why a graph and not SQL: one statement walks the river and the sales chain together and returns each path, which a duty officer reads out on the phone. Without the graph, the eval's model needed 11 to 26 tool calls, not 2 or 3.

## Where the data lives

`store/first-call.rl`, one Relate file, committed. With the [`relate` CLI](docs/relate.md#explore-the-store-with-relate) installed, this counts its nodes:

```sh
relate -d store/first-call.rl --read-only --mode table -c "MATCH (n) RETURN count(n) AS nodes"
```

## Limits

First Call answers "who is downstream of this outfall." It does not say who caused anything, and it says nothing about concentrations at anyone's tap.

- People served is SDWIS's figure for each system. A buyer may also have wells or other sellers, so not all of its water comes from this river; the page shows a conservative 47 systems and 1,069,372 people next to the headline.
- Hours are at mean annual flow unless "Hours at" picks a flow, and summer low flow is slower: Sanford is 285 h at July 10's flows, not 110. Tidal water gets no clock, and lock pools and lake reaches read "at least".
- The sales chain is SDWIS's, permanent links only. Against the 2025 local water supply plans, one pair differs: Harnett's purchase from Dunn, which SDWIS marks emergency.
- The build covers the Cape Fear basin only.
- Phone numbers are SDWIS administrative contacts, not duty lines.
- 150 of the picker's 759 outfalls (9 major) have a permit ICIS marks terminated, tagged "permit terminated <year>" and still counted.
- Source check confirms each river reach is downstream of the start, not the route between. If an agency doesn't answer, it uses responses recorded Dec 2 and says so.

More in [Reading the numbers honestly](docs/numbers.md#reading-the-numbers-honestly) and [What each row may claim](docs/numbers.md#what-each-row-may-claim).

## AI use

- **The agent** uses Anthropic's Claude. The in-page panel defaults to `claude-sonnet-5-5`; over MCP, the judge's own client picks the model. Its instructions are `agent/prompt.md`.
- **The project was built with AI coding tools.** Eric set the direction and made the decisions; Claude Code (Anthropic) drafted the spec and plan in `docs/` for his approval, then wrote and reviewed most of the code, tests and docs.

## Sources and license

All raw data is public and was fetched on 2026-11-13 by `pipeline/fetch.py`: NHDPlus V2.1, SDWIS and ICIS-NPDES through EPA ECHO, USGS NLDI, EPA's water system boundaries and NC DEQ's surface-water intake layer. Source check asks EPA Envirofacts and USGS NLDI live; the replay reads four copies of EPA's SDWIS download kept by the Internet Archive. Vendored code keeps its own license: relate-wasm 1.5.0 and neo4j-driver 6.3.2 (Apache-2.0), Leaflet 1.9.4 (BSD-2-Clause) and three OFL-1.1 fonts. Terms and prior work: [sources and licenses](docs/sources.md). MIT licensed (`LICENSE`).
