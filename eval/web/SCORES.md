# Two-agent board: scores

Agreement with the committed answers in eval/web/KEY.md. It measures each agent against the store, not the store against the world. Lenient first: a list answer may name systems by the common names in eval/web/aliases.json; strict credits only a PWSID or SDWIS name. Written by `.venv/bin/python -m eval.board`.

| Agent | Run | Exact, lenient | Exact, strict | Lists: precision, recall (lenient) | Lists: precision, recall (strict) | Error |
|---|---|---|---|---|---|---|
| graph | 1 | 25 of 25 | 25 of 25 | 1.00, 1.00 | 1.00, 1.00 |  |
| graph | 2 | 25 of 25 | 25 of 25 | 1.00, 1.00 | 1.00, 1.00 |  |
| graph | 3 | 25 of 25 | 25 of 25 | 1.00, 1.00 | 1.00, 1.00 |  |
| web | 1 | 7 of 25 | 7 of 25 | 0.22, 0.16 | 0.22, 0.16 |  |
| web | 2 | 7 of 25 | 7 of 25 | 0.41, 0.28 | 0.24, 0.19 |  |
| web | 3 | 7 of 25 | 7 of 25 | 0.32, 0.20 | 0.25, 0.17 |  |

## Every miss

- web run 1, question 1: lenient precision 1.00, recall 0.40; strict precision 1.00, recall 0.40
- web run 1, question 3: answered unknown
- web run 1, question 4: answered unknown
- web run 1, question 5: answered unknown
- web run 1, question 6: answered unknown
- web run 1, question 9: got 4, want 6, off by 2
- web run 1, question 11: answered unknown
- web run 1, question 12: answered unknown
- web run 1, question 13: answered unknown
- web run 1, question 15: got 13, want 10, off by 3
- web run 1, question 16: answered unknown
- web run 1, question 17: lenient precision 0.00, recall 0.00; strict precision 0.00, recall 0.00
- web run 1, question 19: answered unknown
- web run 1, question 20: answered unknown
- web run 1, question 21: answered unknown
- web run 1, question 22: answered unknown
- web run 1, question 24: answered unknown
- web run 1, question 25: answered unknown
- web run 2, question 1: lenient precision 1.00, recall 0.80; strict precision 0.50, recall 0.40
- web run 2, question 3: answered unknown
- web run 2, question 4: answered unknown
- web run 2, question 5: lenient precision 0.68, recall 0.28; strict precision 0.43, recall 0.18; not credited even leniently: ['LEE COUNTY', 'SILER CITY', 'LILLINGTON, TOWN OF', 'SHALLOTTE, TOWN OF', 'SUNSET BEACH, TOWN OF', 'CALABASH, TOWN OF', 'SOUTHPORT, CITY OF', 'LELAND, TOWN OF', 'H2GO']
- web run 2, question 6: answered unknown
- web run 2, question 9: answered unknown
- web run 2, question 11: answered unknown
- web run 2, question 12: answered unknown
- web run 2, question 13: answered unknown
- web run 2, question 15: answered unknown
- web run 2, question 16: lenient precision 1.00, recall 0.44; strict precision 0.25, recall 0.11
- web run 2, question 17: lenient precision 0.00, recall 0.00; strict precision 0.00, recall 0.00
- web run 2, question 19: answered unknown
- web run 2, question 20: answered unknown
- web run 2, question 21: answered unknown
- web run 2, question 22: answered unknown
- web run 2, question 24: answered unknown
- web run 2, question 25: answered unknown
- web run 3, question 1: lenient precision 1.00, recall 0.50; strict precision 1.00, recall 0.50
- web run 3, question 3: lenient precision 0.92, recall 0.29; strict precision 0.21, recall 0.06; not credited even leniently: ['International Paper Co.', 'Southport']
- web run 3, question 4: answered unknown
- web run 3, question 5: answered unknown
- web run 3, question 6: answered unknown
- web run 3, question 9: got 4, want 6, off by 2
- web run 3, question 11: answered unknown
- web run 3, question 12: answered unknown
- web run 3, question 13: answered unknown
- web run 3, question 15: got 13, want 10, off by 3
- web run 3, question 16: answered unknown
- web run 3, question 17: answered unknown
- web run 3, question 19: answered unknown
- web run 3, question 20: answered unknown
- web run 3, question 21: answered unknown
- web run 3, question 22: answered unknown
- web run 3, question 24: answered unknown
- web run 3, question 25: answered unknown

## Flagged wording in final replies

Flag only; no answer is edited. Words: affected, at risk, contaminated, unsafe, exposed, exposure, danger, failed to notify.

None.
