# Relate in First Call

## How Relate is used

![First Call's graph model: 9 labels and 11 relationship types, each with its count in the store](img/schema.svg)

*In navy, the walk every call list takes: outfall to river (`DISCHARGES_TO`, `FLOWS_TO`) to intake (`DRAWS_FROM`) to utility (`OPERATES`) to buyers (`BUYS_FROM`). Drawn from the store by `tools/schema_figure.py`.*

- **The committed store.** `store/first-call.rl` (0.98 MB) is the whole graph: 12,874 nodes and 19,046 relationships, under 9 labels and 11 relationship types. Open it with the `relate` CLI or the Python package to inspect it.
- **Which engine mode each page runs in.** Only the `relate` CLI, the MCP server and Bolt (`relate serve`) open `store/first-call.rl`; relate-wasm 1.6.0 can't open `.rl` bytes. The main page builds an in-memory Relate store from `web/data/graph.json` on every load (about 1.2 s), and Supporting records and time travel each build their own in-memory copy in a worker from the same parsed file. The Edit tab is the one place the tab uses a persisted store: it opens a Relate store saved in this browser (OPFS) read-only, built on the first visit and reopened in about 0.2 s after that, and falls back to an in-memory copy when another tab holds it or after a Stop. watch.html and eval.html build in memory from the same `web/data/graph.json`, nc.html from the statewide `web/data/nc/graph.json`, and the any-graph page from the chosen graph's own file, its tools in a worker; upstream.html runs relate-wasm 1.5.0 and 1.6.0 in memory on small test graphs.

  ```
  (:Facility {uin, name})-[:HOLDS]->(:Permit {npdes_id, name, type, major, stormwater})
  (:Permit)-[:HAS_OUTFALL]->(:Outfall {id, name})-[:DISCHARGES_TO {km, hours, tidal, velocity_missing, missing_km}]->(:Seg)
  (:Seg {id, name, river_km_to_mouth, tidal})-[:FLOWS_TO {km, hours, tidal, pool, velocity_missing, missing_km, entry}]->(:Seg)
  (:Intake {id, name, lat, lon})-[:DRAWS_FROM]->(:Seg)
  (:Utility {pwsid, name, population, active, cws, phone, phone_ext, own_source, primary_source})-[:OPERATES]->(:Intake)
  (:Utility)-[:BUYS_FROM {availability}]->(:Utility)      // availability P, E or S
  (:Notice {id, date, title, url})-[:NAMED]->(:Utility)   // the July 22, 2026 DEQ release
  (:Notice)-[:ABOUT]->(:Outfall)
  (:Seg)-[:GAUGED_BY]->(:Gauge {site, name, qa_cfs, da_sqmi})   // the first USGS gauge downstream, for the flow clock
  (:Gauge)-[:READ]->(:Reading {id, date, cfs, ratio, factor, filled})   // one per gauge per stored day
  ```

  Counts in the store (`tools/schema_figure.py --counts`): Facility 1,365, Permit 1,522, Outfall 1,557, Seg 6,521, Intake 185, Utility 700, Notice 1, Gauge 11, Reading 1,012; HOLDS 1,510, HAS_OUTFALL 1,557, DISCHARGES_TO 1,557, FLOWS_TO 7,272, DRAWS_FROM 31, OPERATES 185, BUYS_FROM 879, NAMED 10, ABOUT 1, GAUGED_BY 5,032, READ 1,012.

  `Seg` is a chain of NHDPlus reaches merged so paths stay short (docs/decisions/segments.md); the edge properties carry the reasons a clock is refused or flagged, so those answers come from data.
- **Quantified path patterns with `ALL SHORTEST`.** The river walk is one anchored pattern, `MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)`, with km, hours, tidal and pool folded over the path's relationships in Cypher. The sales chain is `(u)<-[:BUYS_FROM]-{0,3}(b:Utility)` from each river utility. `call_list_one` puts both in one statement: the whole call list, river and sales, in arrival order, and that is what the page runs. `reach_check_row` (a row's path, and the "will it reach Raleigh?" answer) does the same for one utility. Every template is in `pipeline/queries.py` and is written verbatim to `agent/queries.json` and `web/data/queries.json`, so the page, the agent and the tests run the same Cypher.
- **Full-text indexes.** `outfall_name_ft`, `facility_name_ft` and `utility_name_ft` back the search box and the agent's `find_start` tool.
- **A uniqueness constraint on every node key.** The load's first statements are `CREATE CONSTRAINT ... REQUIRE ... IS UNIQUE` on the nine keys (Facility.uin, Permit.npdes_id, Outfall.id, Seg.id, Intake.id, Utility.pwsid, Notice.id, Gauge.site, Reading.id), so a duplicated key fails the build with Relate's `ConstraintValidationFailed` instead of doubling a system's rows. The engine backs each with a range index of the same name, which the key lookups and the plans use. `SHOW CONSTRAINTS` returns the nine in the CLI, over MCP and in the tab (tests/pipeline/test_build_store.py, tests/web/wasm_smoke.test.mjs). Added 2026-12-08 with no data change (eval/web/RECHECK-2026-12-01.md, record 4). The checks cost the tab about 0.12 s of build time.
- **relate-wasm in the tab.** The page runs `@relate/relate-wasm` 1.6.0 (vendored in `web/vendor/relate-wasm/`). relate-wasm has no way to open `.rl` bytes (tried in docs/decisions/wasm.md; the 1.6.0 API still opens only in memory or OPFS), so the page rebuilds the same graph in memory from `web/data/graph.json`, which `make store` writes from the same build as the `.rl` file. The Edit tab also builds it once into a Relate store saved in the browser (OPFS) and has Relate open it read-only, so a write comes back as Relate's own refusal ("On a store saved in this browser", below). In headless Chromium on 2026-12-08 (relate-wasm 1.6.0, median of 12 loads on a laptop) the build from graph.json took 1.24 s, and the page was ready 1.35 s after its script started. The pipeline and its tests run `relate-db` 1.6.0 (pinned in requirements.txt since 2026-12-08; it was 1.1.0, and 1.6.0 reads the stores 1.1.0 wrote). Which versions read which store: see "Store versions" under Rebuild and test.
- **The engine's own plan, in the tab.** The Cypher drawer's "Plan" button reruns the shown statement as `PROFILE` in relate-wasm and draws the operator tree it returns (`relate.plan/v1`), with each operator's rows, db hits and ms, names unchanged. For `call_list_one` from Asheboro that is 17 operators, from `ProduceResults` down to a `NodeIndexSeek` on `Outfall(id)` (16 for `call_list_one_before`, the statement as it shipped until 2026-12-08; the v8.5 video and the 1.6.0 gallery's Plan image show that one). On 1.6.0, as on 1.5.0, that seek is fused with its first expand, so two lines in the tree, the fused seek's steps, have no counts and read "counted in the operator above". It runs only on that click, and never for `set_intake_closed`, because `PROFILE` executes the statement and that one writes (test "PROFILE call_list_one for Asheboro...", tests/web/wasm_smoke.test.mjs). Each operator that walked also gets a grey line with the engine's own `PROFILE` fields, in its own words: the traversal rung that served it (`kernel.rung`), why the frontier rung declined it (`frontier_decline`), the chosen start (`start`: the pattern element it began at, the direction and the reason, in the order the CLI prints them), and the planner's estimate beside the actual rows. The header adds the engine's parse, plan and execute split. On `call_list_one` the river expand reads "Kernel: shortest-route · Frontier declined: full-enumeration", the intake match reads "Start: #0, forward, index-0 · Estimated 185 rows (measured), got 31 · Node reads 185", the sales walk reads "Kernel: walker", and the fused seek reads "Kernel: chain, 1 hop". A "What they mean" line quotes Relate's CLI spec for each word (docs/api/cli/spec.md, PROFILE, at tag v1.6.0, the version in the tab), says that an operator's own `strategy:` is the planner's choice while Kernel is the rung that ran it, and a field the engine leaves out prints nothing (web/plan-fields.js; tests/web/plan_fields.test.mjs checks each printed word against `PROFILE`'s output).
- **Statements shaped by the engine's plan.** Reading `PROFILE` showed that binding the path (`p = ALL SHORTEST`) costs far more than the walk itself. Run in a headless Chrome tab on relate-wasm 1.5.0 on 2026-12-07, from Oak Island: `upstream_of` (path bound, every row kept) spends about 1.0 s in the river expand on 6,140 rows; `upstream_count` (no path, `WITH DISTINCT`) spends about 19 ms on 609. Both give 609 outfalls. Both ran on the `walker` rung; PROFILE's `frontier_decline` names the first frontier gate each failed, `full-enumeration` and `path-consumer`. So where no path is shown, the statement binds none: `upstream_count` gives the upstream headline in about 25 ms against about 1.1 s for `upstream_of`, and `sweep_all` runs the basin sweep as one statement in about 0.6 s, where 759 separate `call_list_one` runs took about 23 s. Both are tested equal to the statements they stand in for.
- **Your own Cypher, read-only, in the tab.** The Cypher drawer's Edit tab opens the shown statement and its params in editable fields; Run executes the edit against the in-tab graph and Plan profiles it. Edits never write: each is checked with `EXPLAIN` first and refused if its plan holds a write operator (Create, Merge, SetProperty, Delete, LoadCSV and the rest), and refused again if CREATE, SET, DELETE or a similar word appears outside a string literal, because `EXPLAIN` showed only the wrapper for writes inside `CALL {...}` on 1.1.0 and still does for `FOREACH` on 1.5.0 (tests/web/cypher_edit.test.mjs). A `CALL` runs only when the engine's own `SHOW PROCEDURES` lists that procedure with mode READ (`db.labels()`, `db.relationshipTypes()`, the full-text index); any other is refused by name, because 1.6.0 plans its compatibility write procedures such as `apoc.create.addLabels` as a bare `CallSubquery`. A `SHOW` statement (`SHOW INDEXES`, `SHOW CONSTRAINTS`) plans as `Catalog`, as `CREATE CONSTRAINT` does, so it passes only when the statement starts with `SHOW` and the keyword check found no CREATE or DROP. A query typed in the Edit tab runs in a Web Worker with its own copy of the graph, so after 5 s, on Stop, or if the engine traps, the page ends that worker and says what happened, and the map, Rerun and the call list keep answering.
- **On a store saved in this browser, opened read-only by the engine.** The Edit tab's worker first tries a Relate store saved in the browser (OPFS, `opfs://first-call-<key>`, the key a hash of graph.json), opened with `RelateDb.open(uri, true)`. On the first visit it builds that store from the graph the page already parsed, frees the writable engine and reopens it read-only in the same worker (about 1.6 s); a reload or a browser restart reopens it in about 0.2 s with no rebuild. On that store the engine is the guard: `CALL db.labels()`, `CALL db.relationshipTypes()`, `SHOW INDEXES`, the full-text index and a read-only `CALL {}` run; and CREATE, MERGE, SET, DETACH DELETE, FOREACH, a CREATE inside `CALL {}`, CREATE INDEX and `apoc.create.addLabels` each come back as Relate's own refusal, `WriteOnReadOnlyAccessDatabase: No write operations are allowed on this database`, with node and relationship counts unchanged. A line above the editor says which engine answers. The store's lock is exclusive, so a second tab, a private window or a browser without OPFS uses the in-memory copy and the checks above, as before. A worker ended mid-query (Stop, the 5 s limit or a trap) holds the lock for about 2 s (1.9 to 2.0 s over three runs of tools/check_opfs.py, 2026-12-08), so the next run waits for it and reopens the saved store, answering about 2.3 s after the Stop; the status line gives the wait. If the lock is still held after 6 s, that run uses the in-memory copy. The page's main graph never moves to OPFS. Checked in Chromium (tools/check_opfs.py, 2026-12-07 and 2026-12-08); WebKit headless refused OPFS and fell back, and Firefox was not tested.
- **Buyers that buy all their water.** Each `Utility` carries `own_source` from SDWIS (pipeline/sdwa.py, `source_tags`): true when the system has a source of its own that is active and permanent, a facility row with `IS_SOURCE_IND` Y, `FACILITY_ACTIVITY_CODE` A, `AVAILABILITY_CODE` P and type WL (well), IN (intake) or SP (spring); a CC row is a purchase and doesn't count. It also carries `primary_source`, SDWIS's `PRIMARY_SOURCE_CODE` (SW, GW, GU, or SWP, GWP, GUP when purchased). `call_list_one` returns `own_source` as its last column, and `call_list_sources` counts the list's buyers by it: of Asheboro's 67 buyers, 61 buy all their water and 6 also have their own source (tests/web/remedy.test.mjs). Two of the six, Johnston Co-West and Smithfield, take their primary source from the Neuse (SW); the other four list a purchased primary source and also run permanent wells, so `primary_source` alone would call them buyers of all their water. The list keeps all 67: a system with its own source still gets the call, because water it buys can still reach its customers.
- **The plan's own remedy, applied.** Until 2026-12-08 `call_list_one` (kept as `call_list_one_before`) made the engine flag one Estimation miss on the intake match: the planner estimates 700 rows (the Utility count, provenance `measured`) and the operator keeps 31. On relate-wasm 1.5.0 PROFILE gave its start as `cheapest`, element 2, the `Seg` end, reading 6,552 nodes; on 1.6.0 the cheapest start is element 1, the `Intake`, with 370 reads. The notification's remedy text, the same for every Estimation miss, offers two fixes, "add the selective predicate at the scan, or reorder the join". `call_list_one` now takes the reorder (the intake match starts from `Intake`; the choice of this join is ours, and `call_list_many` and `sweep_all` already used it) and moves the sale filter into the pattern as an inline relationship predicate, `(u)<-[l:BUYS_FROM WHERE l.availability = 'P' OR $include_emergency]-{0,3}(b:Utility)`, so the walk checks it as it goes instead of filtering the chains it found (the shape #1253 asked for, fixed in relate-wasm 1.6.0). `call_list_one_seg`, the pin form, has the same two changes. On 1.6.0 from Asheboro: 1,360 db hits before and 601 after, the sales walk 578 against 158, 16 operators against 17, no warning, and the same 77 rows, row for row. Checked row for row against the before in relate-wasm 1.6.0 on 2026-12-08, in a one-off run: every outfall in the graph under six settings of emergency sales and depth and 656 segment starts including the Lillington, Greensboro and Coats pins (13,278 comparisons), and every outfall and 731 segment starts on the statewide graph (15,318); none differed. tests/web/remedy.test.mjs keeps the README's starts and pins at every depth. The Edit tab's "The plan's own remedy" button profiles the before and `call_list_one` side by side in the tab's worker, so the page still shows Relate flagging its own Estimation miss and the change that closes it (web/remedy.js).
- **Check every number.** "Check every number" (the last link in "Relate ran this") reruns ten headline numbers from the README and [the numbers](numbers.md) in the tab against values `tools/claims.py` read from the store at build time, each line saying what it ran, "matches" or "differs", and its ms; the last is a plain JavaScript walk of `graph.json`, with no Relate, that agrees with `sweep_all` on all 759 swept outfalls. It takes about a second and works offline.
- **Each sale record, taken away in turn.** "Take each sale record away in turn" reruns `call_list_cut` in the tab once for every sale record on the list; 63 of them change the list, and each count matches `rests_on`, a separate statement. A runaway query in the Edit tab stops at 5 s with a hint (`ALL SHORTEST`), and four examples run in one click.
- **Trace it back from a tap.** Under "What's upstream of this tap?", "Narrow it down" lets the graph choose where to look: `trace_next` keeps the permitted outfalls still consistent with the river samples so far and names the reach whose next sample would split them most evenly. From Oak Island's 609, the answers DEQ's July 2026 notice implies end on 2 permitted outfalls on one reach in 9 samples. A permit is not a finding.
- **Overflow reports upstream of a system.** [The watch page](https://esbuilds.github.io/first-call/watch.html?watch=NC0353010) lists DEQ's public overflow reports upstream of one system's sources with one statement, `watch_starts` ([watch.md](watch.md)).
- **The MCP server.** `relate serve --read-only --mcp stdio` gives a Claude client `read_cypher` and `get_schema` on the store; without `--read-only`, on a work copy, it adds `write_cypher`. The one-line setup and a real call are in [Ask it from Claude](#ask-it-from-claude-over-mcp).

The earlier two-query walk (river rows, then buyers, joined in code) stays in `pipeline/queries.py` and `web/calllist.js` as the tested reference: the tests check that `call_list_one` returns the same rows, row for row, in Python and in relate-wasm, for outfalls, pins and tidal starts (test "parity with Python call_list...").


### What holds up the list

"What holds up this list" runs rollback deletion, the method Witness uses, in relate-wasm on its own copy of the store in a Web Worker (`web/holds.js`, `web/holds-worker.js`, loaded on the press). It takes each `FLOWS_TO`, `DRAWS_FROM` and `BUYS_FROM` away in `graph.json` order and reruns the page's own statement (`call_list_one`, `call_list_one_seg` or `call_list_many`). Each take that gets a rerun runs inside a relate-wasm transaction: `begin()`, the delete, the rerun. While the river systems and the systems sales reach stay the same, the transaction is committed and the relationship stays out; when they change, it is rolled back and the relationship is still there. `rollback()` runs in a `finally`, so a failed statement leaves the store as it was. Transactions were released in relate-wasm 1.6.0 after report #1246 (fixed by #1251); before that the page deleted each relationship and recreated it with the store's own load statement. A relationship no row's path uses is taken away without a rerun, because every row keeps its path and taking a relationship away never adds a system. That keeps Asheboro to 153 list runs over 8,182 candidates.

- **Asheboro.** 143 of the store's 19,046 relationships are enough to give the same 77 systems: 66 river links, 10 intakes and 67 sale records. With only those 143 left, taking any one away changes the list, 143 of 143. From the whole store, 106 of the 143 change it on their own; the other 37 have a second route.
- **One minimal set, not the only one.** Taken away in reverse order, the store gives 142. The page says which order it used.
- **Not counted.** The outfall's own reach (`DISCHARGES_TO`) and which system runs each intake (`OPERATES`) come with the rows.
- **Why delete in a transaction, not a parameter.** On relate-wasm 1.5.0 a `WHERE` after `ALL SHORTEST` filters the paths after they are picked, so a cut on one side of a braid finds no route round it; the filters that check during the search run past 20 s once a target can't be reached. The slow in-search filter was reported as #1253 and fixed in #1270, released in relate-wasm 1.6.0 ([below](#reported-upstream)); a `WHERE` after a selector filtering afterwards is the language's rule, on 1.5.0 as on 1.6.0.
- **Checked.** `node --test tests/web/holds.test.mjs` checks Asheboro against a plain walk of `graph.json` (`HOLDS_SAMPLE=1` adds 20 more outfalls, about two minutes). `/usr/bin/python3 tools/check_holds.py` checks every number on screen against a Node run, for Asheboro, the Coats pin and the tour's storm box.

### Why call_list_one is written this way

`call_list_one` runs the river walk as `MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)` and the sales chain as `(u)<-[:BUYS_FROM]-{0,3}(b:Utility)`, with the availability test inside the pattern. Relate's PROFILE marks two of its expands "Frontier declined: full-enumeration". The river expand is the `ALL SHORTEST` with its path bound (`p =`), and the sales expand is the chain whose rows the statement collects per utility. The frontier rung is the engine's fast path for a variable-length pattern; that gate says the clause needs every path enumerated, not only whether one exists, so the expand runs on the walker instead. The bounds `{0,200}` and `{0,3}` are the caps the lists were sealed with, and the path binding is what adds up kilometres and hours along each river. We did not time unbounded forms, so this page does not claim they are slower. The note reports which engine path served these clauses.

We tried three rewrites in relate-wasm 1.6.0 on 2026-12-09, from Asheboro (NC0026123001), with the same 77 rows row for row, and none was faster or cleaner in PROFILE:

| Statement | Median time | Operators | Db hits | Declines |
|---|---:|---:|---:|---|
| Today (`call_list_one`) | 26 ms (11 runs) | 17 | 601 | both expands |
| Availability test moved to a WHERE on the chain's relationships | 43 ms (3 runs) | 17 | 1,021 | both expands |
| Walk from the outfall's reach first, `ALL SHORTEST` only for reached intake and segment pairs | not finished: one run passed 3 minutes and was stopped | | | |
| Sales chain as `ALL SHORTEST` from each root to the utility set | 23 to 28 ms (11 runs) | 17 | 443 | both expands |

The third was the one that anchors the walk first, and it did not return in three minutes. The last one cut db hits by about a quarter and had the same speed; its rows matched on Asheboro and Outfall 002 only, and it still declines both expands, so it was not taken. Those numbers come from one machine and one engine version; a later relate-wasm may move them.

### Reported upstream

Where Relate got in the way, the repro went to [relatedb/relate](https://github.com/relatedb/relate): 4 issues filed Dec 1 to Dec 3; three of them led to fixes, merged Dec 3 and Dec 4. Status checked on 2026-12-05.

| Issue | What it reports | Status |
|---|---|---|
| [#1246](https://github.com/relatedb/relate/issues/1246) | relate-wasm has no transactions: `BEGIN` and `ROLLBACK` are parse errors, and a script commits each statement on its own. | Fix merged 2026-12-03 in [#1251](https://github.com/relatedb/relate/pull/1251): `RelateDb` gains `begin()`, `commit()` and `rollback()`. Released in relate-wasm 1.6.0 (npm, Dec 8). |
| [#1253](https://github.com/relatedb/relate/issues/1253) | A relationship predicate inside a quantified `ALL SHORTEST` doesn't finish, and `allShortestPaths` with a `WHERE` takes about a minute when no path is left. | Fix merged 2026-12-04 in [#1270](https://github.com/relatedb/relate/pull/1270): the predicate is checked during the search. Relate's own timing of the reported shape: 43.5 s before, 0.7 ms after. Released in relate-wasm 1.6.0 (npm, Dec 8). |
| [#1102](https://github.com/relatedb/relate/issues/1102) | `EXISTS` over a quantified path with both ends bound takes seconds where `ANY SHORTEST` takes milliseconds. | Fix merged 2026-12-04 in [#1308](https://github.com/relatedb/relate/pull/1308/files), a correction to the frontier rung's cost gate for directed hops, which adds `issue_1102_braided_river_exists_varlen` to Relate's tests, a regression test built from the repro's braided river; Relate's timing of the repro after the fix: 0.05 to 0.26 ms, from 13.6 s. Before that, another developer posted a fix branch on the thread; built and timed here: 7.1 s to 0.020 s, 13.0 s to 0.013 s, and over 300 s to 0.059 s on the 6,521-segment river network. Released in relate-wasm 1.6.0 (npm, Dec 8). |
| [#1156](https://github.com/relatedb/relate/issues/1156) | relate-wasm's traversal-depth limit can't be raised in the browser, though the CLI has a flag for it. | Closed 2026-12-08, resolved on main. In relate-wasm 1.6.0 (npm, Dec 8): the depth option from [#1107](https://github.com/relatedb/relate/pull/1107) (merged 2026-12-02, before this report) and the explicit-stack walk from [#1164](https://github.com/relatedb/relate/pull/1164). Merged after 1.6.0, for a later release: [#1503](https://github.com/relatedb/relate/pull/1503) (the browser error's wording) and [#1505](https://github.com/relatedb/relate/pull/1505) (the remaining variable-length walk). |

The race in the video and its GIF (`tools/race/`, the lane labelled "Relate main 699e435, built from source, not released") was timed on a local build of main 699e435 on Dec 5; the tests don't rerun those timings. 699e435 is in the v1.6.0 tag. The same race now runs in the tab on npm builds only, 1.5.0 against 1.6.0 (`web/upstream.html`, written by `tools/race/to_web.py`).

Two of the three fixes bear on Supporting records. The rollback gap (#1246) is closed: relate-wasm 1.6.0 (the version the page runs) has `begin()`, `commit()` and `rollback()`, from #1251, and Supporting records now deletes inside a transaction. The filter gap (#1253) is a separate question: Supporting records still deletes, because a `WHERE` after `ALL SHORTEST` does not filter during the search. The third, #1308, corrects the frontier rung's cost gate for directed hops, so the repro's `EXISTS` over a quantified path is served by the frontier rung where it used to fall through to an exponential walk: 0.05 to 0.26 ms by the PR's timing of the repro, from 13.6 s. All three are released in relate-wasm 1.6.0, which the page runs.

### Why a graph and not SQL

A recursive SQL query could return these rows as well. The case for the graph is that one statement walks the river and the sales chain together and returns each path: `call_list_one` runs the whole call list in a single Cypher query, and `reach_check_row` returns the path behind any one utility. The path is the deliverable: the breadcrumb a duty officer reads out on the phone.

## Ask it from Claude, over MCP

Relate's own MCP server, `relate serve --mcp stdio`, gives a Claude client two tools on this store: `read_cypher` and `get_schema`. The line below needs only the `relate` CLI (`curl -sSfL https://relatedb.ai/install.sh | bash`, then `export PATH="$HOME/.local/bin:$PATH"` so the shell and Claude Code find it), no clone: `--load` reads `store/first-call.rl` from GitHub into memory, and `--read-only` means there is no write tool and every write fails.

Claude Code, in one line:

```sh
claude mcp add --scope user first-call -- relate serve --database :memory: --load https://raw.githubusercontent.com/esbuilds/first-call/main/store/first-call.rl --read-only --mcp stdio
```

Claude Desktop: put this under `mcpServers` in `claude_desktop_config.json` and restart it. Claude Desktop doesn't read your shell's PATH, so `command` has to be the full path `command -v relate` prints (the install script puts it in `~/.local/bin`).

```json
"first-call": {
  "command": "/Users/you/.local/bin/relate",
  "args": ["serve", "--database", ":memory:", "--load", "https://raw.githubusercontent.com/esbuilds/first-call/main/store/first-call.rl", "--read-only", "--mcp", "stdio"]
}
```

From a clone, `--database /full/path/to/store/first-call.rl` in place of `--database :memory: --load ...` serves the file itself, read-only. `make agent` prints a Desktop config for a writable work copy ([agent.md](agent.md)).

**One call, as the server answers it.** The question: does Holly Springs' water come from below the Asheboro outfall, and through whom? This is the `read_cypher` call, written by hand to show its shape (a Claude client writes its own):

```cypher
MATCH (:Outfall {id: 'NC0026123001'})-[d:DISCHARGES_TO]->(s0:Seg)
MATCH sales = (:Utility {pwsid: 'NC0392050'})-[:BUYS_FROM]->{0,3}(u:Utility)
WHERE all(r IN relationships(sales) WHERE r.availability = 'P')
MATCH (u)-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH river = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN [x IN nodes(sales) | x.name] AS buys_from,
       round(d.km + reduce(k = 0.0, f IN relationships(river) | k + f.km), 1) AS river_km
ORDER BY size(buys_from), river_km LIMIT 1
```

The server's reply (its `stats` and `plan` fields cut here):

```text
{"columns":["buys_from","river_km"],"columnTypes":["LIST","FLOAT"],"rows":[{"buys_from":["HOLLY SPRINGS, TOWN OF","HARNETT REGIONAL WATER"],"river_km":174.4}], ... "elapsed_ms":0.83, ...}
```

Holly Springs buys water from Harnett Regional Water, whose intake is 174.4 river km below the outfall, the number the page shows on Holly Springs' row. A `CREATE` sent through the same tool comes back `isError: true`, "Only MATCH queries are allowed for read-query". Run on CLI 1.3.0 on 2026-12-07, with no model in the loop; `tests/agent/test_serve_readonly.py` sends this statement, read from this page, through a read-only server and checks the row. The pre-registered spill eval ran Claude through this server on a work copy ([agent.md](agent.md)).

## Explore the store with Relate

The committed store is `store/first-call.rl`, a Relate bundle. The page reads its own copy of the graph in the tab. The `relate` CLI opens the store file itself, and `--read-only` writes nothing and checkpoints nothing. Install the CLI with `curl -sSfL https://relatedb.ai/install.sh | bash`, put it on your PATH with `export PATH="$HOME/.local/bin:$PATH"`, then run these from the repo root. The store needs CLI 1.1.0 or later (it is written by relate-db 1.1.0); `tests/pipeline/test_readme_commands.py` runs every command below against the committed store and checks the output shown (last on CLI 1.3.0, 2026-11-26).

With no clone, `--load` reads the store from GitHub into memory, read-only, and runs one statement:

```sh
relate --load https://raw.githubusercontent.com/esbuilds/first-call/main/store/first-call.rl --mode table -c "MATCH (n:Notice)-[:NAMED]->(u:Utility) RETURN n.date AS date, count(u) AS named"
```

```text
+--------------+-------+
| date         | named |
+--------------+-------+
| "2026-07-22" | 10    |
+--------------+-------+
```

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
      21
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

**The what-if, in a real transaction.** relate-wasm had no transactions before 1.6.0 (`BEGIN` is a parse error; 1.6.0's JS API adds `begin()`, `commit()` and `rollback()`, from #1251), so the page sets a flag and offers Undo. The Python package is DB-API 2.0, so `pipeline/whatif.py` runs the same two templates inside one transaction on a temporary copy of the store. It closes the intake, reads the stranded buyers from the uncommitted write, rolls back, and reads again to show the write is gone. It needs the venv from "Rebuild and test".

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
STORE=https://raw.githubusercontent.com/esbuilds/first-call/ebc5a25d51a0e6b8b64a4be8dfd8ffd570fc391a/store/first-call.rl
curl -sL "$STORE" | shasum -a 256   # sha256sum on Linux; should print ad7ce5e62c424458053ae5ade94fa8bc488fee5741a8606f7ed7c10b99279cf7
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

## Rebuild and test

Only needed to rebuild the store or run the tests. The demo needs none of it.

Requirements: Python 3.10 or later for the full suite (3.9 for the judge commands), Node 22 or later (tested with 23), network access, and the `relate` CLI.

```sh
python3 -m venv .venv                       # 3.10 or later for the full suite; see the note below
.venv/bin/pip install -r requirements.txt   # pytest, relate-db 1.6.0
npm ci                                      # @relate/relate-wasm 1.6.0, for the Node tests
curl -sSfL https://relatedb.ai/install.sh | bash   # relate CLI into ~/.local/bin (1.6.0 to rebuild the store; tested with 1.6.0)
export PATH="$HOME/.local/bin:$PATH"
```

**Store versions.** The committed `store/first-call.rl` opens in the `relate` CLI 1.1 or later and in `relate-db` 1.1 or later: it was built with `relate-db` 1.1.0 and compacted by CLI 1.3.0, and its bytes stay as committed. Rebuilding it (`make store`) needs the CLI 1.6.0 with `relate-db` 1.6.0: the pair writes a newer snapshot format (version 9), which only CLI 1.6.0 and `relate-db` 1.6.0 open, and CLI 1.3.0 can't compact what `relate-db` 1.6.0 writes ("unsupported snapshot version 9"). Store bytes aren't deterministic, so every rebuild gives a new sha256 even from the same graph.json; the answer keys are compared row by row instead, and each committed rebuild is recorded in `eval/web/RECHECK-2026-12-01.md` and `eval/hops/RECHECK-2026-12-08.md`. A store you rebuild yourself has a hash no record names, so `tests/eval/test_hop_set.py` fails on it until you restore the committed file (`git checkout store/first-call.rl`).

The judge commands (the README's and judges.html's rows) run on macOS's own `python3`, which is 3.9. The full `pytest` run needs 3.10 or later, because some modules in `tools/` and `eval/` use `str | None` annotations at import. If `.venv` was made with 3.9, rebuild it with `python3.12 -m venv --clear .venv` (Homebrew's `brew install python@3.12`, or python.org) and install the requirements again. `make demo` runs on 3.9.

Then:

```sh
npm test                 # page logic in Node; needs .venv for the Python parity test
make data                # fetch the raw files into data/raw/ (cached; network)
.venv/bin/pytest -q      # pipeline, hero query, eval harness and MCP tests; needs data/raw and the relate CLI
make store               # rebuild store/first-call.rl, web/data/* (prompt.md copied from agent/prompt.md),
                         # agent/queries.json and docs/decisions/intake-review.md from data/raw
```

`make data` reads live public services. ECHO's bulk files are replaced over time, so a rebuild on a later date can give different counts than the committed store; `git diff web/data` and the tests will show it. (`store/first-call.rl` always shows as modified after a rebuild, because its bytes differ on every build; `git checkout store` restores it.) The committed store was built from files fetched on 2026-11-13.

