# The agent and the eval

Moved out of the README on 2026-11-28 so its first screens stay short. The words are unchanged.

## The same question with and without the graph (pre-registered, not yet run)

`eval/` holds a pre-registered comparison. One model (`claude-sonnet-5-5`) gets the same spill question two ways: with file tools over the raw public files the pipeline reads, and with Relate's MCP server on the committed store. Three outfalls, three runs each, 18 runs. Code grades every answer against `pipeline.queries.call_list`. The pass line, the budgets and what happens on a miss were committed in `eval/PREREGISTRATION.md` before any live run, and every result row carries that commit's hash.

`make eval-dry` (`python -m eval.harness --dry-run`) runs all 18 with a scripted stub and no API calls (`test_dry_run_completes_18_runs_with_zero_network_calls`, tests/eval/test_eval.py). A live run needs `pip install -r eval/requirements.txt` and your own key. `make demo` needs neither.

No live run has been made, so there is no result to report: `eval/results/` does not exist yet.

## The agent (optional; needs a key or a Claude client, and network)

The map and call list work with neither. The agent drafts a call sheet from the graph's paths, declines questions the graph can't answer ("is my water safe?") and anything off-topic in one line, and answers "no path" with the query when there isn't one. A human sends every notice.

**In the page (bring your own key).** Open "Ask" in the right column, paste an Anthropic API key, and ask, for example, "Who do I call about the Asheboro discharge?" or "Will it reach Raleigh?". The key stays in that tab's memory: it is not stored, logged, or sent anywhere except `api.anthropic.com`. Reloading clears it. The default model is `claude-sonnet-5-5` (Opus 5.5 and Haiku 5.5 are in the menu). Each request may take up to 120 s (docs/decisions/agent.md), the panel shows elapsed seconds while it waits, and a run is capped at 6 tool calls. Its tools are `find_start`, `downstream_call_list`, `explain_path`, `upstream_outfalls` and `what_if_intake_closed`, which run the same templates against the in-tab database. Under every answer, live or replayed, the panel checks each system the answer names with `reach_check_row` from the answer's outfall and shows a chip: a path with its river km and the river system it comes through, "no path in the graph", or "not checked" when a name matches no system or more than one. A chip opens its `reach_check_row` run in the Cypher drawer. The checks run in the tab when the answer is shown, call no model, and never change the answer's text ("checkClaims: Oak Island has a path at river km 357.7 via Brunswick County, Raleigh has none", tests/web/agent.test.mjs; "a replayed answer gets its path chips...", tests/web/replay.test.mjs). It writes nothing. The agent's call list is `call_list_one` for an outfall and `call_list_one_seg` for a point, the statements the page runs; a withdrawal from a utility's intake stays on the two-query walk. `downstream_call_list` starts from an outfall (a discharge), a utility's river intake (a withdrawal, for example "Fuquay-Varina wants 6 million gallons a day from Sanford's plant. Who is downstream of that?") or a lat/lon (a proposed site, snapped like Drop a pin). Claude Desktop takes the first two; a map point needs the page.

**Ask without a key (built; no recordings committed yet).** `web/data/runs/index.json` is an empty list today, so the panel's recorded-question list stays hidden and there is nothing to replay. Once runs are recorded, the Ask panel with its key field empty lists the recorded questions. Clicking one runs the recorded tool calls again in your tab and compares each result's SHA-256 with the recording, then shows the recorded answer, labelled with its model and date. The queries are live; only the wording is a recording. `?ask=<id>` opens one directly (the ids will be in `web/data/runs/index.json`). Recordings come from `tools/record_runs.mjs` (`make record`), which reads `ANTHROPIC_API_KEY` from the environment and never writes it. `make record-dry` runs the same script with a scripted stand-in: no key, no network, seven recordings written to a temp folder. The seventh, "Does the Asheboro discharge reach Raleigh or Oak Island?", replays with both path chips. A test re-runs every committed recording and fails if the graph has moved; with none committed it passes ("guard: every recording in web/data/runs/ still matches the graph and its index hash (passes with none)", tests/web/replay.test.mjs).


**Through Relate's MCP server (Claude Desktop or Claude Code).** Needs the `relate` CLI and the Python setup in [Rebuild and test](relate.md#rebuild-and-test), plus your own Claude client and network.

```sh
make agent
```

This copies the shipped store to `store/first-call.work.rl` (once) and prints a Claude Desktop config with this checkout's absolute paths. Paste it under `mcpServers` in `claude_desktop_config.json`, restart Claude Desktop, and paste `agent/prompt.md` into a Project's instructions. For Claude Code, run `claude --append-system-prompt-file agent/prompt.md` in the repo and approve the `.mcp.json` server. Claude Desktop serves the store `--read-only`, because it starts a second server for Cowork and Code sessions and a writer would lock the file. The agent only reads; the shipped store is never written (`test_mcp_tools_and_hero` checks its hash). A rebuild with `make store` leaves the work copy alone, so delete it after a rebuild and run `make agent` again.

