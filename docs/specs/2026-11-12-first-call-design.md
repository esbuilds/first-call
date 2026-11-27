# First Call: design

Status: draft for Eric's approval. Written 2026-11-12.
Entry for the Relate by Neo4j Hackathon (relate.devpost.com). Deadline Fri Dec 11, 2026, 6:00 PM PST. Judging Dec 12 to 16, winners Dec 17.
Builder: Eric, solo, about 60 to 80 hours with AI coding help, using separate builder sessions that work from this document.

Labels used below: **[Eric]** means Eric decided it. **[Claude's call]** means a default chosen here that Eric can override. Everything unlabeled is a verified fact or a requirement from the rules.

---

## 1. What it is

**Pitch:** Who to phone when something goes into the river: every water utility below a spill, in arrival order, including the towns that buy their water and never appear on a river map.

**The moment it's for.** A state duty officer or a utility operator learns a plant upstream just discharged something bad. They need to know who to call, in what order, and how long each has. Today North Carolina does this by hand. On July 22, 2026, NC DEQ announced that the City of Asheboro's wastewater plant measured 2,010 ppb of 1,4-dioxane (a likely carcinogen), set against DEQ's safe level for the discharge of 22 ppb monthly average, and said it had notified downstream utilities; the notice names ten.

**What First Call does with that event.** It starts at the outfall, walks the real river network downstream to every drinking-water intake below it, then leaves the river and follows the pipe: which utilities buy water from those intakes, up to three sales deep. Each row has river km, hours at mean annual flow, and people served. The river walk alone reproduces the state's ten names exactly. The sales chain adds 67 more systems and about 516,000 more people that no river map can find.

**Demo line:** "The notice names ten. With water sales, the graph finds 77."

**Why this wins (the reasoning behind every choice below).**
- The sponsor's tech produces the result. The answer is one path that changes medium, from river to pipe. A radius search, the USGS NLDI service, and EPA's map tools cannot produce it (NLDI stops at the water's edge, and EPA's drinking-water map hides intake locations).
- Real event, dated, with an official number the graph beats, and the beat is verified.
- It ends with something done: a call sheet a human sends.
- It refuses honestly where the math breaks (tidal water, dam pools).
- The panel is eight Neo4j product and DevRel people. Their past winners (Aura Agent hackathon, June 2026) were domain tools where the graph drives the answer, with a multi-hop query and a number on screen.

**Story specific, product broad [Eric].** The story is Asheboro. The product works for any permitted outfall or dropped pin in North Carolina's surface-water network, which covers every river-fed tap in the state.

## 2. Goals, non-goals, anti-goals

**Goals**
1. A judge clones the repo, runs one command (or clicks one link), and sees the Asheboro answer with no keys, no downloads, and the network off.
2. Any NC outfall or dropped pin on a stream returns the ordered call list with the same quality.
3. The hero query is a single Cypher path pattern visible in the UI and the video.
4. An agent turns the result into a cited call sheet and handles follow-up questions, answering only from graph paths it can show.
5. The repo meets every submission rule (section 9).

**Non-goals (v1)**
- Anywhere outside North Carolina. A second basin (Ohio River for East Palestine) is a stretch goal only if everything else is done by Dec 4. [Claude's call]
- Typing an arbitrary street address. The entry points are outfalls, the Asheboro button, and a dropped pin. [Claude's call]
- Concentrations at the tap, health guidance, or "is my water safe." The graph holds permits, paths, and who buys from whom. The agent says so when asked.
- Sending notices. The agent drafts. A human sends.

**Anti-goals (would make this a failure even if it works)**
- Any number on screen that isn't computed from the shipped store or quoted from a dated public source.
- Calling a facility "the source" of contamination. First Call answers "who is downstream of this outfall," never "who caused this."
- A demo that depends on live APIs, an API key, or a spinner.
- A free-form chatbot. The agent's job is narrow.
- Anything that reads as a proof of concept: half-built sections, placeholder data, "coming soon."

## 3. Verified facts the build relies on

All from the one-hour spike in `spike/firstcall/RESULT.md` (2026-11-12), checked against live sources unless noted.

| Fact | Value | Source |
|---|---|---|
| Asheboro WWTP permit | NC0026123; NLDI npdes feature NC0026123001 on comid 8869804 (Hasketts Creek) | ECHO, NLDI |
| Spike | 2,010 ppb 1,4-dioxane on July 10, 2026; DEQ's safe level for the discharge 22 ppb monthly average | NC DEQ release, Jul 22 2026 (verified) |
| Notice names (10) | Bladen Bluffs Water System, Brunswick County, Cape Fear Public Utility Authority, City of Dunn, Fayetteville PWC, Harnett Regional Water, International Paper Co., Pender County, Pilgrim's Pride Water System, City of Sanford | same release (verified) |
| River walk result | the same 10 and no others; 806,849 people served (SDWIS) | spike |
| Plus permanent buyers up to 3 deep | 77 systems, 1,322,885 people | spike |
| Conservative variant (direct buyers whose only permanent sellers are river systems) | 47 systems, 1,069,372 people | spike |
| If emergency links are followed (wrong, shown only to explain the filter) | 114 systems, 2,319,049 people | spike |
| SELLER_PWSID fill, NC | 100% of 599 buying systems; 864 seller-to-buyer edges among active CWS; 452 permanent / 424 emergency / 3 seasonal (of 879) | SDWA bulk 2026Q3 |
| Travel time | NHDPlus V2.1 VA_MA / TOTMA available; Sanford 149.3 km, ~110 h; Fayetteville 230.6 km, ~157 h | Esri-hosted NHDPlus V2.1 |
| Clock refusals | Tidal flag from km 329.7; Kings Bluff intake (Brunswick, CFPUA, Pender) at km 357.4 and International Paper at 368.4 get no time; Bladen Bluffs (below Huske Lock and Dam) gets a warning | spike |
| Relate | v1.0.1 works via CLI, Python, Bolt, HTTP Query API, MCP stdio (read_cypher, write_cypher, get_schema), WASM in Node (bytes passed to initSync). ~200k nodes load in ~3 s. Native Node binding is broken. | `RESEARCH.md` spike |

**Wording rule:** say "the notice names ten," not "the state only called ten." The release says "including," so DEQ may have called others.

**People-count caveat:** 516,000 is "people served by systems that buy from a river system," not "people drinking Cape Fear water." Some buyers have their own intakes or several sellers. The UI shows the conservative 47 / 1,069,372 alongside, or explains the difference in one line. [Claude's call: show both, hero number 77 with a footnote]

## 4. Data

Build everything offline from bulk files into one committed store. No API calls at runtime. [Claude's call, from the judge red-team]

| Layer | Source | Join key | Notes |
|---|---|---|---|
| River network topology, length, velocity, travel time, tidal flag | NHDPlus V2.1, Esri-hosted flowlines layer 2 (one source for everything) | COMID, FromNode/ToNode | [Claude's call] Topology from FromNode/ToNode, never Hydroseq (rounded in this copy). Length from LENGTHKM, hours from TOTMA (VA_MA as the cross-check), tidal from Tidal. This is the same source the spike's 110 h and 157 h figures came from, so voiceover numbers stay consistent. ENHD is not needed; use it only if FromNode/ToNode turns out incomplete for a basin. Include divergences. |
| Outfall to river | ECHO `NPDES_CATCHMENTS.csv` (in `npdes_attains_downloads.zip`) | NPDES_ID to COMID | National, replaces NLDI snapping at build time. |
| Permits, facility names, types | ECHO ICIS-NPDES bulk | NPDES_ID, FRS ID | Filter out stormwater and construction general permits for the default view. |
| Surface intakes | NC DEQ public intake layer (185 intakes, has PWSID and lat/lon); sample in `power/data-samples/nc_surface_intakes.geojson` | PWSID, snap to COMID | Snap each intake to its own comid with a tight tolerance (~0.3 km); a 3 km tolerance pulled in a false positive (Ramseur, Sandy Creek Reservoir). Hand-review the ten Asheboro intakes. Brunswick, CFPUA, Pender share Kings Bluff. |
| Utilities, population, sales chain | SDWA bulk (`SDWA_PUB_WATER_SYSTEMS.csv`, `SDWA_FACILITIES.csv`) | PWSID, SELLER_PWSID | Filter buyers to `PWS_ACTIVITY_CODE = A`. Store availability (P/E/S) on the edge; default query follows only P. Sales cycles exist (Dunn and Harnett sell to each other); traversal needs a visited set. Lower Cape Fear WSA is not a system in SDWIS; the intake layer covers it. Sanford to Pittsboro is not in SDWIS. |
| Map geometry | NHDPlus flowline geometry for the network, NC outline | COMID | Simplify geometry so the page stays small. |

Spike scripts and cached data to reuse: `spike/firstcall/` (fetch_sdwa_nc.py range-reads the 558 MB SDWA zip in seconds; walk.py; `data/`), `power/data-samples/`, `spike/alibi/data/` (1.4 GB, includes NPDES and DMR pulls).

Population: use SDWIS population and say so. (EPA service-area layer gives different numbers, e.g. CFPUA 181,242 vs SDWIS 212,227. Pick one source per screen.) [Claude's call: SDWIS]

## 5. Graph model

[Claude's call; the builder may refine names.]

```
(:Facility {frs_id, name})-[:HOLDS]->(:Permit {npdes_id, name, type, major, stormwater})
(:Permit)-[:HAS_OUTFALL]->(:Outfall {id})-[:DISCHARGES_TO]->(:Seg)
(:Seg {id, name, river_km_to_mouth})-[:FLOWS_TO {km, hours, tidal, pool, velocity_missing}]->(:Seg)
(:Intake {id, name, lat, lon})-[:DRAWS_FROM]->(:Seg)
(:Utility {pwsid, name, population, active})-[:OPERATES]->(:Intake)
(:Utility)-[:BUYS_FROM {availability}]->(:Utility)        // availability in {P, E, S}
(:Run {id, started_at, source, query, result_summary})     // saved agent runs, see section 7
```

- **Segments:** merge NHDPlus reach chains into segments that break only at confluences, outfalls, intakes, dams, and the tidal line. This keeps paths short (Relate caps unbounded walks at 32 hops; explicit bounds work up to 2000; WASM has a tight stack per the judge research, so fewer hops is safer) and makes the map draw faster.
- Edge properties carry the reasons for refusals (`tidal`, `pool`), so the agent's refusal comes from data, not from prompt text.
- Store size target: the Cape Fear basin is about 20k to 30k nodes; all of NC about 150k to 180k (estimates). Both fit in a browser.

## 6. The hero query

The query the UI runs and shows on screen. Sketch, to be adapted to Relate's Cypher and tested:

```
MATCH (o:Outfall {id: $outfall})-[:DISCHARGES_TO]->(s0:Seg)
MATCH p = (s0) ((a:Seg)-[f:FLOWS_TO]->(b:Seg)){0,200} (s:Seg)<-[:DRAWS_FROM]-(i:Intake)<-[:OPERATES]-(u:Utility)
OPTIONAL MATCH chain = (buyer:Utility)-[:BUYS_FROM {availability: 'P'}]->{1,3}(u)
RETURN u, i, buyer, length(chain) AS sales_deep,
       reduce(km = 0.0, r IN relationships(p) | km + r.km) AS river_km,
       reduce(h = 0.0, r IN relationships(p) | h + r.hours) AS hours,
       any(r IN relationships(p) WHERE r.tidal) AS clock_refused,
       any(r IN relationships(p) WHERE r.pool) AS clock_warning
ORDER BY river_km, sales_deep
```

**Clock rules [Claude's call]:**
- **Tidal** anywhere on the path: "no estimate," with the reason ("tidal reach from km 329.7"). No number shown. Applies to Kings Bluff (Brunswick, CFPUA, Pender) and International Paper.
- **Lock-and-dam pool** on the path (Huske at km 267.6, Lock and Dam 2 at km 303.4): show the hours with a warning, "at least N hours; lock pools slow the river and NHDPlus velocity ignores them." Applies to Bladen Bluffs. Pools are a warning, not a refusal, because the number is a usable lower bound.
- **Small upstream lake reaches with no velocity** (Cox Lake, Randolph Mill Lake, an unnamed pond, 4.9 km total, all above every intake): skip them in the sum and note "slight underestimate" in the footnote, not per row.
- **Population not reported** (Bladen Bluffs reports 0 in SDWIS): show "not reported," never "0 people." The system still counts as one of the ten.

Rules for the result:
- A buyer reachable through several sellers is listed once, under the nearest (first-reached) seller.
- Inactive buyers excluded; emergency and seasonal links excluded by default, with a toggle that shows how the list balloons (114) and why that's wrong.
- `clock_refused` rows show "no estimate" and the reason, never a number.
- Hours are labeled "at mean annual flow." Summer low flow is slower; say so in one line.

**Opening contrast [Claude's call]:** before the river lights up, show what a radius search returns, so the competing method fails on screen. Definition: draw a 50-mile circle around the Asheboro outfall. Show (a) how many NC surface intakes fall inside it, (b) how many of those are actually downstream of the outfall, and (c) how many of the ten notice systems it contains. Then the river walk shows all ten, in order, the farthest 368 river km away. Compute all three numbers from the shipped store at build time; do not hardcode them. The idea comes from earlier research (a 25-mile circle around Wilmington held 1,111 permits, only a handful upstream), but no code or numbers from that work are reused, so it needs no disclosure beyond listing the spikes as prior research.

## 7. The agent

Narrow job: dispatcher that cites or declines. [Claude's call on this section, except "how it runs," which Eric decided.]

**How it runs: both surfaces [Eric].** The browser app works fully without the agent. The agent is available two ways, sharing one tool definition and one system prompt so they behave the same:
1. **MCP:** Relate's own MCP server (`relate serve` or the stdio MCP entry) pointed at the shipped store, plus the tools below, with a ready-made config for Claude Desktop and Claude Code committed to the repo. Needs the judge's own Claude client and network. Shows off Relate's MCP support.
2. **In-page "Ask" panel:** the judge pastes their own API key; the page calls the model provider directly from the browser and runs the same tools against the in-browser store. The key lives only in memory for that tab: never stored, logged, or sent anywhere except the provider. Network is needed only for the model call. Default provider Anthropic (browser calls need the `anthropic-dangerous-direct-browser-access` header); model choice is the builder's, documented in the README. [Claude's call on provider]
The offline, no-key promise in Goal 1 applies to the map app. The README says plainly that the agent needs a key or a Claude client plus network, and shows the agent in the video for judges who skip it.

**Build order inside the agent work:** shared tool layer and prompt first, then the MCP config (cheaper), then the in-page panel. If time runs short, the in-page panel is the cut, not the MCP path. [Claude's call]

**Tools (read-only by default):**
- `find_start(text)`: resolve "the Asheboro plant", a permit ID, a town name, or a facility name to an Outfall or Seg using a full-text index (and a vector index on facility and place text if it earns its place).
- `downstream_call_list(start_id, include_emergency=false)`: runs the hero query, returns rows with the path for each.
- `explain_path(utility_pwsid, start_id)`: returns the breadcrumb (stream names, km, the seller hop).
- `what_if_intake_closed(pwsid)`: stretch. Which buyers of this utility have another permanent seller. Runs on a copy, never edits the shipped store.

**Behaviors:**
1. Call sheet. One entry per utility in arrival order, each with a breadcrumb ("Hasketts Creek, Deep River, Cape Fear River, Harnett Regional intake, sold to Holly Springs"), people served, hours or "no estimate, tidal," and a drafted notice the human edits and sends.
2. Graph says no. "Will it reach Raleigh?" returns "No path. Raleigh's supply is in the Neuse basin." The refusal is a query result, shown with the query.
3. Honest limits. "Is my water safe?" returns that the graph holds paths, permits, and sales, not tap concentrations, and points to what it can show.
4. Saved runs. Each agent run writes a `Run` node (inputs, query, summary) so judges can inspect what the agent did in the store. This is the only write and it goes to a separate run store or a clearly separate label. [Claude's call]

**AI use disclosure:** the README describes the agent, the model used in the demo, and that AI coding tools were used to build the project (required by the rules).

## 8. The app

- **Static page, offline.** Relate WASM loads the committed store in the browser tab; no server, no keys. The page has: the Asheboro button (default view), a list of NC outfalls to pick from with search, drop-a-pin on a stream, the map, the ordered call list, the Cypher shown with timing, and the radius contrast. [Claude's call; the WASM-in-browser path must be spiked first, see section 11]
- **Fallback if browser WASM fails the spike:** `relate serve` locally plus the same page talking to the HTTP Query API, started by one command (`make demo` or `./run.sh`). Same UI, still offline, still no keys.
- **Map:** draws the river network, outfall, intakes, and the sales lines from bundled GeoJSON. No online basemap tiles, so it works with the network off. Library is the builder's choice.
- **Visual beats that must work:** the river lighting downstream in order with a km counter; intakes turning on as reached; lines leaving the river to buyer towns; a counter that ends on 77 systems and 1,322,885 people; refused clocks visibly marked.
- **Copy:** plain, no hype. Every number has its source a click away.

## 9. Submission requirements (from the Official Rules, verified Nov 12)

- New project, started on or after Nov 11, 2026. Earlier spike code may be reused only if disclosed in the submission; only contest-period work is judged. Simplest path: write fresh code in the new repo and list the spikes as prior research. [Claude's call]
- Public GitHub repo, tagged with the topic `relate-hackathon`, public through Dec 17. Open-source license encouraged: MIT. [Claude's call]
- Persistent Relate store committed to the repo (a file or directory judges can inspect).
- README: what it does and why, setup a judge can follow with no questions, how Relate is used, data sources and licenses, AI use, tested OS/date, a "clean machine, network off" check.
- Demo video 1 to 2 minutes, public.
- Devpost description: use case, what connects to what.
- Five criteria, weighted equally: Creativity, Usefulness, Completeness, Clarity, Effective use of connected context (graph, retrieval, and agent features).
- Git commits as `esbuilds` only after Eric confirms; no Claude co-author trailer on Eric's repos. [Eric, standing preference]

## 10. Demo video (target 1:50)

| Time | Screen | Voice |
|---|---|---|
| 0:00 | DEQ release, July 22, 2026: 2,010 ppb, DEQ's safe level for the discharge 22 ppb monthly average, ten utilities highlighted | "In July, this plant measured 2,010 parts per billion of a likely carcinogen in its discharge. DEQ's safe level for that discharge is 22, as a monthly average. The notice names ten water systems." |
| 0:12 | Radius search around Asheboro, mostly noise, misses the real list | "Every tool draws a circle. Water doesn't flow in circles." |
| 0:22 | Click the outfall. River lights downstream through confluences; intakes turn on in order with km and hours | "First Call walks the river. Same ten systems, in arrival order, with how long each has." |
| 0:40 | Lines leave the river to the towns that buy that water; counter climbs to 77 systems, 1.3 million people | "Then it follows the pipe. Sixty-seven more systems buy this water and never appear on a river map." |
| 0:58 | The Cypher, one pattern, query time in ms | "One path in Relate: river, intake, utility, buyer." |
| 1:08 | Kings Bluff row shows "no estimate, tidal" | "Where the math stops holding, it says so." |
| 1:15 | Address bar and wifi-off icon | "This is a browser tab. The database is one file, running offline." |
| 1:23 | Agent (in-page Ask panel, or Claude Desktop via MCP): call sheet with breadcrumbs; "will it reach Raleigh?" returns "no path" with the query | "The agent drafts the calls and only answers from paths it can show. It runs in the page or in Claude through Relate's MCP server." |
| 1:45 | Repo URL, title | "First Call. Built on Relate." |

Numbers in the voiceover must match the shipped store on recording day.

## 11. Build order and first spikes

**First, before committing to the UI plan (about 3 hours total):**
1. Browser WASM spike: load a Cape Fear store in Relate WASM in a real browser page, run the hero query with the quantified path pattern, measure time and check the depth limit with merged segments. Pass: under 1 second, correct ten rows. Fail: use the `relate serve` fallback.
2. Segment merge check: confirm merged segments keep the Asheboro result identical (10 systems, same order, same km within 1%).

**Then, suggested milestones [Claude's call; dates assume the Nov 12 start]:**
- By Nov 20: data pipeline builds the Cape Fear store reproducibly from bulk files with one script; hero query returns the verified numbers.
- By Nov 27: static page with map, Asheboro button, ordered list, radius contrast, Cypher panel.
- By Dec 3: all of NC; outfall picker; drop-a-pin; shared agent tool layer, Claude Desktop/MCP config, saved runs.
- By Dec 6: in-page Ask panel with bring-your-own key (first cut if behind).
- By Dec 7: README, clean-machine test with network off, disclosure text.
- By Dec 9: video recorded, Devpost draft complete. Dec 10 to 11 buffer only.

The builder's other commitments overlap this window, so scope cuts come from the non-goals list, never from the README or the clean-machine test.

## 12. Left to the builder

- Frontend framework and map library, as long as it runs offline from static files.
- Exact segment-merge algorithm.
- Store layout (single file vs directory), as long as it is committed and inspectable.
- Agent tool names and schemas, within section 7's behaviors.
- Visual design, within "plain, no hype, numbers sourced."

## 13. Risks

| Risk | Mitigation |
|---|---|
| Browser WASM can't run the walk (stack, perf, OPFS) | Spike first; `relate serve` fallback keeps everything else |
| Intake snapping errors | Tight tolerance, hand-review the ten, membership test per intake comid |
| Sales-chain data wrong for a few utilities | Spot checks looked right but weren't confirmed against an outside source; confirm 3 against utility pages before recording |
| Judges ask "isn't this just SQL with a recursive CTE?" | Say plainly in the README that SQL can do it with two recursions and seven joins; the graph's case is that the deliverable is the path across two networks and the what-if edit |
| People number misread | Footnote and conservative figure, as in section 3 |
| Side-project IP terms | Eric confirms side-project IP terms before the repo goes public |
