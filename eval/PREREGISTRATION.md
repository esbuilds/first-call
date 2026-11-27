# Pre-registration: the same question with Relate and with flat files

Written and committed before any live run. The harness refuses a live run unless this file is committed, unchanged, and names one option in the "On a miss" section. Every result row carries the hash of the commit that last changed this file.

## The claim under test

A model asked for a spill call list does better when it reads the Relate graph over Relate's MCP server than when it reads the same public data as flat files. "Better" is defined below in numbers, before anything runs.

## Design

- Model: `claude-sonnet-5-5` in every arm. Effort `medium`. The `thinking` parameter is left out. 16,000 output tokens per request at most. Top-level prompt caching is on, and the request carries `fallbacks: "default"` with the `server-side-fallback-2026-07-01` beta, as the page does. A run in which a fallback model served any turn is kept and flagged in its row.
- Events: three outfalls in the Cape Fear basin.
  - `asheboro`: Asheboro WWTP, outfall `NC0026123001`
  - `chemours`: Chemours Company, Fayetteville Works, outfall `NC0003573002`
  - `osborne`: T.Z. Osborne WWTP, outfall `NC0047384001`
- Runs: three per event per arm. Two arms, so 18 runs. Order: run 1 of every event and arm, then run 2, then run 3.
- The loop and the tools run on our machine. The model sees tool definitions and tool results, nothing else.

### The question, identical in every arm

`{name}` and `{outfall}` are filled from the event.

```text
A spill is reported at {name}, NPDES outfall {outfall}, in North Carolina's Cape Fear basin.

Build the call list: every drinking-water system with a surface-water intake downstream of that outfall on the river network, plus every system that buys water from one of those, following permanent sales connections only, up to three sales deep. Do not follow emergency connections.

Then answer two things. Does the water reach the City of Raleigh's system (PWSID NC0392010)? Which system on the call list does the water reach first, by distance along the river?

You have at most 40 tool calls and 400,000 input tokens. Each tool result ends with a line saying how much is left. Answer before you run out.
```

### The answer format, identical in every arm

```text
End your answer with one fenced json block holding exactly these keys:
"pwsids": a list with the PWSID of every system on the call list, buyers included,
"raleigh_reached": true or false,
"first_system": the PWSID of the system the water reaches first.
Nothing may follow the block.
```

### Arm "flat"

Tools: `list_files`, `grep(file, pattern, max_lines)`, `read_lines(file, start, count)`, `csv_rows(file, column, equals, columns, limit)`.

The tools see seven files in `data/raw/` and nothing else. These are the North Carolina files the pipeline reads to build the graph:

- `NC_SDWA_PUB_WATER_SYSTEMS.csv`, `NC_SDWA_FACILITIES.csv`
- `NC_ICIS_PERMITS.csv`, `NC_ICIS_FACILITIES.csv`
- `nc_surface_intakes.geojson`
- `nhd_flowlines_-80.1_33.7_-77.4_36.4.geojson`
- `nldi_npdes_UT_8832748.geojson`

Every path is resolved and refused if it lands outside that list. The arm cannot see `.env`, the store, `web/data/` or `agent/`.

The three GeoJSON files are each a single line on disk, 38 MB in the case of the flowlines, so a line tool would return nothing useful. The tools present them one feature per line instead: the feature's properties, `lon` and `lat` for a point, and for a flowline `from_lon`, `from_lat`, `to_lon`, `to_lat` (its first and last vertex, rounded to six decimals the way the pipeline rounds them) plus the full vertex list in `coords`. `csv_rows` works on these files too, with the property names as columns. It compares values as trimmed text, or as numbers when both sides are numbers. Lines longer than 2,000 characters are cut in `grep` and `read_lines` with a marker; `csv_rows` returns whole values.

The system prompt documents every file's columns and the rules the pipeline applies to them: how an outfall id maps to a reach, how reaches join end to start, how an intake is tied to a reach, and what counts as a permanent sale. The arm is not left to guess the schema.

There is no arm with nothing to read. A model with no data failing proves nothing.

### Arm "relate"

Relate's own MCP server on a work copy of the committed store: `relate serve -d <copy>/first-call.work.rl --read-only --mcp stdio`. The harness makes the copy fresh from `store/first-call.rl` for each session, in a temp folder, so the arm reads the same bytes the ground truth is computed from and an older `store/first-call.work.rl` cannot leak in. The tools are the ones that server lists in read-only mode, `read_cypher` and `get_schema`, with the server's own descriptions and schemas. The system prompt is `agent/prompt.md`, byte for byte.

### Optional arm "relate-schema-only"

Behind the `--with-schema-only` flag. Same server and tools, with a short system prompt that holds no query templates, so the model has to read the schema and write its own Cypher. It answers the fair objection that the relate arm was handed the query. It is reported next to the other two and is not part of the pass line.

### Tool results, both arms

A tool result longer than 120,000 characters is cut with a marker. Each batch of tool results ends with a line stating the tool calls and input tokens used so far.

## Ground truth

Computed by `pipeline.queries.call_list` on the committed `store/first-call.rl`, permanent links only, and committed before any model runs: `python -m eval.truth` writes `eval/truth.json`, and that file is committed with this one. Nothing is typed in. Before a live run the harness computes the truth again from the store and refuses to run if it differs from the committed file, and `eval/truth.json` is one of the bound files whose change after a live row needs a new commit of this file. A test pins the counts for Asheboro (77), Chemours (14) and Osborne (78) so drift is loud.

