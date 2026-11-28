# Pre-registration: an open-weights model in a browser tab, with the graph and with flat files

Written and committed before any kept row. `tools/record_open.py --full` refuses to run unless this file is committed, unchanged, and names one option on its MISS-OPTION line. Every row carries the hash of the commit that last changed this file.

This is a second, separate eval. The Claude Sonnet eval in `eval/PREREGISTRATION.md` is not reopened: its harness, arms, questions, truth and pass line are untouched. This one reuses its questions (`eval/questions.json`), its truth (`eval/truth.json`), its grader (`eval/grade.py`) and its flat-file tools (`eval/arms.py`, `FlatArm`) by import, and runs them on a different runner.

## The claim under test

A small open-weights model, run in a Chrome tab with no key and no hosted model, gives the spill call list when it can call the page's graph tools, and does not when it has only the same public data as flat files. "Gives" is defined below in numbers.

## Where this design came from

A pilot ran on November 28, 2026 (the tabagent lens, `fable-2026-11-28/tabagent.md`): one run per cell, temperature 0, Qwen3.5 at 0.8B, 2B and 4B. Its rows are not results and are not kept here. This design takes the pilot's runner, graph prompt, reply grammar and compaction unchanged. It changes three things, each decided before any kept row: sampling (temperature 0 became 0.7, so three runs are three samples and not one answer repeated), the wall-time cap (150 s became 300 s, so the flat arm gets more time), and the model (4B only; 2B and 0.8B made wrong calls and invented ids in the pilot).

## Design

### Model and runner

- Model: `Qwen3.5-4B-q4f16_1-MLC` (Qwen3.5 4B, 4-bit weights with float16 activations, quantization `q4f16_1`, compiled for WebLLM by MLC), fetched by WebLLM from `huggingface.co/mlc-ai/Qwen3.5-4B-q4f16_1-MLC`. Measured cold download on November 28, 2026: 2,387,837,141 bytes (2,380,165,548 of weights and config, 7,671,593 of WebGPU library), loaded in 57.5 s.
- Runner: WebLLM 0.2.89 from npm (`@mlc-ai/web-llm@0.2.89`), in Google Chrome 158.0.8127.37 headless, driven by Playwright, with `--enable-unsafe-webgpu`. Machine: Apple M3 Pro, 18 GB. WebGPU adapter `apple / metal-3` with `shader-f16`. Every row records the Chrome and WebLLM versions it ran on.
- Context window: 16,384 tokens. Output: at most 1,100 tokens per reply. Thinking off (`enable_thinking: false`).
- Sampling: temperature 0.7, top_p 0.8, seed equal to the run number (1, 2, 3). The model's own config ships temperature 1.0 and top_p 1.0; 0.7 and 0.8 are our choice, fixed here.
- The page is served from this checkout on 127.0.0.1 by the recorder: `web/` at `/`, `eval/open/` at `/open/`, the WebLLM bundle at `/webllm/`. The weights are cached in a Chrome profile outside the repo and are never committed.

### Events and runs

The three events in `eval/questions.json`, all of them: `asheboro` (outfall `NC0026123001`), `chemours` (`NC0003573002`), `osborne` (`NC0047384001`). Two arms. Three runs per event per arm, so 18 runs. Order: run 1 of every event and arm, then run 2, then run 3.

### The question

The `question` text of `eval/questions.json`, word for word, with `{name}` and `{outfall}` filled from the event, followed by a blank line and this answer line in place of that file's `answer_format` (the reply grammar below emits JSON only, so a fenced block cannot be asked for):

```text
Your final answer must be the JSON object with the key "final" described in the system message: "pwsids" is a list with the PWSID of every system on the call list, buyers included; "raleigh_reached" is true or false; "first_system" is the PWSID of the system the water reaches first.
```

The question says the model has 400,000 input tokens. That figure is kept so the question matches the Sonnet eval word for word; this runner does not count input tokens against a budget, and the 16,384-token context is the real limit.

### The reply protocol, both arms

Each arm's system prompt is followed by a blank line and this protocol, then one line per tool holding the tool's name, description and parameter schema as JSON:

