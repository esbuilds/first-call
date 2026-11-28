# The agent and the eval

Moved out of the README on 2026-11-28 so its first screens stay short. The words are unchanged.

## The same question with and without the graph

`eval/` holds a pre-registered comparison, committed before any live run (`eval/PREREGISTRATION.md`, commit d45fdbc). One model (`claude-sonnet-5-5`, medium effort) gets the same spill question two ways: with four file tools over seven of the public files the pipeline downloads, and with Relate's MCP server on the committed store. The flat arm reads those downloads as the pipeline fetched them; the graph also uses service areas, a state outline, dam and gauge data that the flat arm does not get. Three outfalls (Asheboro, Chemours, Osborne), three runs each way, 18 runs. Code grades every answer against the call list the graph computes, and every result row carries the pre-registration commit's hash.

The runs were made on 2026-11-28 and cost $4.43 in all. `eval/results/REPORT.md` has the tables and the transcripts are beside the rows. The pass line is met:

- With the graph, median recall is 1.00 on Asheboro, Chemours and Osborne. The median run makes 3 tool calls, and no run leaves a system off the list.
- With flat files, Asheboro's median run names 75 of 77 (recall 0.97, 2 absent), makes 17 tool calls, and names 30 systems that are not on the list in every run.
- With flat files, Chemours' median run names all 14 (recall 1.00) in 16 tool calls.
- With flat files, Osborne's median run names 39 of 78 (recall 0.50). Its three runs leave 39, 13 and 68 absent.
- The state's notice names ten systems about Asheboro. Both arms name all ten in every run. This is an outside check, not part of the pass line.

The pass line's flat-arm test is met on tool calls (17 against 3), not on absent systems (2 on Asheboro, where the line asks for 15).

The schema-only arm (the graph with no query given) ran once, in the pilot. Its first open-ended path query stopped Relate's MCP server, and every later call failed, so the full run left it out. It is optional and is not in the pass line.

`make eval-dry` (`python -m eval.harness --dry-run`) runs all 18 with a scripted stub and no API calls (`test_dry_run_completes_18_runs_with_zero_network_calls`, tests/eval/test_eval.py). A live run needs `pip install -r eval/requirements.txt` and your own key. `make demo` needs neither.

### We tried a model in the tab

We ran open-weights Qwen3.5 models in Chrome on WebGPU through WebLLM, with no key and no hosted model, against the page's own graph tools. The downloads are 444 MB for 0.8B, 1.08 GB for 2B and 2.39 GB for 4B. In a one-run pilot the two smaller sizes didn't hold up. The 2B made the right call on 2 of 3 spills with a short prompt and 0 of 3 with the page's own prompt, and typed PWSIDs that don't exist. The 0.8B made it on 0 of 1. The 4B then ran under its own pre-registration (`eval/open/PREREGISTRATION.md`, results in `eval/open/REPORT.md`): three spills, three runs each, once with the graph tools and once with the same flat files as the eval above. With the graph it made the right call 9 of 9 times and gave the full list in its own words in the median run on every spill (one run named 13 of Chemours' 14). From the files it gave 0 systems in all 9 runs. It's too slow for a five-minute visit: the first download took 58 s here, the first token comes about 5.5 s after the question, and an answer takes 26 to 101 s. So the page shows these as recorded rows rather than loading a model. The answer from the graph still paints in about 40 ms, and a cold load stays at 28 requests and 13.4 MB of files, none of it a model. `make eval-open` reruns it for free on any machine with WebGPU.

## The agent (optional; needs a key or a Claude client, and network)

The map and call list work with neither. The agent drafts a call sheet from the graph's paths, declines questions the graph can't answer ("is my water safe?") and anything off-topic in one line, and answers "no path" with the query when there isn't one. A human sends every notice.

**In the page (bring your own key).** Open "Ask" in the right column, paste an Anthropic API key, and ask, for example, "Who do I call about the Asheboro discharge?" or "Will it reach Raleigh?". The key stays in that tab's memory: it is not stored, logged, or sent anywhere except `api.anthropic.com`. Reloading clears it. The default model is `claude-sonnet-5-5` (Opus 5.5 and Haiku 5.5 are in the menu). Each request may take up to 120 s (docs/decisions/agent.md), the panel shows elapsed seconds while it waits, and a run is capped at 6 tool calls. Its tools are `find_start`, `downstream_call_list`, `explain_path`, `upstream_outfalls` and `what_if_intake_closed`, which run the same templates against the in-tab database. Under every answer, live or replayed, the panel checks each system the answer names with `reach_check_row` from the answer's outfall and shows a chip: a path with its river km and the river system it comes through, "no path in the graph", or "not checked" when a name matches no system or more than one. A chip opens its `reach_check_row` run in the Cypher drawer. The checks run in the tab when the answer is shown, call no model, and never change the answer's text ("checkClaims: Oak Island has a path at river km 357.7 via Brunswick County, Raleigh has none", tests/web/agent.test.mjs; "a replayed answer gets its path chips...", tests/web/replay.test.mjs). It writes nothing. The agent's call list is `call_list_one` for an outfall and `call_list_one_seg` for a point, the statements the page runs; a withdrawal from a utility's intake stays on the two-query walk. `downstream_call_list` starts from an outfall (a discharge), a utility's river intake (a withdrawal, for example "Fuquay-Varina wants 6 million gallons a day from Sanford's plant. Who is downstream of that?") or a lat/lon (a proposed site, snapped like Drop a pin). Claude Desktop takes the first two; a map point needs the page.

**Ask without a key.** `web/data/runs/` holds seven recorded answers, made on 2026-11-28 with `claude-opus-5-5` through `make record`. With its key field empty, the Ask panel lists the recorded questions. Clicking one runs the recorded tool calls again in your tab and compares each result's SHA-256 with the recording, then shows the recorded answer, labelled with its model and date. The queries are live; only the wording is a recording. `?ask=<id>` opens one directly (the ids are in `web/data/runs/index.json`). Recordings come from `tools/record_runs.mjs` (`make record`), which reads `ANTHROPIC_API_KEY` from the environment and never writes it. `make record-dry` runs the same script with a scripted stand-in: no key, no network, seven recordings written to a temp folder. The seventh, "Does the Asheboro discharge reach Raleigh or Oak Island?", replays with both path chips. A test re-runs every committed recording and fails if the graph has moved; with none committed it passes ("guard: every recording in web/data/runs/ still matches the graph and its index hash (passes with none)", tests/web/replay.test.mjs).


**Through Relate's MCP server (Claude Desktop or Claude Code).** Needs the `relate` CLI and the Python setup in [Rebuild and test](relate.md#rebuild-and-test), plus your own Claude client and network.

```sh
make agent
```

This copies the shipped store to `store/first-call.work.rl` (once) and prints a Claude Desktop config with this checkout's absolute paths. Paste it under `mcpServers` in `claude_desktop_config.json`, restart Claude Desktop, and paste `agent/prompt.md` into a Project's instructions. For Claude Code, run `claude --append-system-prompt-file agent/prompt.md` in the repo and approve the `.mcp.json` server. Claude Desktop serves the store `--read-only`, because it starts a second server for Cowork and Code sessions and a writer would lock the file. The agent only reads; the shipped store is never written (`test_mcp_tools_and_hero` checks its hash). A rebuild with `make store` leaves the work copy alone, so delete it after a rebuild and run `make agent` again.

