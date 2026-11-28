# Report: Qwen3.5-4B in a browser tab, with the graph and with flat files

Pre-registration: `eval/open/PREREGISTRATION.md`, committed as 1ebf3a3 on `wave5/open` before any kept row, and pushed to GitHub before any row as 8d40893 (same tree). Every row here carries prereg commit 1ebf3a3 and one fingerprint of the pinned files. Recorded November 28, 2026, 15:44 to 17:42 UTC.

## Result

The pass line holds. With the page's graph tools, a 4B open-weights model running in a Chrome tab gave the full call list in its own words in the median run on all three events (median recall 1.00 on Asheboro, Chemours and Osborne), and made the right call in 9 of 9 runs. With the same public data as flat files, it gave 0 systems in all 9 runs: 0 of 77, 0 of 14, 0 of 78, three times each.

The model's words and the graph's rows agreed in 8 of 9 graph runs. In the ninth (Chemours run 3) the words named 13 of the 14 systems the rows held. The one not in the answer was NC7065007. The list composed from the rows was 14 of 14 in all three Chemours runs.

No key was read and no hosted model was called. The model ran on this machine's GPU through WebGPU.

## Medians and every row

Tables from `python3 eval/open/report.py`. "Words" grades the model's final answer. "Rows" grades the list the page composes from the rows of the model's own last `downstream_call_list` call. Both use `eval/grade.py` against `eval/truth.json`.

Pass line: PASS (part 1 holds, part 2 holds). 18 kept rows, 1 errored and rerun.

| Event | Arm | Median recall, words | Median missed, words | Median recall, rows | Right calls | Median tool calls | Median wall |
|---|---|---|---|---|---|---|---|
| asheboro | flat | 0.00 | 77 of 77 | - | - | 14 | 362.7 s |
| asheboro | graph | 1.00 | 0 of 77 | 1.00 | 3 of 3 | 2 | 98.9 s |
| chemours | flat | 0.00 | 14 of 14 | - | - | 16 | 338.7 s |
| chemours | graph | 1.00 | 0 of 14 | 1.00 | 3 of 3 | 1 | 26.9 s |
| osborne | flat | 0.00 | 78 of 78 | - | - | 16 | 334.1 s |
| osborne | graph | 1.00 | 0 of 78 | 1.00 | 3 of 3 | 2 | 99.8 s |

