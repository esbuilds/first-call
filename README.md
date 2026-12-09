# First Call

[![CI](https://github.com/esbuilds/first-call/actions/workflows/ci.yml/badge.svg)](https://github.com/esbuilds/first-call/actions/workflows/ci.yml)

Rivers and water sales, walked as one Relate graph.

For the duty officer after a discharge into a river: each system downstream, in the order the river reaches its intake, then its buyers.

Relate, Neo4j's embedded graph database, runs the graph in your browser tab.

[Open the page](https://esbuilds.github.io/first-call/), [the judges page](https://esbuilds.github.io/first-call/judges.html), [five minutes](#setup-and-run), [the video](https://youtu.be/65ZBJbbVR98), [each criterion](#where-each-criterion-is-answered), [the same tools on any graph](#the-same-tools-on-any-graph), [how Relate is used](#how-relate-is-used).

![First Call with Holly Springs' row and its path open](docs/img/first-call.png)

1.3 million people are served by water systems that draw from the river below one NC outfall, or buy from one that does. The state's notice named 10. First Call lists 77: all 10, and 67 that buy water from a system on the list.

## What was checked

- **Notices.** Five DEQ notices named 11 systems (25 mentions), all on the lists. EPA's records matched all 879 sale records in the graph on Dec 2.
- **Source check.** All 139 Asheboro hops matched live Dec 2: 67 water sales active in EPA's SDWIS record and 72 river reaches downstream of the outfall on USGS's network. Rechecked Dec 8, then daily in [Actions](https://github.com/esbuilds/first-call/actions/workflows/daily-check.yml): sales live, reaches against the Dec 2 answer.
- **Two agents.** Asked the same 25 questions three times, Claude Sonnet 5.5 with this graph got all 57 list and count answers right. With web search it got 3 of 57 ([board](docs/agent.md#two-agents-same-25-questions)). Both got all 18 yes/no answers, graded against the same store; key committed with the store hash and timestamped Nov 30, before either ran.
- **Seal.** 7,280 call lists hashed Dec 8 and timestamped ([how](docs/proof.md)).
- **People.** 1,322,885 sums each system's reported people served; not a headcount.

Four Relate issues found here went upstream with repros; fixes for three (#1251, #1270, #1308) are released in relate-wasm 1.6.0 ([the list](docs/relate.md#reported-upstream)).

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

After a discharge into a river, a duty officer has to work out which water systems to call. Holly Springs buys water from Harnett Regional Water, which draws from the Cape Fear 174.4 river km below the Asheboro outfall. A river map alone does not show it, and the sales table alone does not tie it to the outfall. First Call finds towns like it.

Which relationships matter: one Cypher statement, `call_list_one`, walks the river from the outfall (`FLOWS_TO`), then the water sales up to three deep (`BUYS_FROM`), and returns the path behind every row.

Three more tabs (two under More):

- **Supporting records.** With the outfall's reach and intake operators fixed, 143 river links, intake links and sale records keep the same 77; removing any one changes the list (another order gives 142). Method: [Witness](https://devpost.com/software/witness-why-does-this-query-return-this-row)'s rollback deletion; here the tab tries each of 8,182 river, intake and sale links, in the transactions #1251 added ([how](docs/relate.md)).
- **Notice chain.** The list as the path a notice takes: at the top, the 10 river systems DEQ's notice named; under each, the systems that buy water from it, by SDWIS sale record. That is the channel the federal public-notice rule (40 CFR 141.201(c)(1)) sets for violations. A buyer with two sellers could sit under either ([more](docs/numbers.md)).
- **Past records.** A slider replays the list on four archived EPA files, 2021 to 2025. As EPA's records stood on Jul 23, 2021, Asheboro had 77 systems; it has 77 now, but not the same 77: 6 joined and 6 left ([more](docs/page.md)).

Measured in a [pre-registered eval](docs/agent.md#the-same-question-with-and-without-the-graph): with the graph, every run named every system; with raw files, Osborne's median run named 39 of 78.

## Setup and run

Five minutes on the hosted page:

1. [Asheboro](https://esbuilds.github.io/first-call/?start=NC0026123001): 77 systems, 1,322,885 people.
2. [Check all 139 links](https://esbuilds.github.io/first-call/?start=NC0026123001&try=second) with EPA and USGS, live: 139 of 139 passed on Dec 2.
3. [Holly Springs' row](https://esbuilds.github.io/first-call/?start=NC0026123001&row=NC0392050): it buys from Harnett Regional Water, whose intake is 174.4 river km downstream, 123 h.

More starts: [Outfall 002 under a 2019 NC consent order](https://esbuilds.github.io/first-call/?start=NC0003573002) (14), [a pin near Lillington](https://esbuilds.github.io/first-call/?start=pin:35.405,-78.81) (33), [Greensboro's Nov 16 diesel spill](https://esbuilds.github.io/first-call/?start=pin:36.08587,-79.79704) (78), [the Coats sewer overflow of Nov 22](https://esbuilds.github.io/first-call/?start=pin:35.40662,-78.68063) (33) and [storm mode over the upper basin](https://esbuilds.github.io/first-call/?start=box:35.5,-80.3,36.4,-78.8) (29 major outfalls at once, 94 systems).

No clone, with Relate's CLI (`curl -sSfL https://relatedb.ai/install.sh | bash`, then `export PATH="$HOME/.local/bin:$PATH"`):

```sh
relate --load https://raw.githubusercontent.com/esbuilds/first-call/main/store/first-call.rl --mode table -c "MATCH (:Outfall {id: 'NC0026123001'})-[:DISCHARGES_TO]->(s0:Seg) MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility) MATCH ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s) MATCH sales = (u)<-[:BUYS_FROM]-{0,3}(b:Utility) WHERE all(r IN relationships(sales) WHERE r.availability = 'P') AND all(x IN nodes(sales)[1..-1] WHERE x.active) AND (size(relationships(sales)) = 0 OR b.active) WITH DISTINCT b RETURN count(b) AS systems, sum(b.population) AS people"
```

```text
+---------+---------+
| systems | people  |
+---------+---------+
| 77      | 1322885 |
+---------+---------+
```

For Claude Code, read-only:

```sh
claude mcp add --scope user first-call -- relate serve --database :memory: --load https://raw.githubusercontent.com/esbuilds/first-call/main/store/first-call.rl --read-only --mcp stdio
```

From a clone you need `git`, `make`, `python3` 3.9 or later and a browser. Nothing gets installed, no key is needed, and only the live checks reach outside your machine.

Ask, in the Tools tab, is optional: paste an Anthropic API key (model `claude-sonnet-5-5`). The key is never stored and goes only to api.anthropic.com. With no key, Ask replays 7 answers recorded with `claude-opus-5-5` on Nov 28, 2026. Over MCP, your own Claude client answers.

```sh
git clone https://github.com/esbuilds/first-call.git first-call
cd first-call
make demo
```

Then open http://127.0.0.1:8000/. The 77 opens the Cypher drawer on `call_list_one`, where "Plan" draws Relate's `PROFILE` tree; under Oak Island's path, "What's upstream of this tap?" walks the same edges backwards to 609 permitted outfalls.

More in [the page in detail](docs/page.md).

## Where each criterion is answered

| Criterion | Where to look | Rerun it |
|---|---|---|
| Relate and connected context (30) | [How Relate is used](#how-relate-is-used). Plan shows each operator's `PROFILE` fields. [Without one sale record](https://esbuilds.github.io/first-call/?start=NC0026123001&cut=NC0351070%3ENC0343045), the list is 61 systems. | the full call list command in [Explore the store with Relate](docs/relate.md#explore-the-store-with-relate) prints `77 systems, 1,322,885 people`; `.venv/bin/pytest -q tests/pipeline/test_strike.py` |
| Functionality and completeness (25) | [Setup and run](#setup-and-run). The hosted page or `make demo`, no install or key, online or off. A plain-Python walk agrees with the Cypher on all 759 outfalls. | `.venv/bin/pytest -q tests/pipeline/test_oracle.py` |
| Usefulness (20) | 77 systems, intakes in arrival order, with river km, hours, people served and SDWIS contacts, on a Print call sheet. [Five DEQ notices, replayed](docs/numbers.md#five-deq-notices-replayed): every system they name is on the list. | `.venv/bin/pytest -q tests/pipeline/test_notices.py` |
| Documentation and reproducibility (15) | [The numbers](docs/numbers.md) maps every figure to its query and its test; every command here and in `docs/` runs in the test suite. [Rebuild and test](docs/relate.md#rebuild-and-test) rebuilds the store from public data. | `.venv/bin/pytest -q tests/pipeline/test_readme_commands.py` |
| Creativity (10) | A 50-mile circle holds 2 of the 10 notice systems; the river walk finds all ten. A sample handoff plays a two-shift exercise, written to the graph in the tab. | `node --test tests/web/calllist.test.mjs` |
| AI and agentic capabilities (not scored on its own) | [The agent](docs/agent.md): every system an answer names is marked "path" or "no path in the graph". | `node --test tests/web/agent.test.mjs` |

Apart from the oracle, the commands need [Rebuild and test](docs/relate.md#rebuild-and-test).

## The same tools on any graph

[The any-graph page](https://esbuilds.github.io/first-call/anygraph.html) runs the page's tools on any graph you can describe in a short JSON profile. On NC water it gives the same 77 and 143. It opens three more: Relate's 43 crates and rustls 0.23.45 (22 reach it), Neo4j's 40 npm packages before Sep 8, 2025 (16 admitted a compromised release), and FDA predicate lineage from Draeger's 2008 recall (15 later clearances cite the 2 it names). Each is a path in the data, not a finding about the code or the device.

Load a graph takes your own graph.json, or copies one in from Neo4j, read-only, without saving the password. Tested on Neo4j Aura Free (77 and 143, [docs/neo4j.md](docs/neo4j.md)).

## How Relate is used

![First Call's graph model: 9 labels, 11 relationship types and their counts; in navy, the walk every call list takes](docs/img/schema.svg)

- **Mode: single file.** `store/first-call.rl` (0.98 MB, committed) is the whole graph: 12,874 nodes and 19,046 relationships.
- **Why this mode.** A judge can open the one file read-only with the `relate` CLI, in Neo4j Browser over Bolt or from a Claude client over MCP ([Neo4j's tools](docs/relate.md#open-it-in-neo4js-tools), [the agent](docs/agent.md)), and the tests run on the same bytes.
- **Which mode the page runs.** relate-wasm 1.6.0 can't open `.rl` bytes, so the main page builds an in-memory store from `web/data/graph.json` on every load; only the Edit tab opens a store saved in the browser (OPFS), read-only.
- **Quantified path patterns with `ALL SHORTEST`.** `call_list_one` and the no-clone line in Setup.
- **The engine's own plan, and your own Cypher.** "Plan" draws the shown statement's `PROFILE` tree. The Edit tab runs your edit of it, read-only: a plan with a write operator is refused.
- **Rollback deletion in a worker.** Supporting records deletes on a store copy inside transactions, released in relate-wasm 1.6.0 after report #1246 ([issues](docs/relate.md#reported-upstream)).

Why a graph and not SQL: one statement walks the river and the sales chain together and returns each path, which a duty officer reads out on the phone. Without the graph, the eval's model needed 11 to 26 tool calls, not 2 or 3.

## Where the data lives

`store/first-call.rl`, one Relate file, committed.

## Limits

First Call answers "who is downstream of this outfall." It does not say who caused anything, and the call list carries nothing about concentrations at anyone's tap. Lab record counts EPA's 2013 to 2016 survey samples for 1,4-dioxane against it, not a statement about anyone's water today.

- People served is SDWIS's figure for each system. A buyer may also have wells or other sellers, so not all of its water comes from this river; the page shows a conservative 47 systems and 1,069,372 people next to the headline.
- Hours are for a release's peak, not its leading edge, at mean annual flow unless "Hours at" picks a flow; summer low flow is slower: Sanford is 285 h at July 10's flows, not 110. Tidal water gets no clock, and lock pools and lake reaches read "at least".
- The sales chain is SDWIS's, permanent links only. Against the 2025 local water supply plans, one pair differs: Harnett's purchase from Dunn, which SDWIS marks emergency.
- The main page covers the Cape Fear basin; [nc.html](https://esbuilds.github.io/first-call/nc.html) covers North Carolina in river km only, without the flow clock, Notice chain or other tabs.
- Phone numbers are SDWIS administrative contacts, not duty lines.
- 150 of the picker's 759 outfalls (9 major) have a permit ICIS marks terminated, tagged "permit terminated <year>" and still counted.
- Source check confirms each river reach is downstream of the start, not the route between. It asks the datasets the store was built from, so it catches build errors and stale records, not agency errors. If an agency doesn't answer, it uses responses recorded Dec 2 and says so.

More in [Reading the numbers honestly](docs/numbers.md#reading-the-numbers-honestly) and [What each row may claim](docs/numbers.md#what-each-row-may-claim).

## AI use

- **The agent** uses Anthropic's Claude (model and key: [Setup and run](#setup-and-run)); instructions in `agent/prompt.md`.
- **The project was built with AI coding tools.** Eric set the direction and made the decisions; Claude Code (Anthropic) drafted the spec and plan in `docs/` for his approval, then wrote and reviewed most of the code, tests and docs.

## Sources and license

All raw data is public and was fetched on 2026-11-13 by `pipeline/fetch.py`: NHDPlus V2.1, SDWIS and ICIS-NPDES through EPA ECHO, USGS NLDI, EPA's water system boundaries and NC DEQ's surface-water intake layer. Vendored code keeps its own license; terms and prior work: [sources and licenses](docs/sources.md). MIT licensed (`LICENSE`).
