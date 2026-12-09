# Demo video: the shot list (2026-12-01)

The one script for recording day. It replaces the Nov 14, 21, 25 and 28 scripts in the coordinator's folder and the older beats in this file. Target 1:55, cap 2:00. Every number said aloud is on screen when it's said. Each one below was read off the page at 1600x900 (main f8ba13d on 2026-12-01, rechecked on 6c5b4da with relate-wasm 1.5.0), or, for the two cards, from the file named.

The screen beats are recorded by script (`make film`): each beat is framed on its subject, its text at least 28 px tall at 1080p (26 px for the printed sheet), with a lower-third for its number. Eric supplies the voice, one take against the finished clips. Revised 2026-12-01 after a pass against the hackathon playbook: offline is no longer pitched as the difference, so the phone shot is cut and beat 4 is the printed call sheet.

## Beats

| # | Time | Screen | Voice |
|---|---|---|---|
| 1 | 0:00 to 0:08 | Still of NC DEQ's July 22, 2026 release, slow push. The ten system names highlighted; 2,010 ppb and 22 ppb visible. Hard cut to the map on "seventy-seven". | "In July, North Carolina's notice about a chemical in Asheboro's discharge named ten water systems. The graph finds seventy-seven." |
| 2 | 0:08 to 0:27 | `?pace=slow` story. Circle: "51 intakes inside 50 miles, 2 downstream", "The circle holds 2 of the 10 systems the notice named." River: intakes turn blue. Pipe: sales lines; the counter ends on "77 systems 1,322,885 people served", "The notice named 10 of these systems. The other 67 are reached through water sales." | "A fifty-mile circle catches two of the ten. Walk the river and you get the same ten, in arrival order. Follow the sales records, up to three deep, and it's seventy-seven systems, 1.3 million people served." |
| 3 | 0:27 to 0:41 | Click the 77: drawer opens on "Cypher · call_list_one". Click **Plan**: "PROFILE call_list_one · 17 operators · 77 rows" (relate-wasm 1.6.0, call_list_one since 2026-12-08; two lines read "counted in the operator above"). Takes filmed before Dec 8 show 16 operators: that statement is now call_list_one_before. Close; Holly Springs' row opens its path: "174.4 river km to the intake", "buys from HARNETT REGIONAL WATER". | "The whole list is one Cypher statement in Relate, and this is the engine's own plan for it, run in the tab. Holly Springs is on the list because it buys water from Harnett Regional Water." |
| 4 | 0:41 to 0:51 | The call sheet: Asheboro's list as it prints (print media, US letter), first the top rows of page 1, whole rows from name to phone number, then a pull back to both pages side by side. One line per system in arrival order: river km, hours, people served, "Public administrative contact (SDWIS)". | "This is what the duty officer gets: two pages, in the order the river reaches them, with a phone number on every line." |
| 5 | 0:51 to 1:03 | Back on Asheboro. Click **Take one sale record away**: "77 to 61 systems", "Without the sale record JOHNSTON CO-WEST buys from HARNETT REGIONAL WATER: 16 systems leave the list." Grey rows. | "Take away one sale record, Johnston County West buying from Harnett, and sixteen systems leave the list. Every row rests on records you can name." |
| 6 | 1:03 to 1:16 | Oak Island, **What's upstream of this tap?**: "609 permitted outfalls upstream, 46 major". Click **Play it for the July 2026 notice**: cards draw, the caption ends "609 to 2 permitted outfalls still consistent with these samples, 9 river samples so far." | "Now run it backward. From Oak Island's tap, 609 permitted outfalls are upstream. The graph picks where to sample, and played for the July notice, nine picks narrow it to two." |
| 7 | 1:16 to 1:24 | **Check a system**: Raleigh. "RALEIGH, CITY OF (NC0392010). No path. This system is not reached from here by the river or by up to three sales." | "And where there's no path in this graph, by river or by sale, it says so. Raleigh: no path." |
| 8 | 1:24 to 1:40 | Board card, drawn by `make film` for the video only: "Same model, same 25 questions, 3 runs each. Lists and counts.", "Graph agent 57 of 57", "Web search agent 3 of 57", "Key stamped in Bitcoin before the run; it scores agreement with the store." Numbers read from README.md paragraph 3. Each piece fades in as the voice reaches it: title, then 57 of 57 at "fifty-seven of fifty-seven", 3 of 57 at "three", the key line at "The key reads". | "Same twenty-five questions to two agents, answers stamped before the run. On lists and counts, the agent with the graph got fifty-seven of fifty-seven; with web search, three. The key reads the same store, so that's agreement with the store." No total is spoken; B's header line may set the final words. |
| 9 | 1:40 to 1:55 | End card, drawn by `make film` for the video only: "First Call", the tagline from the page header, "One Relate file in the repo: store/first-call.rl", the README's clone line and `cd first-call && make demo`, and esbuilds.github.io/first-call. Title and tagline first; the file line at "The graph is one Relate file", the clone line at "clone it", the URL at "First Call:". | "It names who is downstream and who buys from them. It says nothing about anyone's water. The graph is one Relate file in the repo: clone it, make demo. First Call: who to call when something goes into the river." |

About 260 words over 115 s. Tightest: beat 9 (41 words in 15 s), beat 3 (32 in 14 s) and beat 6 (31 in 13 s). Cut order if long: "Every row rests on records you can name" (5), "run in the tab" (3), "Now run it backward" (6), "The graph is one Relate file in the repo" (9, keep "clone it, make demo"). Never cut beat 9's limit line ("It says nothing about anyone's water").