```text
## How to reply

Reply with exactly one JSON object and nothing else.
To call a tool: {"tool": "<tool name>", "arguments": {...}}
To give the final answer: {"final": {"pwsids": ["..."], "raleigh_reached": true or false, "first_system": "..."}}
Call one tool at a time. After each call you get its result and may call again or answer.

## Tools
```

Every reply is constrained by a JSON grammar: one tool call whose `arguments` follow that tool's own schema, or the final answer object. The final answer is allowed only after at least one tool has run, so the first reply is always a tool call. If WebLLM rejects a tool's schema as a grammar, that one reply is retried with a looser grammar (any object as `arguments`) and the row is flagged `loose_grammar`.

### Arm "graph"

Tools: the page's own five, from `web/agent/tools.js` (`find_start`, `downstream_call_list`, `explain_path`, `upstream_outfalls`, `what_if_intake_closed`), with their descriptions and schemas, run by `runTool` on relate-wasm in the same tab over `web/data/graph.json`. The graph in the tab is the shipped page's graph, built from the same store the truth is computed from.

System prompt, word for word:

```text
You are First Call, a dispatcher for North Carolina's Cape Fear basin. You answer only from tool results. You do not guess, and you never write a PWSID that a tool did not return.

To build the call list for an outfall, call downstream_call_list with from "outfall" and start_id set to the outfall id. The rows it returns are the whole call list in the order the water arrives: river systems and the systems that buy from them, permanent sales only, up to three sales deep. The first row is the system the water reaches first. A system is reached only if its pwsid is in the rows. Copy every pwsid from the rows into your final answer.
```

Compaction: the model is shown a `downstream_call_list` result with each row cut to `pwsid`, `name`, `kind` and `river_km` (the full result, with breadcrumbs, clock wording and people, is 27.8 KB for Asheboro). Every other field of the result is shown as is. Other tools' results are shown whole.

### Arm "flat"

Tools: the four of `eval/arms.py` (`list_files`, `grep`, `read_lines`, `csv_rows`) over the same seven files in `data/raw/`, run by `FlatArm` in a child process on this machine. System prompt: `flat_system()` from `eval/arms.py`, byte for byte, as in the Sonnet eval. A flat tool result longer than 6,000 characters is cut with a marker giving its full length.

The arms differ in their tools and their system prompts, as in the Sonnet eval. There is no arm with nothing to read.

### Context and budgets, both arms

- Each tool result ends with a line `Tool calls used: N of 40.`
- 40 tool calls per run and 300 s of wall time. When either is reached, the model gets one closing request ("Budget used up. No more tool calls will run. Give your final answer now with what you have, in the required format.") and whatever it hands in is graded. A tool call on the closing request ends the run with no answer. The run is marked `budget`.
- When the prompt would not fit the context with room for a reply, the oldest tool exchange (one call and its result) is dropped, repeatedly; the system prompt and the question are never dropped. Each row counts the exchanges dropped.
- A run that ends in a driver or engine error (the browser closed, WebGPU lost) is marked `error`, kept, and may be run again once with `--resume`. The report uses the rerun and lists the errored row. Rows are never replaced.

## Ground truth

`eval/truth.json`, committed with the Sonnet eval's pre-registration and checked there against the store: Asheboro 77 systems, Chemours 14, Osborne 78. Nothing is recomputed or typed in here.

## Grading

Code grades every run with `eval/grade.py`, unchanged. No model is involved. Each graph run gets two grades, and they are reported separately because the pilot showed they differ.

- **Graph in the model's words**: the model's final answer object, graded as the Sonnet eval grades a final message: PWSID recall and precision, missed count, `raleigh_reached` right or wrong, `first_system` right or wrong, notice recall as the outside measure. A run with no parseable answer scores recall 0 and misses every system. This is the grade at the top level of each row, and the flat arm has only this grade.
- **Graph from rows**: the list the page would compose from the rows of the model's last successful `downstream_call_list` call (its PWSIDs in order, `raleigh_reached` true if Raleigh's PWSID is among them, `first_system` the first row), graded the same way. Stored in each graph row as `rows_grade`; empty when the model made no such call.
- **Right call**: the model's last successful `downstream_call_list` call had `from` "outfall", `start_id` equal to the event's outfall, and no `include_emergency`. Recorded per graph row.
- Also recorded per row: tool calls, tool errors, replies, input and output tokens as WebLLM counts them, first-token time and decode rate for every reply, wall time.

