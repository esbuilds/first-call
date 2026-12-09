# The agent and the eval

## The same question with and without the graph

`eval/` holds a pre-registered comparison, committed before any live run (`eval/PREREGISTRATION.md`, commit d45fdbc). One model (`claude-sonnet-5-5`, medium effort) gets the same spill question two ways: with four file tools over seven of the public files the pipeline downloads, and with Relate's MCP server on the committed store. The flat arm reads those downloads as the pipeline fetched them; the graph also uses service areas, a state outline, dam and gauge data that the flat arm does not get. Three outfalls (Asheboro, Chemours, Osborne), three runs each way, 18 runs. Code grades every answer against the call list the graph computes, and every result row carries the pre-registration commit's hash.

The runs were made on 2026-11-28 and cost $4.43 in all. `eval/results/REPORT.md` has the tables and the transcripts are beside the rows. The pass line is met:

- With the graph, median recall is 1.00 on Asheboro, Chemours and Osborne. The median run makes 3 tool calls, and no run leaves a system off the list.
- With flat files, Asheboro's median run names 75 of 77 (recall 0.97, 2 absent), makes 17 tool calls, and names 30 systems that are not on the list in every run.
- With flat files, Chemours' median run names all 14 (recall 1.00) in 16 tool calls.
- With flat files, Osborne's median run names 39 of 78 (recall 0.50). Its three runs leave 39, 13 and 68 absent.
- The state's notice names ten systems about Asheboro. Both arms name all ten in every run. This is an outside check, not part of the pass line.

We said in advance that, at Asheboro, the flat files would either leave at least 15 of the 77 systems off or need at least three times the graph's tool calls. They left 2 off, but needed 17 tool calls where the graph needed 3.

The schema-only arm (the graph with no query given) ran once, in the pilot. Its first open-ended path query stopped Relate's MCP server, and every later call failed, so the full run left it out. It is optional and is not in the pass line.

`make eval-dry` (`python -m eval.harness --dry-run`) runs all 18 with a scripted stub and no API calls (`test_dry_run_completes_18_runs_with_zero_network_calls`, tests/eval/test_eval.py). A live run needs `pip install -r eval/requirements.txt` and your own key. `make demo` needs neither.

### We tried a model in the tab

