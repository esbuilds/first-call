# Demo video checklist (spec section 10)

For Eric, recording day. Target 1:50. Every number said aloud must match the shipped store that day, so do the re-run list at the bottom first.

## Opener: airplane mode, on a phone (about 8 seconds, filmed by Eric)

One hand, one phone, the Pages URL. Before filming: open `https://esbuilds.github.io/first-call/` on the phone with the network on and let the Asheboro story finish once (that load is what `web/sw.js` keeps). Then, on camera: a thumb switches airplane mode on, force-quits the browser, reopens it, and the page comes back; tap Greensboro and the list redraws to 78 systems and 1,330,651 people, with "Network off. Still answering: the graph and Relate are in this tab." under the headline.

Voice: "Airplane mode. The database is in this tab, so it keeps answering." Say why, or it reads as a stunt. Don't pick "today's flow" under "Hours at" here: that one needs the network and says so. Numbers: Greensboro 78 / 1,330,651, `tools/check_offline.py` (the same check runs offline). If the opener is used, the 1:15 Wi-Fi beat below can be cut to save time.

## Beats, with each spoken number bound to where it comes from

| Time | Screen | Voice | Numbers, and what backs them |
|---|---|---|---|
| 0:00 | DEQ release, July 22, 2026: 2,010 ppb, DEQ's safe level for the discharge 22 ppb monthly average, ten names highlighted | "In July, this plant measured 2,010 parts per billion of a likely carcinogen in its discharge. DEQ's safe level for that discharge is 22, as a monthly average. The notice names ten water systems." | 2,010 ppb, 22 ppb, ten names: the release itself (link in README). Don't say "ninety times": 2,010 is one sample and 22 is a monthly average. Say "the notice names ten," never that the state called only ten. |
| 0:12 | Radius circle around Asheboro | "Every tool draws a circle. Water doesn't flow in circles." | On screen: 51 intakes in the 50-mile circle, 2 downstream, 2 of the 10 notice systems. Query `radius_contrast`; test "reachCheck: no path to Raleigh... radiusContrast numbers" in tests/web/calllist.test.mjs; docs/decisions/numbers.md. |
| 0:22 | River lights downstream; intakes switch on in order with km and hours | "First Call walks the river. Same ten systems, in arrival order, with how long each has." | Ten systems, same PWSIDs as the notice: query `call_list_river`; `test_asheboro_river_only`. Farthest is 368.7 river km (Global Cellulose Fiber-Riegelwood, named in the notice as International Paper Co.). Hours are at mean annual flow. |
| 0:40 | Lines leave the river to buyer towns; counter climbs to 77 systems, 1,322,885 people | "Then it follows the pipe. Sixty-seven more systems buy this water and never appear on a river map." | 77 systems, 1,322,885 people: `call_list_river` + `call_list_buyers`; `test_asheboro_with_buyers` and JS "Asheboro: 77 systems..." "Sixty-seven" is 77 minus the 10 river systems. "1.3 million" rounds 1,322,885. If you mention the conservative figure, it is 47 / 1,069,372 (same tests); tap the "*" after PEOPLE in the caption card to show it on screen. |
| 0:58 | The Cypher panel with query time in ms, switching between the `call_list_river` and `call_list_buyers` tabs. The panel starts collapsed to one bar (query name, rows, ms): click the bar, or any underlined number, to open it before this beat | Recommended: "Two Cypher patterns in Relate: one walks the river to every intake, one follows the sales chain to every buyer." | The ms on screen is live (about 20 ms for `call_list_river`, 4 ms for `call_list_buyers` in Chrome on 2026-11-13). Do not use the spec's line "One path in Relate: river, intake, utility, buyer": the call list runs two patterns, so "one path" overclaims. (Only `reach_check` crosses both networks in one statement; Eric can override if he shows that query instead.) |
| 1:08 | Kings Bluff rows show "no estimate, tidal" | "Where the math stops holding, it says so." | Tidal from km 327.6 (the store's number; the spec's 329.7 is outdated, do not say it). Brunswick County, CFPUA, Pender County and Global Cellulose Fiber-Riegelwood are refused; Bladen Bluffs shows "at least 188 h" with a LOCK POOLS tag (the full reason is the tooltip). `test_clock_rules`. |
| 1:15 | Address bar and Wi-Fi-off icon | "This is a browser tab. The database is one file, running offline." | Do this with Wi-Fi actually off, after the page has loaded from `make demo`. The tab rebuilds the graph from web/data/graph.json, made from the same build as store/first-call.rl; "one file" refers to the committed store. |
| 1:23 | Agent: call sheet with breadcrumbs; "Will it reach Raleigh?" returns no path with the query | "The agent drafts the calls and only answers from paths it can show." | Needs your real key (Ask panel) or Claude Desktop via `make agent`. "No path" to Raleigh: `test_no_path_to_raleigh`, `explain_path` test in tests/web/agent.test.mjs. Wi-Fi must be back on for this beat. Keep it to about 8 seconds: show the answer, don't scroll it. |
| 1:31 | Agent (Claude Desktop is best: it shows the Relate MCP tool calls): "Fuquay-Varina wants 6 million gallons a day from Sanford's water plant, moved to the Neuse. Who is downstream of that withdrawal?" | "Same graph, opposite question. Fuquay-Varina wants six million gallons a day out of Sanford's plant. Everyone who filed against it is on this list, and so is Fuquay-Varina." | 69 systems, 1,261,643 people (conservative 41 / 1,010,956): `intake_start` + `call_list_river_seg` + `call_list_buyers`; JS test "downstream from a utility's intake". On the list: Fayetteville PWC, CFPUA, Brunswick County, Sampson Co Water District II (through Dunn); Fuquay-Varina through Harnett Regional. The transfer request: 6.17 MGD, source Sanford's Tri-Rivers plant (NCDEQ Fuquay-Varina IBT page; Fayetteville, Brunswick and Sampson County statements; CFPUA's 1,900 comments, WECT 2026-03-26). Say "filed against it" or "objected", never that the transfer will harm them: the graph has no volumes. Check the IBT has no final decision before recording. |
| 1:45 | Repo URL, title | "First Call. Built on Relate." | github.com/esbuilds/first-call (make it public before submitting). |

Words to avoid on camera: never call the Asheboro plant (or any facility) "the source" of anything; say "this outfall" or "this plant." Do not say "people drinking Cape Fear water" for 1.3 million; say "people served by these systems."

## Re-run on recording day, then check these

1. `make store` (rebuilds from the cached data/raw), then `.venv/bin/pytest -q` and `npm test`. All must pass. `git status` should show no change under web/data/ or agent/. store/first-call.rl always shows as modified after a rebuild (its bytes differ every build even when the graph is the same); the tests are the check on its contents. `git checkout store` puts the committed file back.
2. To catch upstream changes in ECHO's files, move data/raw aside, run `make data` and `make store` again, then the tests. If any of these differ, the voiceover must follow the store, and the README and this file need the new numbers:
   - river walk: 10 systems, 806,849 people
   - headline: 77 systems, 1,322,885 people (67 more than the river ten)
   - conservative: 47 systems, 1,069,372 people
   - emergency: 114 systems, 2,319,049 people
   - radius: 51 / 2 / 2 of 10
   - tidal line: km 327.6
   - Bladen Bluffs: at least 188 hours
   - farthest notice system: 368.7 river km
3. Load the page with `make demo` and watch the counter end on the same 77 and 1,322,885.
4. Put things back: if step 2 changed nothing you want to keep, `git checkout store web/data agent/queries.json` and restore the original data/raw.