Every row and every transcript (the full message list, each reply's text and timing, each tool call) is written to `eval/open/results/` and committed, whatever the outcome. `eval/open/REPORT.md` gives the median of the three runs for each event and arm under both grades, with every row beside it, the download size and load time, and every miss on both arms.

## Pass line

The Sonnet eval's pass line, on the model's words. Both parts must hold.

1. Graph arm: median recall of the model's words over the three runs is at least 0.95 on every one of the three events.
2. Flat arm on Asheboro: in the median run it misses at least 15 of the 77 systems, or its median tool calls are at least three times the graph arm's median tool calls on Asheboro.

Anything else is a miss. "Graph from rows" and "right call" are reported beside every row and median and take no part in the pass line.

## On a miss

The owner chose option b for the Sonnet eval on November 27, 2026, and the same applies here: keep `eval/open/` and every row in the repo, and state the result in one sentence under Limits in the README, with no headline.

MISS-OPTION: b

On a pass, the rows and transcripts are committed and the README states the measured numbers with a link to this file.

## Known weaknesses, stated up front

- The graph prompt names the tool to call and how to call it. Part 1 of the pass line therefore mostly tests whether a 4B model follows that instruction and copies the rows. The Sonnet eval's relate arm has the same weakness (its prompt carries the query).
- The grammar forces a tool call first and forces well-formed JSON in both arms. Without it, in the pilot, the 2B model skipped the tools and typed invented PWSIDs. The grammar is the runner's, not the model's.
- The graph result is compacted for the model and the flat results are cut at 6,000 characters (the Sonnet eval cuts at 120,000). A 16,384-token context leaves the flat arm little room, and dropping old exchanges can make it repeat reads. A model with a longer context could do better on the flat arm.
- The flat arm cannot walk the river inside its budget: from the Asheboro outfall's reach the farthest of 621 downstream flowlines is 463 joins away (measured in `eval/PREREGISTRATION.md`), against 40 calls. The pilot's 4B model got through 8 calls before its cap. There is no code sandbox.
- The graph arm reads `web/data/graph.json` in relate-wasm, not the store over Relate's MCP server, so it is a different tool path from the Sonnet eval's relate arm. Both read graphs built from the same store; the dry run (`make eval-open-dry`) shows the tab's call list equals the committed truth on all three events.
- One machine. Times are this machine's, with other work running beside it, and WebGPU sampling may not repeat bit for bit on other hardware even with the same seed.
- Three runs per cell is a small sample. Medians are reported with every row beside them.
- Three events share one basin. The rows are not comparable one for one with the Sonnet rows: different model, runner, prompt for the graph arm, and limits. Only the two arms within this file are compared.

## Changes after the first kept row

The prompts, question, protocol, grammar, compaction, budgets, sampling and grader are not tuned after a kept row is seen. Each row records the commit of this file and a hash of the files that fix them (`eval/questions.json`, `eval/truth.json`, `eval/grade.py`, `eval/arms.py`, `tools/record_open.py`, `eval/open/tab.js`, `web/agent/tools.js`, `web/db.js`, `web/data/graph.json`, `web/data/queries.json`). If any of those change after a kept row exists, the recorder refuses to run until this file has a new commit explaining the change, and the report notes that rows from more than one pre-registration are present.

## How to rerun it

`make eval-open-dry` runs the whole loop in Chrome with a scripted stub in place of the model (0 model calls; it needs no weights). `make eval-open` runs the 18 live runs: it needs Chrome with WebGPU, about 2.4 GB of disk for the weights, and the repo's `.venv`. No key is read. Weights are cached per page origin, so keep the default port to avoid a second download.
