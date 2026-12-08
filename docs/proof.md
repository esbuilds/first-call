# Proof: what was checked, sealed and stamped

## The seal

A call list is a deterministic function of the graph, the Cypher statement and the start. So a hash of the graph and the statements fixes every list the page can draw, and a list computed later from the same inputs is the list that existed when they were hashed.

The seal is made on Dec 10, 2026; until then `web/data/seal.json` and `eval/lists/SEAL.md` are not in the repo.

`tools/seal.mjs` writes two files:

- `web/data/seal.json`: the SHA-256 of `store/first-call.rl`, of `web/data/graph.json` (the page's copy of the store) and of the `call_list_one` and `call_list_one_seg` statements in `web/data/queries.json`, and the relate-wasm version. It also holds one `list_sha256` for each of the 759 outfalls in `web/data/sweep.json` (`call_list_one` from the outfall) and for each of the 6,521 river reaches (`call_list_one_seg` from the reach's upstream end). A `list_sha256` is the SHA-256 of the list's PWSIDs, sorted, one per line, with a trailing newline. Before writing, the tool checks that every outfall list has the counts `sweep.json` gives it.
- `eval/lists/SEAL.md`: the same values, the SHA-256 of `seal.json`, and the counts of the 759 outfall lists.

`SEAL.md` is stamped with OpenTimestamps (`eval/lists/SEAL.md.ots`), the same way as the answer key in `eval/web/`. The stamp proves `SEAL.md`, and through the hash in it `seal.json`, existed no later than the Bitcoin block that confirms it. Right after stamping, the proof holds only the calendars' pending attestations. The Bitcoin attestation comes a few hours later, when a block confirms it, and `ots upgrade` folds it in.

## Check it

From a clone, with Node 20 or later (`npm ci` installs relate-wasm) and `pip install opentimestamps-client` (or the repo's `.venv`):

```sh
# 1. seal.json is the file SEAL.md names
shasum -a 256 web/data/seal.json
grep seal_json_sha256 eval/lists/SEAL.md

# 2. SEAL.md is the stamped file, and which Bitcoin block stamps it
ots upgrade eval/lists/SEAL.md.ots   # needed once, a few hours after the stamp
ots info eval/lists/SEAL.md.ots      # ends in BitcoinBlockHeaderAttestation(<height>)
ots verify eval/lists/SEAL.md.ots    # needs a local Bitcoin node; or drop both files on opentimestamps.org

# 3. Recompute every list from the committed graph: the output is byte-identical to the sealed file
node tools/seal.mjs --out /tmp/seal-check --date "$(jq -r .date web/data/seal.json)"
cmp web/data/seal.json /tmp/seal-check/web/data/seal.json && echo "same 7,280 lists"
```

Step 3 runs about 7,280 call lists in relate-wasm.

## Since the seal

DEQ publishes sanitary sewer overflow reports in a public feed, which `watch.html` reads on load. For each report that started on a day after the seal date (Eastern time) and is upstream of a drinking water intake, the page:

1. checks that the graph, both statements and relate-wasm are the sealed ones, and computes nothing if any differs;
2. computes the call list of the report's reach the way the seal did, and shows its hash beside the sealed hash for that reach;
3. opens the call list from the report's own point, the one a duty officer would use.

A matched row means the list for that reach was fixed before the report was filed: the stamp dates the seal to the Bitcoin block that confirms it. From Node, `node tools/since_seal.mjs` prints the same rows from one read of DEQ's feed, and adds the store's hash, which the page can't check because it loads `graph.json`, not the `.rl` file.

## The daily Source check

`.github/workflows/daily-check.yml` runs once a day: `tools/daily_check.mjs` runs the page's own Source check on Asheboro's 77 systems. The 67 water sales are each asked of EPA's SDWIS record, live. The 72 river reaches are checked against USGS NLDI's answer recorded on Dec 2 (`web/data/second-opinion.json`): NLDI's robots.txt keeps automated clients out of `/nldi/linked-data/`, so only the page asks it live, when a person presses. A run is green only when all 139 match and every EPA answer was live. Each run is listed in the repo's Actions tab, with `checked.json` as its artifact.