Upstream (4 Relate issues filed Dec 1 to Dec 3, 3 fixed and merged by Dec 4, [the list](relate.md#reported-upstream)) has no beat yet: the nine are full, and a spoken 4 and 3 would need their own card. Said anywhere, it is "fixed and merged upstream", not released.

Two fixes from the old checklist: the call list is one statement (`call_list_one`), not "two Cypher patterns"; and the close is the page's tagline, not "Built on Relate".

## Every spoken number, where it shows, what pins it

| Said | On screen (f8ba13d) | Pinned by |
|---|---|---|
| ten (the notice) | Beat 1 still; lower third "The notice named 10 of these 77 systems." | `test_asheboro_river_only` (same ten PWSIDs); `docs/numbers.md` quotes the release |
| seventy-seven, 1.3 million | `#answer-head` "77 water systems · 1,322,885 people served"; `#saved-answer` | `test_call_list_one_counts_the_77`, `test_asheboro_with_buyers` |
| two of the ten (circle) | Caption at stage radius: "The circle holds 2 of the 10" | "reachCheck: no path to Raleigh... radiusContrast numbers" (calllist.test.mjs) |
| same ten | Caption at done: "The notice named 10 of these systems. The other 67 are reached through water sales." | `test_asheboro_river_only` |
| up to three deep | Caption at stage pipe: "Then the pipe: buyers, up to three sales deep." | `call_list_one` text (`BUYS_FROM*0..3`) |
| one statement, Plan (not spoken: 17 operators, call_list_one since 2026-12-08) | Drawer "Cypher · call_list_one"; plan head "17 operators · 77 rows" (ms is live) | wasm_smoke.test.mjs `ops.length === 17`; call_list_one_before's 16 in remedy.test.mjs |
| Holly Springs buys from Harnett Regional Water | Holly Springs row: "buys from HARNETT REGIONAL WATER", "174.4 river km to the intake", "123 hours at mean annual flow" | tour stop 3 in `tools/check_tour.py` |
| two pages, a phone number on each of Asheboro's 77 lines | Print sheet: 2 US letter pages; all 77 rows show a phone number in the SDWIS contact column (checked 2026-12-01 under print media, 77 of 77) | `tools/check_layout.py` "print: 2 pages on US letter"; `make film` beat 4 asserts 77 rows with a phone and 2 pages |
| sixteen leave (77 to 61, 1,155,617 on screen) | Caption "77 to 61 systems", "16 systems leave the list" | "callListOne with cut ... gives 61 / 1,155,617" (calllist.test.mjs) |
| 609 upstream | Upstream panel and caption "609 permitted outfalls upstream, 46 major" | "upstreamOf: Oak Island has 609..." (calllist.test.mjs), `test_basin_609_and_upstream_609_are_the_same_outfalls` |
| nine picks, two | Caption "609 to 2 ... 9 river samples so far" | "traceStep from Oak Island's tap: 609, ... in 9 samples" (calllist.test.mjs); `check_offline.py` trace check |
| Raleigh, no path | `#checkout` "No path." | `test_no_path_to_raleigh` |
| twenty-five questions; fifty-seven of fifty-seven; three | Board card, from README.md paragraph 3 "got all 57 list and count answers right. With web search it got 3 of 57" | `make film` beat 8 reads and asserts README paragraph 3; the answer key and its Bitcoin stamp are in eval/web/ |

Not spoken, visible only: 2,010 ppb and 22 ppb (incident card and the release). Don't say "ninety times": 2,010 is one sample and 22 is a monthly average.

Corrected from the Dec 1 film lens draft: the trace starts from 609, not 610 (610 is the basin count of outfalls that reach an intake; the panel counts 609 above Oak Island's tap). The trace's samples are not real: the page says "These are not real samples", so the voice says the graph picks where to sample and the notice plays the answers.

## Wording

- "The notice named 10." Never that the state "missed" or "only called" anyone.
- Oak Island and every town: "downstream of", "buys water from", "people served". Never contaminated or unsafe.
- Upstream: "permitted outfalls upstream". An outfall that stays in the trace is "still consistent with these samples", never "the source".
- A permit is not a finding. If a terminated permit shows on screen, it is "permit terminated <year>", nothing more.
- No ranking of utilities.
- "No path" means not reachable in this graph, by river or by up to three sales. Never "safe" or "unaffected".
- Offline is a property of the page, not the pitch; `tools/check_offline.py` covers it.

## Beat 1: the release still

Ready: `build-2026-12-01/film-out/beat1-release-16x9.png` (2000x1126), a render of DEQ's July 22, 2026 release (link in `docs/numbers.md`) with the 2,010 ppb and 22 ppb sentence and the ten names highlighted in yellow. The highlight is ours, added to the local render; the press-contact column is cropped out. `release_still.py` beside it regenerates it in one page load (robots.txt allows /news/). `make film NOTICE=<that png>` films it as a static clip with a slow push toward the names. Quote the names in the release's own words: Bladen Bluffs Water System, Brunswick County, Cape Fear Public Utility Authority, the City of Dunn, the Fayetteville Public Works Commission, Harnett Regional Water, International Paper Co., Pender County, Pilgrim's Pride Water System and the City of Sanford.

## Before recording

1. `.venv/bin/pytest -q` and `npm test` on the commit being filmed. All pass.
2. `make film` (step 2) asserts each beat's on-screen numbers before it keeps the clip. A number that moved fails the run; then this table, the voice and the README follow the page.
3. Clear any call log (End call log) and untick **Include emergency connections**.
4. Read the voice against the timing sheet `make film` writes; land between 1:52 and 1:58.

## Cut from earlier scripts

The airplane-mode phone shot (offline), tidal rows (Kings Bluff), the Fuquay-Varina transfer, the emergency toggle, storm mode, the drill, the November flow clock and the live Ask panel. All still work on the page; nine beats is full.
