# Hop Decay: how the results are reported

Fixed before the full run and stamped with OpenTimestamps; the full run starts only after this file and the four stamped with the hop set (`questions.json`, `key.json`, `README.md`, `tools/hop_set.py`) are anchored in Bitcoin. `README.md` says how the hops are cut.

## Store

The hops are answered from store a2735e1b (RECHECK record 3, 25 of 25 board answers unchanged), not the key's f36ac6e1.

## Runs

Same model, effort, prompt, tools, caching, page cap and transcript trimming as the board (`eval/board_run.py`, imported by `eval/hops_run.py`, not copied). The board ran 3 runs; this runs 2. The 2026-12-02 slice (`slice-2026-12-02/`, 5 hops) measured about $0.07 a hop for the web agent and about $0.01 for the graph agent, so 132 hops come to about $10.50 a run for both agents, and 3 runs (about $31) would pass the $25 cap set for this job. 2 runs, at `--cap 25`. The slice is a smoke test of the runner and is not part of the results.

## Hop accuracy

The set is not balanced: 92 chain hops are "yes", 1 is "no" (question 17's Osborne hop), and the 39 controls are "no", so an agent that always said yes would get 92 of 132. There is never one pooled hop accuracy. For each agent:

- **Chain hops** (the 93 on a chain) and **controls** (the 39 on none) are reported separately: right, wrong, unknown, no answer, out of hops times runs.
- **Decay by position**: for position k = 1 to 4 (the k-th hop of a chain, counted from the outfall end, or from Oak Island for question 8), the share of (chain, run) pairs whose k-th hop was answered right, with the controls' share right printed beside it. A hop on several chains counts once for each chain it sits on.
- **By chain length**: for length 1 to 4, the share of (chain, run) pairs in which every hop of the chain was answered right.

A yes/no hop scores as the board scores yes/no (`eval/board.py`, `score_one`): exact match; "unknown" and no answer are misses.

## Chain accuracy, for comparison

Chain accuracy comes from the 2026-11-30 board runs as recorded in `eval/web/SCORES.md` and `eval/web/runs/`; the board is not rerun. A chain counts as found in a board run when that run's answer to the chain's board question is credited with the chain's system by the board's scorer. Lenient and strict are both reported, lenient first, as in `SCORES.md`. It is printed by chain length beside "every hop right" above, for each agent.

## Hedged answers

A fixed word list, matched case-insensitively as substrings on each agent's final text only (the text blocks of its last reply, `eval/board.py` `final_text`), for both agents:

"general knowledge", "recall", "assum", "best judgement", "likeliest", "did not confirm", "didn't confirm"

A reply is hedged if it contains any of them. The hedged count is published beside accuracy, split by chain hops and controls, by agent and run, and split again by whether the reply still answered true or false or answered unknown. It is never folded into accuracy. A substring can match a word used in another sense ("recall" in a product recall); the list is not edited after stamping, and matches are published as they fall.

"Answered when the prompt said unknown" is not reported. The prompt's condition is "if you can't determine it", a judgment about what the tools returned, and no mechanical test for it was fixed before the run. The hedged replies that still answered true or false are the nearest mechanical count, and are labeled as that.

## Disclosed tool behavior

- The web agent's web_fetch refuses a URL that has not appeared earlier in the conversation (`url_not_in_prior_context`). In the slice it refused EPA's ECHO, Envirofacts (data.epa.gov efservice) and SDWIS report URLs that the agent typed itself. This is the same tool, with the same rule, as on the board.
- In the slice, three web_fetch calls for ncwater.org local water supply plan reports for Dunn (03-43-010) and Harnett Regional (03-43-045) returned Benson's report (03-51-025). The agent noted it.
- Our own scripts make no fetch of ncwater.org; its `/WUDC/app/` path is outside what our scripts touch. Fetches the web agent makes through the API's tools are its own, as on the board.
