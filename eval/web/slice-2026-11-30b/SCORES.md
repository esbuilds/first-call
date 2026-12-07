# Two-agent board: scores

Agreement with the committed answers in eval/web/KEY.md. It measures each agent against the store, not the store against the world. Lenient first: a list answer may name systems by the common names in eval/web/aliases.json; strict credits only a PWSID or SDWIS name. Written by `.venv/bin/python -m eval.board`.

| Agent | Run | Exact, lenient | Exact, strict | Lists: precision, recall (lenient) | Lists: precision, recall (strict) | Error |
|---|---|---|---|---|---|---|
| graph | 1 | 2 of 3 | 2 of 3 | 1.00, 0.81 | 1.00, 0.81 |  |
| web | 1 | 0 of 3 | 0 of 3 | 0.44, 0.35 | 0.44, 0.35 |  |

## Every miss

- graph run 1, question 3: lenient precision 1.00, recall 0.62; strict precision 1.00, recall 0.62
- web run 1, question 1: lenient precision 0.88, recall 0.70; strict precision 0.88, recall 0.70
- web run 1, question 3: answered unknown
- web run 1, question 19: answered unknown

## Flagged wording in final replies

Flag only; no answer is edited. Words: affected, at risk, contaminated, unsafe, exposed, exposure, danger, failed to notify.

None.
