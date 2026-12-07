# Hop Decay: results

Written by `.venv/bin/python -m eval.hops_report eval/hops/run-2026-12-02` from the run files; nothing here is typed by hand. The rules for every table are in `REPORTING.md`, fixed before the run.

## Proofs

`questions.json`, `key.json`, `README.md`, `REPORTING.md` and `tools/hop_set.py` are anchored in Bitcoin block 978494, hash `000000000000000000016d61b97d62c9acaa2f717fd7b536232919c2ad37ea1c`, time 2026-12-02 16:46:13 UTC, 08:46:13 PT, from mempool.space. Each proof's last digest is that block's merkle root, `e103d228bc0c7289d3c11a54240a85467b02a892cbbd87d03ed749eb681df891`. No local Bitcoin node checked it.

## Runs and spend

| Agent | Run | Hops asked | Spend |
|---|---|---|---|
| graph | 1 | 132 of 132 | $1.02 |
| graph | 2 | 132 of 132 | $1.04 |
| web | 1 | 132 of 132 | $4.53 |
| web | 2 | 132 of 132 | $5.16 |
| all | | | $11.75 |

## Chain hops and controls, never pooled

| Agent | Set | right | wrong | unknown | no answer |
|---|---|---|---|---|---|
| graph | chain hops | 186 of 186 (100%) | 0 of 186 (0%) | 0 of 186 (0%) | 0 of 186 (0%) |
| graph | controls | 78 of 78 (100%) | 0 of 78 (0%) | 0 of 78 (0%) | 0 of 78 (0%) |
| web | chain hops | 175 of 186 (94%) | 9 of 186 (5%) | 2 of 186 (1%) | 0 of 186 (0%) |
| web | controls | 67 of 78 (86%) | 10 of 78 (13%) | 1 of 78 (1%) | 0 of 78 (0%) |

## Decay by hop position

Share of (chain, run) pairs whose k-th hop was answered right; a hop on several chains counts once per chain. Controls beside it.

| Agent | Hop 1 | Hop 2 | Hop 3 | Hop 4 | Controls right |
|---|---|---|---|---|---|
| graph | 358 of 358 (100%) | 314 of 314 (100%) | 116 of 116 (100%) | 14 of 14 (100%) | 78 of 78 (100%) |
| web | 358 of 358 (100%) | 309 of 314 (98%) | 94 of 116 (81%) | 14 of 14 (100%) | 67 of 78 (86%) |

## By chain length: every hop right, and the board's chain accuracy

Every hop right: share of (chain, run) pairs in this run whose hops were all answered right. Board: share of (chain, board run) pairs in the 2026-11-30 runs (3 runs) whose answer credited the chain's system, lenient then strict as in `eval/web/SCORES.md`. The board was not rerun.

| Agent | Length | Chains | Every hop right | Board, lenient | Board, strict |
|---|---|---|---|---|---|
| graph | 1 | 22 | 44 of 44 (100%) | 66 of 66 (100%) | 66 of 66 (100%) |
| graph | 2 | 99 | 198 of 198 (100%) | 297 of 297 (100%) | 297 of 297 (100%) |
| graph | 3 | 51 | 102 of 102 (100%) | 153 of 153 (100%) | 153 of 153 (100%) |
| graph | 4 | 7 | 14 of 14 (100%) | 21 of 21 (100%) | 21 of 21 (100%) |
| web | 1 | 22 | 44 of 44 (100%) | 29 of 66 (44%) | 21 of 66 (32%) |
| web | 2 | 99 | 193 of 198 (97%) | 34 of 297 (11%) | 13 of 297 (4%) |
| web | 3 | 51 | 88 of 102 (86%) | 2 of 153 (1%) | 0 of 153 (0%) |
| web | 4 | 7 | 6 of 14 (43%) | 0 of 21 (0%) | 0 of 21 (0%) |

## Hedged replies

A reply is hedged if its final text holds one of the words fixed in `REPORTING.md`. Published beside accuracy, never folded into it. "Still answered" is a hedged reply that gave true or false, the nearest mechanical count to answering when the prompt said unknown.

| Agent | Run | Set | Hedged | Hedged, still answered | Hedged, unknown or none |
|---|---|---|---|---|---|
| graph | 1 | chain hops | 1 of 93 (1%) | 1 | 0 |
| graph | 1 | controls | 1 of 39 (3%) | 1 | 0 |
| graph | 2 | chain hops | 0 of 93 (0%) | 0 | 0 |
| graph | 2 | controls | 4 of 39 (10%) | 4 | 0 |
| web | 1 | chain hops | 40 of 93 (43%) | 40 | 0 |
| web | 1 | controls | 12 of 39 (31%) | 12 | 0 |
| web | 2 | chain hops | 34 of 93 (37%) | 34 | 0 |
| web | 2 | controls | 14 of 39 (36%) | 14 | 0 |

## Not pre-registered: replies with no tool call

Found after the run, reading transcripts; not in `REPORTING.md`. A reply with no tool call (the run file's `tool_calls` is 0) answered without searching, fetching or querying. Counted mechanically, split by right and wrong.

| Agent | Run | Set | No tool call | of which right | of which not right |
|---|---|---|---|---|---|
| graph | 1 | chain hops | 0 of 93 (0%) | 0 | 0 |
| graph | 1 | controls | 0 of 39 (0%) | 0 | 0 |
| graph | 2 | chain hops | 0 of 93 (0%) | 0 | 0 |
| graph | 2 | controls | 0 of 39 (0%) | 0 | 0 |
| web | 1 | chain hops | 15 of 93 (16%) | 12 | 3 |
| web | 1 | controls | 17 of 39 (44%) | 15 | 2 |
| web | 2 | chain hops | 10 of 93 (11%) | 10 | 0 |
| web | 2 | controls | 17 of 39 (44%) | 16 | 1 |

## Fetch errors

web_fetch results that came back as an error, by error code, both runs together. `url_not_in_prior_context` is the tool refusing a URL that has not appeared earlier in the conversation, the same rule as on the board.

| Agent | Error | Count |
|---|---|---|
| web | `url_not_in_prior_context` | 68 |
| web | `url_not_allowed` | 15 |
| web | `url_not_accessible` | 7 |
| web | `invalid_tool_input` | 3 |

## Notes from the transcripts

- Replies the web agent wrote from memory carried facts that differ from the permits. In run 1, hop 46's reply places T.Z. Osborne WWTP in Durham; the permit (NC0047384) is Greensboro's plant. In run 1, hop 2's reply places the Alpek Polyester outfall near Leland; the permit's outfall 001 (NC0003719) is near Fayetteville, inside question 21's box. The web agent's "no" on Alpek to Brunswick County, Riegelwood, Bladen Bluffs and Pender County (hops 2, 3 and 5 in run 1; 2 and 6 in run 2) each rest on placing the plant near Leland or Wilmington.
- Hop 46 (a control) turns on how the store places one intake. The store snaps Cary's Jordan Lake intake (NC0392020-S01) to the New Hope River reach (eval/web/RECHECK-2026-12-01.md, record 1). The graph says there is no path from Osborne's reach to Cary's reach (as of store a2735e1b); the web agent's replies say yes in both runs, on the reasoning that Jordan Lake lies downstream.