We ran open-weights Qwen3.5 models in Chrome on WebGPU through WebLLM, with no key and no hosted model, against the page's own graph tools. The downloads are 444 MB for 0.8B, 1.08 GB for 2B and 2.39 GB for 4B. In a one-run pilot the two smaller sizes didn't hold up. The 2B made the right call on 2 of 3 spills with a short prompt and 0 of 3 with the page's own prompt, and typed PWSIDs that don't exist. The 0.8B made it on 0 of 1. The 4B then ran under its own pre-registration (`eval/open/PREREGISTRATION.md`, results in `eval/open/REPORT.md`): three spills, three runs each, once with the graph tools and once with the same flat files as the eval above. With the graph it made the right call 9 of 9 times and gave the full list in its own words in the median run on every spill (one run named 13 of Chemours' 14). From the files it gave 0 systems in all 9 runs. It's too slow for a five-minute visit: the first download took 58 s here, the first token comes about 5.5 s after the question, and an answer takes 26 to 101 s. So the page shows these as recorded rows rather than loading a model. The answer from the graph still paints in about 40 ms, and a cold load stays at 29 requests and 13.4 MB of files, none of it a model. `make eval-open` reruns it for free on any machine with WebGPU.

## Two agents, same 25 questions

On the page: [eval.html#two-agents](https://esbuilds.github.io/first-call/eval.html#two-agents).

**The split, as agreement with answers committed before any run.** The same 25 questions went to two agents, three runs each:

| | Yes/no (6 questions x 3 runs) | Lists and counts (19 questions x 3 runs) | Mean list recall per run (lenient) |
|---|---|---|---|
| Graph agent | 18 of 18 | 57 of 57 | 1.00, 1.00, 1.00 |
| Web agent | 18 of 18 | 3 of 57 | 0.16, 0.28, 0.20 |

The web agent's 3 are question 8 (which systems Oak Island buys from), right in all three runs. Of its other 54 list and count answers, 42 were "unknown" and 12 were wrong.

**What sits under those numbers.**

- **The timeout hint did a lot of work.** In 57 of the graph agent's 75 answers, at least one of its queries ran past 10 seconds. The tool then replied "Query timed out after 10 s. To check reachability, use ANY SHORTEST with an upper bound." That hint was added after a pre-run test, where the graph agent's Q3 walks timed out and its fallback found 3 of the 10 river systems. `eval/web/KEY.md` says so.
- **The tool refused 8 queries** for a variable-length path with no upper bound. The refusal tells the agent how to bound the path.
- **One graph result was cut at 8,000 characters.** The cut keeps whole rows and says how many rows were dropped.
- **The answer key and the graph agent read the same store.** Each key answer is that store's answer to the question's Cypher, so this board measures how reliably each agent gets to what the store holds, not whether the store matches the world. The store itself is checked against [five DEQ notices](numbers.md#five-deq-notices-replayed): every system they name is on its list. That check covers the river walk; no notice names a buyer.
- **Name format:** list questions are scored two ways. Strict credits PWSIDs and SDWIS names only; lenient also credits common names from a frozen table. Lenient raised the web agent's mean list recall in two runs (0.19 to 0.28, 0.17 to 0.20) and changed no question from wrong to right.

**Rebuilt from the agencies.** The board grades against this graph, so it can't say whether the graph is right. Two checks speak to that. First, [five past DEQ notices](numbers.md#five-deq-notices-replayed) name 25 systems, and the walk has all 25. Second, on 2026-12-05 a script that never read this repo rebuilt Asheboro's list from live agency data. It started from the 10 systems DEQ's notice named, checked each one's intake (NC OneMap's water sources layer) against the USGS NLDI downstream path from the plant, and followed up to three purchase hops in EPA's SDWIS through Envirofacts. It gave the same 77 systems row for row, with none only in this graph and none only in EPA's records, and the same 1,322,885 people. All 67 sale hops are active, non-emergency connections in EPA's records. All 10 river systems have an intake on the USGS path: 8 on the reach itself, and Sanford's and Harnett Regional's 52 m and 102 m off it, inside a 150 m allowance for intakes that snap to a side tributary. What it doesn't show:

- It reads the same agency datasets the store was built from, so it catches build errors and stale data, not errors in the agencies' own records.
- 6 of the 67 buyers also have their own wells or intakes in EPA's records, and they serve 156,706 people. "People served" is the population of connected systems, not the number of people drinking Cape Fear water.
- Emergency-only connections are left out. Counting them gives 104 buyers and 114 systems, the same list as the page's emergency toggle.

**Setup.**
- Both agents ran `claude-sonnet-5-5` at medium effort, with at most 15 turns per question, the same shared prompt (`eval/web/prompt.md`) and the same answer format. The prompt asks for answers based on what the tools return in the session, or "unknown".
- The graph agent had one tool, `read_cypher`, plus the schema (`eval/web/schema.md`). It had no saved queries and no code tool.
- The web agent had web search and web fetch, which can run code that filters results and reads whole documents.
- Pages a graph query or a direct fetch returns are cut at about 8,000 characters; KEY.md lists every setting.

**What was fixed before the run.** The questions, answer key, alias table, prompt, schema, KEY.md, scorer and runner were committed (tag web-key-v8) and stamped with OpenTimestamps. The stamps are anchored in Bitcoin block 978216, mined at 09:26 PT on 2026-11-30. The run started at 11:08 PT and finished at 12:09, for $5.22 in 430 requests. Two earlier three-question slices were pipeline tests before the stamp and are not on the board. The key was stamped on the store as it stood then. The store has since been rebuilt (two lake intakes now reach the river, and permits carry their status), and all 25 key answers are unchanged on the rebuilt store ([RECHECK-2026-12-01.md](../eval/web/RECHECK-2026-12-01.md); `tests/web/web_key.test.mjs` checks it).

**Scope.** This is 25 questions about one basin, one model and three runs per agent. It shows how the two agents did on these questions, not a rate for other questions.

**Files.**
- Questions, key and rules: `eval/web/KEY.md`.
- Scores and every miss: `eval/web/SCORES.md`.
- Transcripts: `eval/web/transcripts/`. Fetched pages are reduced to URL, length and SHA-256, and web code output to its first 300 characters.
- Untrimmed transcripts are available on request and check against `eval/web/untrimmed-manifest.json`.
- No final reply from either agent uses the flagged wording (affected, at risk, contaminated, unsafe, exposed, exposure, danger, failed to notify).

**Rerun all.** Under the board on the eval page, one button reruns in the tab every Cypher statement the graph agent wrote in the Nov 30 run that returned rows, 209 of them (`web/data/reruns.json`, written by `node tools/export_reruns.mjs` from `eval/web/transcripts/graph/`, with the SHA-256 of each statement's recorded rows). Each runs in the Edit tab's worker with its 5 s stop and is checked against the rows it returned then. On relate-wasm 1.6.0, 205 give the same rows in the same order, in about 17 s. Run 1, question 17, statement 4 and run 3, question 16, statement 6 give the same rows in another order: neither has an `ORDER BY`. Run 2, question 24, statement 3 gives other rows: it ends in `LIMIT 3` with no `ORDER BY`. Run 3, question 23, statement 1 walks `FLOWS_TO` up to 60 deep from every reach with no start or end bound; 1.6.0 refuses it at about 5 s at its 256 MB limit on one value, and the native CLI finished it inside 10 s. On 1.5.0 it was 207 of 209, with that walk stopped at 5 s. The 98 statements that errored in the run, and the 1 whose result was cut, aren't rerun. The recorded statements skip the Edit tab's keyword scan for `CALL` only, since they call the read-only full-text index and use `CALL { }`; every other write word and every write operator is still refused. `node --test tests/web/reruns.test.mjs` pins all of it.

### Any answer, checked against the graph

[On the eval page](https://esbuilds.github.io/first-call/eval.html#check), under the board, a box takes any text that names water systems (a chatbot's answer, a notice, a news story) and marks each system against the call list from an outfall: "path" with its river km, "no path in the graph", "not in this graph" for a PWSID the graph doesn't hold, or "not checked" when a name fits no system or several. It runs `call_list_one` once per check, not once per name, and no model. The text isn't changed. A summary line counts the systems named, those with a path and those without, and the systems on the list that the text leaves out. If any name wasn't checked, that last count reads "up to", since the unchecked name may be one of them.

Names without a PWSID go through the eval's frozen alias table first (`eval/web/aliases.json`, copied to `web/data/aliases.json` by `pipeline/build_store.py`). A common name that fits one system is checked as that system, unless it is part of a water body's name ("Lake Benson" is Raleigh's reservoir, not the Town of Benson). A PWSID covers the name before it and every name in its table row.

Three recorded spill-eval answers are seeded, as the model wrote them. `?check=osborne-flat-3` opens the Osborne answer from the same public files with no graph: 15 systems named, 10 with a path from the outfall, 5 without, and 68 systems on the graph's list that it leaves out. The other two are Asheboro without the graph (run 2) and with it (run 1). Over all 18 recorded answers, the systems with a path equal the harness's hits and the systems left out equal its misses, every one. Every one of the alias table's 112 one-system names resolves to its system. `node --test tests/web/check_answer.test.mjs` checks all of that.

### Hop Decay: the same chains, one named link at a time

The board asked each agent to find the systems. Hop Decay (Dec 2) hands both agents each link instead, so web search doesn't have to find anything. `tools/hop_set.py` cuts every system on the board's 9 list answers into one shortest chain of river, sale and storm-box hops: 179 chains, 93 hops on them plus 39 controls, each a yes/no question with its own Cypher. The questions, key, rules (`eval/hops/REPORTING.md`) and the cutting script were anchored in Bitcoin block 978494 before any model ran. Two runs each, Claude Sonnet 5.5, $11.75.

The graph agent got all 186 chain hops and all 78 controls right. Web search got 175 of 186 and 67 of 78. The share of chains with every hop right, by chain length 1 to 4, was 100%, 97%, 86% and 43% for web search and 100% at every length for the graph. On the board, web search found 44%, 11%, 1% and 0% of the same chains (lenient). Web search also hedged on 37% to 43% of chain hops, and answered 25 hops and 34 controls with no tool call at all (counted after the run, not pre-registered).

The caveat is in the name: a hop question names both systems and the link, so this measures checking, not finding. Every table is in `eval/hops/RESULTS.md`, written by `eval.hops_report` from the run files, and the chart is on [the eval page](https://esbuilds.github.io/first-call/eval.html#hops). `tools/check_hops.py` checks every number on the chart against it.

## The agent (optional; needs a key or a Claude client, and network)

The map and call list work with neither. The agent drafts a call sheet from the graph's paths, declines questions the graph can't answer ("is my water safe?") and anything off-topic in one line, and answers "no path" with the query when there isn't one. A human sends every notice.

**In the page (bring your own key).** Open "Ask" in the right column, paste an Anthropic API key, and ask, for example, "Who do I call about the Asheboro discharge?" or "Will it reach Raleigh?". The key stays in that tab's memory: it is not stored, logged, or sent anywhere except `api.anthropic.com`. Reloading clears it. The default model is `claude-sonnet-5-5` (Opus 5.5 and Haiku 5.5 are in the menu). Each request may take up to 120 s (docs/decisions/agent.md), the panel shows elapsed seconds while it waits, and a run is capped at 6 tool calls. Its tools are `find_start`, `downstream_call_list`, `explain_path`, `upstream_outfalls` and `what_if_intake_closed`, which run the same templates against the in-tab database. Under every answer, live or replayed, the panel checks each system the answer names with `reach_check_row` from the answer's outfall and shows a chip: a path with its river km and the river system it comes through, "no path in the graph", or "not checked" when a name matches no system, or a name of two or more words matches several. A one-word name several systems share is checked as the one of them on the answer's call list (by the town's own name when several are), and pronouns and river names are skipped. A chip opens its `reach_check_row` run in the Cypher drawer. The checks run in the tab when the answer is shown, call no model, and never change the answer's text ("checkClaims: Oak Island has a path at river km 357.7 via Brunswick County, Raleigh has none", tests/web/agent.test.mjs; "a replayed answer gets its path chips...", tests/web/replay.test.mjs). It writes nothing. The agent's call list is `call_list_one` for an outfall and `call_list_one_seg` for a point, the statements the page runs; a withdrawal from a utility's intake stays on the two-query walk. `downstream_call_list` starts from an outfall (a discharge), a utility's river intake (a withdrawal, for example "Fuquay-Varina wants 6 million gallons a day from Sanford's plant. Who is downstream of that?") or a lat/lon (a proposed site, snapped like Drop a pin). Claude Desktop takes the first two; a map point needs the page.

**Ask without a key.** `web/data/runs/` holds seven recorded answers, made on 2026-11-28 with `claude-opus-5-5` through `make record`. With its key field empty, the Ask panel lists the recorded questions. Clicking one runs the recorded tool calls again in your tab and compares each result's SHA-256 with the recording, then shows the recorded answer, labelled with its model and date. The queries are live; only the wording is a recording. `?ask=<id>` opens one directly (the ids are in `web/data/runs/index.json`). Recordings come from `tools/record_runs.mjs` (`make record`), which reads `ANTHROPIC_API_KEY` from the environment and never writes it. `make record-dry` runs the same script with a scripted stand-in: no key, no network, seven recordings written to a temp folder. The seventh, "Does the Asheboro discharge reach Raleigh or Oak Island?", replays with both path chips. A test re-runs every committed recording and fails if the graph has moved; with none committed it passes ("guard: every recording in web/data/runs/ still matches the graph and its index hash (passes with none)", tests/web/replay.test.mjs).


**Results an agent can read.** With `--mode jsonl`, the `relate` CLI (1.3.0) prints one JSON object per row, and a row cap says how much it held back:

```sh
relate -d store/first-call.rl --read-only --mode jsonl --max-rows 3 -c "MATCH (u:Utility) RETURN u.pwsid AS pwsid ORDER BY pwsid"
```

```text
{"pwsid":"GA2810007"}
{"pwsid":"NC0100010"}
{"pwsid":"NC0102010"}
{"rowCap":{"kept":3,"total":700}}
```

Its warning on stderr names the fix: "pass --max-rows 0 for all rows, or page with SKIP/LIMIT". A typo comes back as JSON with the column, and the command exits 6:

```sh
relate -d store/first-call.rl --read-only --mode jsonl -c "MATCH (u:Utility) RETRUN u.pwsid"
```

```text
{"error":{"code":"validation_error","exit_code":6,"kind":"syntax","message":"syntax error: parse error: unexpected token \"RETRUN\"   MATCH (u:Utility) RETRUN u.pwsid                     ^","retryable":false,"column":19,"source":"MATCH (u:Utility) RETRUN u.pwsid"}}
```

`relate skill install --agent claude-code` copies Relate's own agent skill into `~/.claude/skills/relate`; without `--agent` it installs into every agent it detects, and `relate skill check` says whether the copy matches the CLI.

**Through Relate's MCP server (Claude Desktop or Claude Code).** Needs the `relate` CLI and the Python setup in [Rebuild and test](relate.md#rebuild-and-test), plus your own Claude client and network.

```sh
make agent
```

This copies the shipped store to `store/first-call.work.rl` (once) and prints a Claude Desktop config with this checkout's absolute paths. Paste it under `mcpServers` in `claude_desktop_config.json`, restart Claude Desktop, and paste `agent/prompt.md` into a Project's instructions. For Claude Code, run `claude --append-system-prompt-file agent/prompt.md` in the repo and approve the `.mcp.json` server. Claude Desktop serves the store `--read-only`, because it starts a second server for Cowork and Code sessions and a writer would lock the file. The agent only reads; the shipped store is never written (`test_mcp_tools_and_hero` checks its hash). A rebuild with `make store` leaves the work copy alone, so delete it after a rebuild and run `make agent` again.