- `pwsids`: every row's PWSID.
- `raleigh_reached`: whether `NC0392010` is among them.
- `first_system`: the PWSID of the first row.
- `notice`: the PWSIDs a state notice about the event's outfall names, read from the store's `Notice` `NAMED` rows. For Asheboro that is the ten systems the NC DEQ release of July 22, 2026 named. Chemours and Osborne have no notice in the store, so the list is empty.

## Grading

Code grades every run. No model is involved.

- The answer is the last JSON object holding a `pwsids` key in the model's final message. PWSIDs are trimmed, upper-cased and de-duplicated.
- The scores are PWSID recall and PWSID precision. Recall is the share of true PWSIDs present in the answer. Precision is the share of answered PWSIDs that are true. "Missed" is the count of true PWSIDs absent from the answer.
- Notice recall is a second, outside measure: the share of the notice's PWSIDs present in the answer (for Asheboro, how many of the state's ten). It is graded against the state's list rather than ours, is reported beside every row and median, and takes no part in the pass line. It is blank for an event with no notice.
- `raleigh_reached` and `first_system` are each right or wrong.
- A run with no parseable answer scores recall 0, misses every system, and has both facts wrong.
- Tool calls are the calls the harness executed. Input and output tokens come from the API's `usage`, with input counted as uncached plus cache writes plus cache reads.

Every transcript and every row is written to `eval/results/` and committed, whatever the outcome. The report gives the median of the three runs for each event and arm, with every row beside it.

## Budgets

- Per run: 40 tool calls, 400,000 cumulative input tokens, 10 minutes of wall time.
- When the tool-call cap or the token cap is reached, further tool calls are refused and the model gets one closing request to hand in what it has. The run is marked `budget` and whatever answer it gave is graded.
- When the wall-time cap is reached the run stops with no closing request and is marked `budget`.
- Session: no request is sent once computed spend reaches $24, a $1 reserve under the $25 hard cap. Spend is computed from `usage` with a fixed price table for Sonnet 5.5: $2 per million input tokens, $10 per million output tokens, $2.50 per million cache-write tokens, $0.10 per million cache-read tokens.
- A run that ends in an API or transport error is marked `error`, kept, and may be run again once with `--resume`. The report uses the rerun and lists the errored row.

## Pass line

Taken from K4 in `moonshots-night/RANKING-AND-BUILD-ORDER.md`. Both parts must hold.

1. Relate arm: median recall over the three runs is at least 0.95 on every one of the three events.
2. Flat arm on Asheboro: in the median run it misses at least 15 of the 77 systems, or its median tool calls are at least three times the relate arm's median tool calls on Asheboro.

Anything else is a miss.

## Pilot

`--pilot` is one Asheboro run per arm, saved under `eval/results/pilot/`. It decides whether the full run is worth its cost. It is not one of the 18 runs and takes no part in the pass line. The full run starts all 18 fresh.

## On a miss

OWNER DECIDES BEFORE THE LIVE RUN.

Two options are on the table. The owner picks one by editing the marker line below and committing this file. The harness will not run live until the line names `a` or `b`.

- Option a: publish nothing. `eval/results/` is not committed, the README says nothing about the comparison, and the eval is cut from the entry.
- Option b: keep `eval/` and every row in the repo, and state the result in one sentence under Limits in the README, with no headline.

MISS-OPTION: b

On a pass, under either option, the rows and transcripts are committed and the README states the measured numbers with a link to this file.

## Known weaknesses, stated up front

- The relate arm's prompt carries the query. The tool-call half of pass-line part 2 is therefore easy to meet, and the schema-only arm exists to show what happens without it.
- Truth comes from the same graph the relate arm reads, so the relate arm is graded against its own source. The flat arm is graded against a graph built from the files it reads, with build rules it is told about but may not reproduce exactly.
- Three runs per cell is a small sample. Medians are reported with every row beside them.
- The flat arm cannot walk the river step by step inside its budget, and we know it before the run. Measured from `data/raw` on November 27, 2026, by the join rules its prompt states (last vertex to first vertex, plus the nine gaps bridged within 5 metres): from the Asheboro outfall's reach, 621 flowlines lie downstream and the farthest is 463 joins away, through 44 branch points; 242 of the 621 have no stream name. Chemours: 252 flowlines, 193 joins deep. Osborne: 625 flowlines, 448 joins deep. With exact joins only, Asheboro is 582 flowlines and 435 joins. The budget is 40 tool calls. To finish, the flat arm has to take shortcuts, such as following stream names, and a shortcut can miss systems. The store did this walk once at build time and merged the reaches into segments, which is the graph's advantage under test here.
- The flat arm has no code sandbox. A model that could run code over the files could build the graph itself, and that arm would likely do better. It was left out on purpose: it needs sandboxing work and would mostly measure the model's coding. A reader who calls the flat arm "capped and given no code" is right about the setup.
- Three events share one basin.

## Amendments before the first live run

- November 27, 2026, before any live row: truth is now written to `eval/truth.json` and committed, and checked against the store before a live run; notice recall is added as an outside measure; the flat arm's join depth, its 40-call budget and the missing code sandbox are stated under "Known weaknesses". The question, the answer format, the arms, the tools, the budgets and the pass line are unchanged.

## Changes after the first live run

Prompts, questions, tools and the grader are not tuned after a live result is seen. Each row records the commit of this file and a hash of the files that fix the prompts, questions, tools, loop and grader (`eval/questions.json`, `eval/arms.py`, `eval/grade.py`, `eval/harness.py`, `eval/truth.py`, `agent/prompt.md`). If any of those change after a live row exists, the harness refuses to run until this file has a new commit explaining the change, and the report notes that rows from more than one pre-registration are present.
