# Two-agent board: scores

Agreement with the committed answers in eval/web/KEY.md. It measures each agent against the store, not the store against the world. Lenient first: a list answer may name systems by the common names in eval/web/aliases.json; strict credits only a PWSID or SDWIS name. Written by `.venv/bin/python -m eval.board`.

| Agent | Run | Exact, lenient | Exact, strict | Lists: precision, recall (lenient) | Lists: precision, recall (strict) | Error |
|---|---|---|---|---|---|---|
| graph | 1 | 3 of 3 | 3 of 3 | 1.00, 1.00 | 1.00, 1.00 |  |
| web | 1 | 0 of 3 | 0 of 3 | 0.90, 0.38 | 0.17, 0.06 |  |

## Every miss

- web run 1, question 1: lenient precision 1.00, recall 0.70; strict precision 0.14, recall 0.10
- web run 1, question 3: lenient precision 0.80, recall 0.05; strict precision 0.20, recall 0.01; not credited even leniently: ['LOWER CAPE FEAR WATER & SEWER AUTHORITY']
- web run 1, question 19: got 600, want 610, off by 10

## Flagged wording in final replies

Flag only; no answer is edited. Words: affected, at risk, contaminated, unsafe, exposed, exposure, danger, failed to notify.

None.