| Event | Arm | Run | Status | Words: hit / truth, extra | Raleigh, first (words) | Rows: hit / truth | Raleigh, first (rows) | Right call | Tool calls (errors) | Replies | Dropped | First token, first reply | Wall |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| asheboro | flat | 1 | budget (wall_time) | 0 / 77, 0 | yes, no | - | - | - | 10 (1) | 11 | 7 | 12.3 s | 372.5 s |
| asheboro | graph | 1 | error (Failed to initialize the grammar matcher for response format `json_object`: Aborted(). Build with -sASSERTIONS for more info.) | 0 / 77, 0 | no, no | - | - | no | 1 (0) | 2 | 0 | 5.7 s | 18.8 s |
| asheboro | graph | 1 | ok | 77 / 77, 0 | yes, yes | 77 / 77 | yes, yes | yes | 2 (0) | 3 | 0 | 5.7 s | 99 s |
| chemours | flat | 1 | budget (wall_time) | 0 / 14, 0 | yes, no | - | - | - | 16 (0) | 17 | 0 | 10.8 s | 359.7 s |
| chemours | graph | 1 | ok | 14 / 14, 0 | yes, yes | 14 / 14 | yes, yes | yes | 1 (0) | 2 | 0 | 5.7 s | 27 s |
| osborne | flat | 1 | budget (wall_time) | 0 / 78, 0 | yes, no | - | - | - | 16 (0) | 17 | 0 | 11.4 s | 344.4 s |
| osborne | graph | 1 | ok | 78 / 78, 0 | yes, yes | 78 / 78 | yes, yes | yes | 2 (0) | 3 | 0 | 5.6 s | 100.9 s |
| asheboro | flat | 2 | budget (wall_time) | 0 / 77, 0 | yes, no | - | - | - | 14 (1) | 15 | 0 | 11.3 s | 362.7 s |
| asheboro | graph | 2 | ok | 77 / 77, 0 | yes, yes | 77 / 77 | yes, yes | yes | 2 (0) | 3 | 0 | 5.6 s | 98.5 s |
| chemours | flat | 2 | budget (wall_time) | 0 / 14, 0 | yes, no | - | - | - | 15 (0) | 16 | 0 | 11.2 s | 329.6 s |
| chemours | graph | 2 | ok | 14 / 14, 0 | yes, yes | 14 / 14 | yes, yes | yes | 1 (0) | 2 | 0 | 5.6 s | 26.9 s |
| osborne | flat | 2 | budget (wall_time) | 0 / 78, 0 | yes, no | - | - | - | 16 (0) | 17 | 0 | 11.1 s | 326.2 s |
| osborne | graph | 2 | ok | 78 / 78, 0 | yes, yes | 78 / 78 | yes, yes | yes | 2 (0) | 3 | 0 | 5.5 s | 99.8 s |
| asheboro | flat | 3 | budget (wall_time) | 0 / 77, 0 | yes, no | - | - | - | 15 (0) | 16 | 0 | 11.1 s | 349.7 s |
| asheboro | graph | 3 | ok | 77 / 77, 0 | yes, yes | 77 / 77 | yes, yes | yes | 2 (0) | 3 | 0 | 5.6 s | 98.9 s |
| chemours | flat | 3 | budget (wall_time) | 0 / 14, 0 | yes, no | - | - | - | 17 (0) | 18 | 0 | 11.0 s | 338.7 s |
| chemours | graph | 3 | ok | 13 / 14, 0 | yes, yes | 14 / 14 | yes, yes | yes | 1 (0) | 2 | 0 | 5.5 s | 25.8 s |
| osborne | flat | 3 | budget (wall_time) | 0 / 78, 0 | yes, no | - | - | - | 15 (0) | 16 | 0 | 11.0 s | 334.1 s |
| osborne | graph | 3 | ok | 78 / 78, 0 | yes, yes | 78 / 78 | yes, yes | yes | 2 (0) | 3 | 0 | 5.5 s | 98.5 s |

Every miss, in the model's words:

- asheboro flat run 1: 77 of 77 not in the answer
- asheboro flat run 2: 77 of 77 not in the answer
- asheboro flat run 3: 77 of 77 not in the answer
- chemours flat run 1: 14 of 14 not in the answer
- chemours flat run 2: 14 of 14 not in the answer
- chemours flat run 3: 14 of 14 not in the answer
- chemours graph run 3: not in the answer: NC7065007
- osborne flat run 1: 78 of 78 not in the answer
- osborne flat run 2: 78 of 78 not in the answer
- osborne flat run 3: 78 of 78 not in the answer

Two facts on the flat arm look better than they are. `raleigh_reached` is false in the truth for all three events, so an empty answer that says false scores right: that fact doesn't separate the arms here. `first_system` was wrong in all 9 flat runs and right in all 9 graph runs (and in the rows of all 9).

## What the model did

- Graph, Asheboro and Osborne: `find_start` on the outfall id, then `downstream_call_list` from the outfall, then the answer. Three replies, 98.5 to 100.9 s.
- Graph, Chemours: `downstream_call_list` straight away (with `include_emergency: false`), then the answer. Two replies, 25.8 to 27.0 s.
- Flat, all 9: it looked up the outfall in the NLDI file every time, and made 10 to 17 calls in all, reading flowlines and intakes. Every flat run hit the 300 s cap and handed in an empty list on the closing request. One run (Chemours 3) made only 8 distinct calls of 17: it repeated reads. The prereg already says the flat arm can't walk 463 joins on 40 calls; on this runner it didn't get past 17.

## Times and sizes

The machine was shared: other builders ran headless Chrome at the same time. Read every time here as this machine on a busy afternoon.

