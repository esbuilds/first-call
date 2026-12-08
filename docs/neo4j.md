# First Call and Neo4j

First Call's store is one Relate file, `store/first-call.rl`. Relate speaks Bolt, so Neo4j's own tools can open that file directly, and `relate push` copies it into a real Neo4j. This page has the exact steps for both, with the counts from a run on December 3, 2026.

Tested with Relate CLI 1.3.0 on macOS, hosted Neo4j Browser in Chrome 158, Neo4j 2026.10.2 Community in Docker (2 GB heap) and cypher-shell 2026.10.2.

The scripts below need the `relate` CLI. If you don't have it, this puts it in `~/.local/bin`:

```sh
curl -sSfL https://relatedb.ai/install.sh | bash
export PATH="$HOME/.local/bin:$PATH"
```

![Neo4j Browser on the First Call store: the July 22 notice, the Asheboro outfall it is about, the ten systems it named and the systems that buy water from them](img/neo4j-browser.png)

## Open the store in Neo4j Browser

1. From a clone, serve the store read-only over Bolt. Pick any password; the script won't start a server without one.

   ```sh
   NEO4J_PASSWORD=pick-a-password tools/neo4j/serve.sh
   ```

   It runs `relate serve -d store/first-call.rl --read-only --bolt 7687` with user `neo4j` and your password (passed through `RELATE_AUTH`, so it stays out of the process list), and lets in Neo4j Browser and the any-graph page ([below](#your-own-neo4j-in-the-any-graph-page)). If a local Neo4j already holds port 7687, add `BOLT_PORT=7688` in front and use that port below.

2. Open [browser.neo4j.io](https://browser.neo4j.io) in Chrome. In the Connect URL field, type `localhost:7687` first. The protocol list only offers `bolt://` once a localhost address is in the field; pick it. Username `neo4j`, your password, then Connect.

3. Chrome asks once to let browser.neo4j.io reach devices on your local network, because the page is on the web and the server is on your machine. Allow it, or Connect fails with "Connection to instance failed" after about 30 seconds. Our check ran headless Chrome with that check switched off, so the prompt itself wasn't seen. Safari and Firefox weren't checked.

The server is read-only. A write typed into Browser comes back with "No write operations are allowed on this database", and the store's bytes don't change.

Three statements to paste:

**The notice graph.** The July 22 notice, the outfall it is about, the ten systems it named and every system that buys water from one of them.

```cypher
MATCH about = (n:Notice)-[:ABOUT]->(:Outfall)
MATCH named = (n)-[:NAMED]->(u:Utility)
OPTIONAL MATCH sold = (u)<-[:BUYS_FROM]-(:Utility)
RETURN about, named, sold
```

Browser draws 58 nodes (1 notice, 1 outfall, 56 utilities) and 63 relationships (1 ABOUT, 10 NAMED, 52 BUYS_FROM). That's the picture above.

**Asheboro's call list, by the page's own statement.** Set the parameters first, then paste `call_list_one` exactly as the page runs it (from `agent/queries.json`):

```text
:params {start_id: 'NC0026123001', include_emergency: false, max_sales: 3}
```

```cypher
// pattern: (:Outfall)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{0,200}(:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(:Utility)<-[:BUYS_FROM]-{0,3}(:Utility)
MATCH (o:Outfall {id: $start_id})-[d:DISCHARGES_TO]->(s0:Seg)
MATCH (i:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (u:Utility)-[:OPERATES]->(i)
MATCH p = ALL SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH u, i.id AS intake, [n IN nodes(p) | n.id] AS segs,
     d.km + reduce(k = 0.0, f IN relationships(p) | k + f.km) AS river_km,
     d.hours + reduce(h = 0.0, f IN relationships(p) | h + f.hours) AS hours,
     d.missing_km + reduce(m = 0.0, f IN relationships(p) | m + f.missing_km) AS missing_km,
     d.tidal OR any(f IN relationships(p) WHERE f.tidal) AS tidal,
     any(f IN relationships(p) WHERE f.pool) AS pool,
     reduce(t = CASE WHEN d.tidal THEN {km: 0.0, done: true} ELSE {km: d.km, done: false} END,
            f IN relationships(p) |
            CASE WHEN t.done OR f.tidal THEN {km: t.km, done: true}
                 ELSE {km: t.km + f.km, done: false} END).km AS tidal_from_km
ORDER BY river_km, intake, segs
WITH u, collect({intake: intake, segs: segs, river_km: river_km, hours: hours, missing_km: missing_km,
                 tidal: tidal, pool: pool, tidal_from_km: tidal_from_km})[0] AS r
WITH collect({u: u, r: r}) AS roots
WITH roots, [x IN roots | x.u.pwsid] AS river
UNWIND roots AS root
WITH river, root.u AS u, root.r AS r
MATCH chain = (u)<-[l:BUYS_FROM WHERE l.availability = 'P' OR $include_emergency]-{0,3}(b:Utility)
WHERE all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
  AND size(relationships(chain)) <= $max_sales
WITH river, b, u, r, size(relationships(chain)) AS depth, [n IN nodes(chain) | n.pwsid] AS sales
ORDER BY depth, r.river_km, sales
WITH river, b, collect({u: u, r: r, depth: depth, sales: sales})[0] AS best
WITH river, b, best.u AS u, best.r AS r, best.depth AS depth, best.sales AS sales
RETURN b.pwsid AS pwsid, b.name AS name, b.population AS people,
       CASE WHEN depth = 0 THEN 'intake' ELSE 'buyer' END AS kind,
       CASE WHEN depth = 0 THEN null ELSE sales[depth - 1] END AS via,
       depth AS sales_deep, r.river_km AS river_km, r.hours AS hours, r.missing_km AS missing_km,
       r.tidal AS tidal, r.pool AS pool, r.tidal_from_km AS tidal_from_km,
       [$start_id] + r.segs + [r.intake] + sales AS path,
       depth = 0 OR all(y IN [(b)-[l:BUYS_FROM]->(x:Utility) WHERE l.availability = 'P' OR $include_emergency | x.pwsid]
                        WHERE y IN river) AS conservative,
       b.own_source AS own_source
ORDER BY sales_deep, river_km, sales
```

Browser streams 77 records: the page's 77 systems, 1,322,885 people, 10 of them with their own intake on the river.

**One relationship the list rests on.** The page's Supporting records tool finds the few relationships Asheboro's list rests on: each one taken away in turn, kept only if the list changes without it. This is one of them: Oak Island's sale record from Brunswick County, Oak Island's only seller.

```cypher
MATCH p = (:Utility {pwsid: 'NC0410020'})-[:BUYS_FROM]->(:Utility {pwsid: 'NC0410045'})
RETURN p
```

Browser draws the two systems and the one sale record between them. Taken away (on a scratch copy of the store, never through this server), Asheboro's list has 76 systems and Oak Island isn't on it.

**From cypher-shell.** cypher-shell refuses a server that doesn't name itself as Neo4j ("Server does not identify as a genuine Neo4j instance"). Relate's documented `--bolt-identity` flag sets the name its Bolt server sends; `serve.sh` passes extra arguments through to `relate serve`:

```sh
NEO4J_PASSWORD=pick-a-password tools/neo4j/serve.sh --bolt-identity Neo4j/5.26.0
cypher-shell -a bolt://localhost:7687 -u neo4j -p pick-a-password \
  "MATCH (n:Notice)-[:NAMED]->(u:Utility) RETURN count(u) AS named"
```

It prints `named` `10`. The flag changes only the name in the handshake, not what the server supports. Use it for cypher-shell and leave it off otherwise.

## Load the store into Neo4j

`relate push` copies the store into a Neo4j over its HTTP Query API, and `relate pull` copies it back. `tools/neo4j/push.sh` does both and runs the page's statement on what came back.

1. A Neo4j to load into. This is the one we used (Docker, the image's default ports, 2 GB heap; on colima we gave the VM 6 GB):

   ```sh
   docker run -d --name first-call-neo4j -p 7474:7474 -p 7687:7687 \
     -e NEO4J_AUTH=neo4j/pick-a-password \
     -e NEO4J_server_memory_heap_initial__size=2G -e NEO4J_server_memory_heap_max__size=2G \
     -e NEO4J_server_memory_pagecache_size=1G neo4j:2026.10.2
   ```

2. An env file outside the repo with the Neo4j's Query API address and credentials:

   ```sh
   NEO4J_URI=http://127.0.0.1:7474
   NEO4J_USERNAME=neo4j
   NEO4J_PASSWORD=pick-a-password
   NEO4J_DATABASE=neo4j
   ```

3. Run it:

   ```sh
   tools/neo4j/push.sh ~/neo4j-local.env
   ```

It does four things:

- Runs `tools/neo4j/constraints.cypher` on the Neo4j: a unique constraint for each of the nine labels on the store's own key, and the three fulltext indexes `find_start` uses. Push creates no schema, and it merges a label only on a key, so without these it would skip every row.
- Pushes from a temporary copy of the store with one `--merge-key` per label (`Facility:uin`, `Gauge:site`, `Intake:id`, `Notice:id`, `Outfall:id`, `Permit:npdes_id`, `Reading:id`, `Seg:id`, `Utility:pwsid`). Our run: 31,920 rows in 23 statements. Neo4j then holds 12,874 nodes and 19,046 relationships, the same counts as the store.
- Pulls the whole graph back into a temporary store: 12,874 nodes, 19,046 relationships and the nine constraints. The fulltext indexes don't come back (pull skips them with a warning), and the page's call list doesn't use them.
- Runs `call_list_one` for Asheboro on the pulled store: 77 systems, 1,322,885 people, 10 with an intake on the river. The same answer as the page, after a round trip through Neo4j.

Running it a second time updates the same nodes in place (0 created) instead of adding copies. The committed store is only read; push works on a copy, and everything temporary is removed when the script ends.

## Your own Neo4j in the any-graph page

The any-graph page (`web/anygraph.html`) can read a Neo4j you give it, through `web/remote.js`:

- It copies in. Only the profile's labels and the relationship types it carries (plus the notice's, if the profile has one) come into the tab, in pages of 10,000 rows. The page then runs every tool on that copy in relate-wasm. Past 50 MB it stops and says so, instead of filling the tab. For the NC profile on the store pushed above, that's 8,964 nodes and 9,935 relationships.
- It only reads. A statement with a write keyword is refused before it is sent, and every statement runs in a read transaction. Nothing is written to your database.
- Encrypted addresses only, from a page served over https: `neo4j+s://` or `bolt+s://` (Aura's addresses are `neo4j+s://`). A plain `bolt://` or `neo4j://` address is accepted only for `localhost`, `127.0.0.1` or `[::1]`, and the page then connects over plain `ws://`, which Chrome allows from an https page to this machine.
- The address, user and password stay in the page's memory for the connection and nowhere else: not in the URL, not in browser storage, not in a log. Closing the tab forgets them.
- The Neo4j driver (neo4j-driver 6.3.2, Apache-2.0, in `web/vendor/neo4j-driver/`) loads only when you connect.

To try it with no Neo4j and no account, run Relate's own Bolt server on your machine. From a clone:

```sh
NEO4J_PASSWORD=anything tools/neo4j/serve.sh
```

Without a clone, with the Relate CLI installed (the install line is at the top of this page):

```sh
STORE=https://raw.githubusercontent.com/esbuilds/first-call/0db7edde38ced3ebf9c492fb2ebbb135aab2b774/store/first-call.rl
RELATE_AUTH=neo4j:anything relate serve --database :memory: --load "$STORE" --read-only --bolt 7687 --ws-allow-origin https://esbuilds.github.io
```

Then open the hosted page ([esbuilds.github.io/first-call/anygraph.html](https://esbuilds.github.io/first-call/anygraph.html)), or the local one from a clone (`make demo`, then http://127.0.0.1:8000/anygraph.html). In Load a graph, From Neo4j, enter `bolt://localhost:7687` (or the port you set with `BOLT_PORT`), user `neo4j` and the password you picked, then Copy in. The page copies 8,964 nodes and 9,935 relationships, the list walks to 77 systems, and Supporting records gives 143.

- `relate serve` has no TLS, so for an address without `+s` the page tells the driver not to encrypt, and connects over `ws://`.
- `relate serve` lets a browser page in only from the Origins it is told about, and one `--ws-allow-origin` replaces its own list. `serve.sh` passes the hosted page's Origin (`PAGE_ORIGIN`, `https://esbuilds.github.io` unless you set it), Neo4j Browser and Console, and the local page on port 8000. For a page on another port, add `--ws-allow-origin http://127.0.0.1:<port>` after `serve.sh`. A page it doesn't let in gets "Couldn't reach that address from this page", with the flag and the page's Origin to add.
- Chrome asks once to let the hosted page reach devices on your local network, because the page is on the web and the server is on your machine. Allow it, or Copy in fails with the same line.
- Checked from a stand-in https Origin (`https://first-call.test`, served by Playwright) in headless Chrome with that prompt switched off: `tools/check_anygraph.py` starts `serve.sh` and copies NC in with the Origin let in, and gets the flag line without it. The real hosted page is checked once it's public. Safari and Firefox weren't checked.

`tests/web/remote.test.mjs` checks these rules. With `FIRST_CALL_NEO4J_ENV` set to `push.sh`'s env file, it also checks Asheboro's 77 over Bolt, a refused write, and copy-in then Supporting records in the tab (143); without it, those three are skipped and say why. For a Neo4j not on this machine, such as Aura, add its `neo4j+s://` address to that file as `NEO4J_BOLT_URI`; the tests default to `bolt://127.0.0.1:7687`.

## The page's statements on Neo4j

The page's Cypher is written for Relate. Run unchanged on Neo4j, most of it gives the same rows. The statements that walk the river with `MATCH p = ALL SHORTEST` or `MATCH ANY SHORTEST` don't finish within the timeout: Neo4j 2026.10 plans the shortest-path step from the start before the intake match, and one `WITH` line changes the plan. `tools/neo4j/barrier.mjs` adds that line, `WITH *, 1 AS barrier`, before each such step at run time; the page's statements themselves are not edited. `tests/web/neo4j-barrier.test.mjs` checks that it goes in only there and that all 29 statements still give the same rows on relate-wasm with it.

The last row is the any-graph page's engine (`web/engine.js`). It walks a graph one hop per statement from a short profile, with no shortest-path step, and the same statements run on every engine. Through `web/remote.js` it reads Neo4j directly, and it needs no barrier line.

To rerun: `tools/neo4j/push.sh <env file>`, then `node tools/neo4j/parity.mjs <env file>`. It serves the store read-only over Bolt on port 9011 for the Relate column, and rewrites the table below.

<!-- parity:start -->
Run on 2026-12-03 by `tools/neo4j/parity.mjs`: Neo4j/2026.10.2 (heap 2.00GiB), Relate CLI over Bolt with `--read-only`, relate-wasm 1.5.0 in Node as the reference. Statement timeout 60 s on both Bolt targets. Rows are compared after rounding floats to 9 digits.

| Statement | relate-wasm rows | Relate over Bolt | Neo4j as written | Neo4j with the barrier line |
|---|---|---|---|---|
| `call_list_one` | 77 | same | timeout at 60 s | same |
| `call_list_river` | 33 | same | timeout at 60 s | same |
| `call_list_buyers` | 72 | same | differs: list order inside `sellers` in 8 rows | no shortest-path line |
| `rests_on` | 67 | same | differs: list order inside `sellers` in 5 rows | no shortest-path line |
| `call_list_cut` | 61 | same | timeout at 60 s | same |
| `call_list_one_seg` | 77 | same | timeout at 60 s | same |
| `call_list_many` | 77 | same | timeout at 60 s | same |
| `reach_check_row (Raleigh)` | 0 | same | same | same |
| `reach_check_row (Oak Island)` | 1 | same | timeout at 60 s | same |
| `upstream_of (Sanford)` | 527 | same | same | same |
| `upstream_count (Sanford)` | 1 | same | same | same |
| `clock_at` | 10 | same | timeout at 60 s | same |
| `radius_contrast` | 51 | same | same | no shortest-path line |
| `stranded_buyers` | 4 | same | same | no shortest-path line |
| `trace_down` | 1 | same | timeout at 60 s | timeout at 60 s |
| `trace_candidates` | 3 | same | same | no shortest-path line |
| `trace_next` | 1 | same | timeout at 60 s | timeout at 60 s |
| `watch_starts` | 1 | same | same | same |
| `intake_start` | 1 | same | same | no shortest-path line |
| `outfall_picker` | 759 | same | same | no shortest-path line |
| `terminated_permits` | 382 | same | same | no shortest-path line |
| `utility_phones` | 10 | same | same | no shortest-path line |
| `find_start` | 17 | same | differs: fulltext scores, and the order they give | no shortest-path line |
| `notice_named` | 10 | same | same | no shortest-path line |
| `edit.sales` | 434 | same | same | no shortest-path line |
| `edit.brunswick` | 5 | same | same | no shortest-path line |
| `edit.labels` | 9 | same | same | no shortest-path line |
| `sweep_all` | 610 | same | timeout at 60 s | same |
| `call_zones` | 21 | same | timeout at 60 s | same |
| `reach` (the general engine, NC profile) | 77 | same | same | no shortest-path line |

Same rows as relate-wasm, of the 29 statements: Relate over Bolt 29, Neo4j as written 15, Neo4j with the barrier line 24 (a statement with no shortest-path line counts as written). The engine's walk: 77 rows, same on Neo4j.
<!-- parity:end -->

The `call_list_one` and `call_list_one_seg` rows were measured on 2026-12-03, on the text now kept as `call_list_one_before` (the statement shipped until 2026-12-08). The current text, with the intake match started from Intake and the sale filter inline, gives the same rows in relate-wasm but has not been run on Neo4j.

What differs, in plain terms:

- `call_list_buyers` and `rests_on`: the same rows. Each row's `sellers` is a pattern comprehension with no `ORDER BY`, and Neo4j lists a buyer's sellers in a different order than Relate does.
- `find_start`: the same 17 matches. Its fulltext indexes score them differently, so they come back in a different order.
- `trace_down` and `trace_next` still time out with the barrier line. Their shortest-path step has an open far end, `(m:Seg)`, and the barrier doesn't change that plan.
