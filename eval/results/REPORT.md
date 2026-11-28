# With Relate and with flat files: results

Pre-registration commit: d45fdbc5a717. Model: claude-sonnet-5-5, effort medium.

Pass line: met.

- relate median recall on asheboro: 1.00 (needs 0.95 or more)
- relate median recall on chemours: 1.00 (needs 0.95 or more)
- relate median recall on osborne: 1.00 (needs 0.95 or more)
- flat median missed on asheboro: 2 (needs 15 or more)
- flat median tool calls on asheboro: 17 against relate's 3 (needs 3 times or more)

## Medians

| event | arm | runs | recall | missed | tool calls | input tokens | output tokens | spend, all runs | notice recall |
|---|---|---|---|---|---|---|---|---|---|
| asheboro | flat | 3 | 0.97 | 2 | 17 | 476,295 | 10,054 | $1.14 | 1.00 |
| asheboro | relate | 3 | 1.00 | 0 | 3 | 61,061 | 7,036 | $0.58 | 1.00 |
| chemours | flat | 3 | 1.00 | 0 | 16 | 175,049 | 6,395 | $0.62 |  |
| chemours | relate | 3 | 1.00 | 0 | 3 | 48,321 | 4,269 | $0.30 |  |
| osborne | flat | 3 | 0.50 | 39 | 12 | 462,479 | 11,596 | $1.24 |  |
| osborne | relate | 3 | 1.00 | 0 | 3 | 110,423 | 7,440 | $0.55 |  |

Notice recall is the outside measure: the share of the systems the state's notice about the outfall names (for Asheboro, the July 22, 2026 DEQ release's ten) that the answer lists. It is not part of the pass line.


## Every run

| event | arm | run | status | recall | precision | missed | extra | raleigh | first | notice | tools | in_tok | out_tok | usd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| asheboro | flat | 1 | ok | 1.00 | 0.72 | 0 | 30 | yes | yes | 10/10 | 17 | 476,295 | 12,147 | 0.41 |
| asheboro | flat | 2 | ok | 0.97 | 0.71 | 2 | 30 | yes | yes | 10/10 | 17 | 497,930 | 9,960 | 0.42 |
| asheboro | flat | 3 | ok | 0.97 | 0.71 | 2 | 30 | yes | yes | 10/10 | 16 | 446,330 | 10,054 | 0.31 |
| asheboro | relate | 1 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes | 10/10 | 3 | 61,061 | 7,036 | 0.20 |
| asheboro | relate | 2 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes | 10/10 | 3 | 78,718 | 7,541 | 0.21 |
| asheboro | relate | 3 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes | 10/10 | 3 | 61,044 | 6,848 | 0.17 |
| chemours | flat | 1 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 17 | 175,049 | 6,513 | 0.17 |
| chemours | flat | 2 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 16 | 116,954 | 6,064 | 0.14 |
| chemours | flat | 3 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 15 | 410,184 | 6,395 | 0.30 |
| chemours | relate | 1 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 3 | 48,351 | 5,067 | 0.11 |
| chemours | relate | 2 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 3 | 48,321 | 4,262 | 0.11 |
| chemours | relate | 3 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 3 | 48,312 | 4,269 | 0.08 |
| osborne | flat | 1 | ok | 0.50 | 0.85 | 39 | 7 | yes | yes |  | 11 | 526,355 | 12,299 | 0.50 |
| osborne | flat | 2 | ok | 0.83 | 0.65 | 13 | 35 | yes | yes |  | 26 | 462,479 | 11,596 | 0.43 |
| osborne | flat | 3 | ok | 0.13 | 1.00 | 68 | 0 | yes | yes |  | 12 | 412,286 | 9,484 | 0.31 |
| osborne | relate | 1 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 3 | 110,423 | 7,771 | 0.21 |
| osborne | relate | 2 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 2 | 59,247 | 5,995 | 0.16 |
| osborne | relate | 3 | ok | 1.00 | 1.00 | 0 | 0 | yes | yes |  | 3 | 111,238 | 7,440 | 0.19 |

Total computed spend: $4.43. Transcripts are beside rows.jsonl.
