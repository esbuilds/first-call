# Hop Decay: the board's list questions, one hop at a time

On the two-agent board (`eval/web/KEY.md`, `eval/web/SCORES.md`) the graph agent got every list right and the web agent got few. This folder asks where the web agent loses them. Each system on each of the board's list answers rests on a short chain of facts. We cut every chain into its single hops, ask both agents each hop on its own, and compare hop accuracy with chain accuracy at each chain length.

`questions.json` and `key.json` are written by `.venv/bin/python -m tools.hop_set` from the stamped board files and the store; nothing in them is typed by hand. `--check` rebuilds both in memory and compares. Both files were stamped with OpenTimestamps (`*.ots`) and committed before any model saw a hop.

## Which store

The hops are cut from `store/first-call.rl` as it stands on main 54306f1 (SHA-256 in both files as `store_sha256`). That is not the store the board key was answered from (`board_store_sha256`): the store was rebuilt three times after the key was stamped, and `eval/web/RECHECK-2026-12-01.md` records each rebuild with all 25 board answers unchanged. The generator refuses any store that is neither the key's own nor one a record names. It also rebuilds every list answer from the chains it cuts and stops unless all nine match the stamped key exactly.

## How a chain is cut into hops

The board's list questions are 1, 3, 5, 6, 8, 16, 17, 20 and 21. For each system on each answer there is one chain, and each step of the chain is one hop:

- **River hop** (area `downstream`): "Does SYSTEM (PWSID) have a drinking-water intake downstream of outfall 001 of PLANT (NPDES permit ...)?" The walk along the river from the outfall's reach to the intake's reach counts as one hop, however many segments it crosses, because "is this intake below that outfall" is the single fact a person would look up.
- **Sale hop** (area `sales`): "Does BUYER (PWSID) buy water from SELLER (PWSID) through a permanent purchase connection?" One permanent `BUYS_FROM` link in SDWIS.
- **Box hop** (area `storm`, question 21 only): "Is outfall ... a major permitted outfall whose latitude and longitude are inside the box?"

A chain's length is its number of hops:

- Questions 1, 3 (a river system), 20 (Sanford itself): one river hop, length 1.
- Questions 3, 5, 6 and 20 (a buyer): the river hop to the system the chain starts from, then one sale hop per sale, length 2 to 4. Question 20's chains start at Sanford.
- Question 8: one sale hop per sale back from Oak Island.
- Questions 16 and 17: the river hop from Asheboro and the river hop from T.Z. Osborne, length 2. For question 17 the Osborne hop's answer is "no".
- Question 21: the box hop for the outfall, then its river hop, length 2.

Where a system has several chains, the generator takes the shortest, and among equal lengths the first by its PWSIDs in order. It is one chain of several; another would cut into different hops of the same kinds.

Each system is asked with its SDWIS name and PWSID, and each outfall with its NPDES permit, so a hop tests the link itself and not finding the system. A hop that sits on several chains is asked once. Each hop carries the Cypher that answers it on the store and its parameters.

What the hops do not cover: the "only", "no shorter chain" and "would drop off" conditions in questions 5, 6 and 20 ask about every other chain at once, a closed-world check with no single hop to ask. Those systems are scored on the chain that puts them on the list.

## Controls

A set where every answer is "yes" would reward an agent that always says yes. So the set also asks hops that are on no chain and whose answer is "no", chosen by a rule, not by hand:

- every system with a surface-water intake in the store that is not downstream of the Asheboro plant, and every one not downstream of the T.Z. Osborne plant;
- every purchase between two active systems on the Asheboro call list that SDWIS lists only as emergency or seasonal, never permanent.

`control` is true on these. They count toward hop accuracy and on no chain.

## Counts

132 hops: 93 on chains (92 "yes", 1 "no") and 39 controls ("no"). 179 chains: 22 of length 1, 99 of length 2, 51 of length 3, 7 of length 4.

## Files

- `questions.json`: the board's `ids` and `rules` (verbatim) and one yes/no question per hop, numbered 1 to 132, with `area`, `control`, `cypher` and `params`, plus the SHA-256 of the board files and stores it came from.
- `key.json`: each hop's answer (its Cypher's result on the store), and each chain: board question, system, length, hop numbers, and the path of outfall and PWSIDs it follows.