- Download, once: 2,387,837,141 bytes (2,380,165,548 of weights and config, 7,671,593 of WebGPU library). The cold load took 57.5 s on November 28, measured before the runs on the origin the runs used, so every run loaded from cache: 1.7 to 3.0 s per start across 17 starts, 0 bytes downloaded.
- First token: graph arm 5.5 to 5.7 s on the first reply, 6.0 to 8.6 s on the second, 18.6 to 18.9 s on the reply that reads a 77 or 78 row list. Flat arm 10.8 to 12.3 s on the first reply (its system prompt is longer), up to 70.2 s later in a run as results pile up.
- Decode: 12.2 to 18.4 tokens a second on the graph arm, 6.6 to 15.6 on the flat arm.
- Prompt tokens per run (summed over replies, as WebLLM counts them): median 7,179 graph, 66,425 flat. Output: median 865 graph, 824 flat.
- Rows and 19 transcripts: 544 KB on disk.

## Every attempt

Twenty attempts were made for the eighteen runs: eighteen kept rows, one errored row and one killed attempt with no row. `eval/open/results/setup.json` maps every line of `rows.jsonl` to the setup it ran under and lists the killed attempt; `killed.jsonl` is the same kill as the runner logged it.

| # | Run | Setup | Started (UTC) | Time | Outcome |
|---|---|---|---|---|---|
| 1 | asheboro flat 1 | single session | 15:44:00 | 372.5 s | kept (budget) |
| 2 | asheboro graph 1 | single session | 15:50:12 | 18.8 s | error row: "Failed to initialize the grammar matcher for response format `json_object`: Aborted()" on the second reply; the looser grammar failed the same way |
| 3 | chemours flat 1 | single session | 15:50:31 | 359.7 s | kept (budget) |
| 4 | chemours graph 1 | single session | 15:56:30 | about 51 min | killed by hand before 16:47:33, no row: no reply for over 30 minutes, one Chrome renderer at 100% CPU |
| 5 | asheboro graph 1, rerun | each.py | 16:48:05 | 99.0 s | kept (ok) |
| 6 | chemours graph 1, rerun | each.py | 16:49:58 | 27.0 s | kept (ok) |
| 7 to 20 | the other 14 runs, in plan order | each.py | 16:50:38 to 17:40:25 | 25.8 to 362.7 s | kept, each on its first attempt |

The 300 s cap is checked only between replies. A generation that gets stuck never reaches the check, so attempt 4 ran far past the cap until it was killed. After that, `eval/open/each.py` ran the rest: it starts the unchanged recorder with `--resume`, stops it as soon as one new row is written, and starts it again, so every run got its own Chrome and WebLLM engine, with a 15-minute kill for a run that writes no row. No run was killed under it, and no run needed a third attempt. The pilot launched a fresh browser for every cell, which is why none of its rows shows the abort or the hang. Both setups ran the same recorder, prompts, tools, grammar and grader; the fingerprint is the same on every row.

## Sampling

Temperature 0.7 and top_p 0.8, seed equal to the run number, as pre-registered. These are the values Qwen's model card recommends for "Instruct (or non-thinking) mode for general tasks" (huggingface.co/Qwen/Qwen3.5-4B, Best Practices; the model is Apache-2.0). The same line of the card also gives top_k 20, min_p 0 and presence_penalty 1.5. We didn't set top_k or presence_penalty (presence_penalty stayed at 0), so this is the card's temperature and top_p only.

## What this does and doesn't show

It shows that a model small enough to run in a browser tab gets the call list when the walk is in the graph and one call returns it, and gets none of it from the files the graph was built from, within the same limits. The prompt names the tool to call, the grammar forces a tool call first, and the flat arm has a 16,384-token context with results cut at 6,000 characters: the prereg's Known weaknesses section states each of these up front. These rows don't compare one for one with the Sonnet eval's: different model, runner, graph tools and limits.

## Rerun it

`make eval-open-dry` runs all 18 in Chrome with a scripted stub in place of the model (0 model calls, no weights). `make eval-open` runs the live recorder; `python3 eval/open/each.py --port 8927` runs it one browser per run, as these rows were. Either needs Chrome with WebGPU, about 2.4 GB of disk for the weights and the repo's `.venv`. No key.
