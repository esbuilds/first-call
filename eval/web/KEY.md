# Answer key: two agents, same question

Written by `.venv/bin/python -m tools.web_key` from `store/first-call.rl`; do not edit by hand. Each answer is its Cypher's result on that store. `tests/web/web_key.test.mjs` reruns all 25 in relate-wasm 1.1.0 and `--cli` reruns them in the relate CLI; both must match.

Store SHA-256 `f36ac6e1623958604928499a4b4e47020fd3393eed097c6f9c183696a540fa4d`. Page graph SHA-256 `8d1bdb93ee16369b1aa90bc83c5e74faf395ae402cfc2154c83a6585486eaf49`.

## Rules given to both agents

- A water system is a public water system in SDWIS. Name each system by its PWSID or by its SDWIS name as SDWIS writes it (letter case and punctuation do not matter, and 'SANFORD, CITY OF' may be written 'City of Sanford'). A generic county or town name, such as 'Harnett County' or 'Sanford', is not credited.
- Downstream means along the river network from the outfall's reach to the intake's reach, Cape Fear basin only.
- Sales follow permanent purchase connections only, never emergency ones, up to three sales deep. A buyer, and every system a sale passes through, must be an active system.
- Permitted outfalls means NPDES outfalls in the Cape Fear basin other than stormwater permits.
- A storm box takes every major outfall whose latitude and longitude are inside it, edges included.
- People served is the sum of SDWIS population served over distinct systems. It counts people as each system reports them, so it is not a count of unique residents.

## Run settings, the same for both agents

- Model `claude-sonnet-5-5`, effort `medium`, max_tokens 16,000, at most 15 turns per question, 3 runs, temperature at the API default (current models reject a set value), no server-side fallback.
- Page cap: a read_cypher result is cut at 8,000 characters, keeping whole rows and saying how many rows and characters were dropped. A web page the web agent fetches directly is cut by web_fetch's max_content_tokens of 2,000 (about 8,000 characters of page text). A page it fetches from its own code is not cut: the code can read the whole document and the model reads only what the code prints (the 11-30 v5 slice fetched a 1.6 million and a 12.8 million character PDF this way). Both agents are told about their cap.
- Prompt caching on for both: tools and system prompt behind one breakpoint, the conversation behind the top-level automatic breakpoint.
- Graph agent: read_cypher (no unbounded paths, 10 s per statement) and eval/web/schema.md. Web agent: web search and web fetch. Shared prompt: eval/web/prompt.md.
- Code: the web agent's search and fetch tools (web_search_20260209, web_fetch_20260209) can run code that filters results, and reads whole documents, before the model sees them (the API's dynamic filtering, on by default and kept on). The graph agent has no code tool.
- Timeout hint: when a read_cypher statement runs past 10 s, the graph agent gets "Query timed out after 10 s. To check reachability, use ANY SHORTEST with an upper bound." It names no query or answer. It was added after the 11-30 v5 slice, where the graph agent's Q3 river walks without ANY SHORTEST timed out twice and its fallback 40-segment walk found 3 of the 10 river systems (recall 0.62). Before, the error said only that the query timed out.
- Published transcripts keep each fetched web document's URL, length and SHA-256, not its text, and cut each web code output (stdout, stderr) longer than 300 characters to its first 300 plus its length and SHA-256: that code reads only fetched third-party pages and search results. Graph query results are never cut in transcripts. The untrimmed transcripts are kept out of git and zipped to the owner's backup; untrimmed-manifest.json in each run folder holds their SHA-256s. Untrimmed transcripts are available on request and can be verified against those manifests.

## Scoring

- List: a set of systems, scored for precision and recall per run, two ways, both published, lenient first.
  - Lenient: a PWSID, an SDWIS name, or a common name from eval/web/aliases.json (frozen before the full run). A name that fits several SDWIS systems is credited as one of them if any is on the answer list, else it counts as one wrong system. A name that fits no SDWIS system is not credited. The 28 ambiguous aliases were drafted by the build agent and not hand-reviewed before stamping.
  - Strict: a PWSID or an SDWIS name only, the rule both agents are given.
- Count: exact match or not, with the absolute error published.
- Yes/no: exact match.
- "unknown" (the prompt's answer when the tools don't settle it) and no answer both score as a miss.

The two 2026-11-30 slices (questions 1, 3 and 19; eval/web/slice-2026-11-30/ before v5 and eval/web/slice-2026-11-30b/ on v5) were pipeline tests run before these files were stamped. They are not on the board.

Tiers: E, web search should tie; M, web search has to piece it together; H, web search should struggle. The result is agreement with these committed answers. It measures how reliable each agent is against the store, not whether the store matches the world.

Starting points: `$asheboro` = NC0026123001, `$osborne` = NC0047384001, `$northside` = NC0023965001, `$oak_island` = NC0410020, `$sanford` = NC0353010, `$fayetteville` = NC0326010.

## 1. (E, list) Which water systems have a drinking-water intake downstream of the Asheboro wastewater plant?

**Answer:** 10 systems: NC0326010 FAYETTEVILLE PUBLIC WORKS COMM, NC0343010 DUNN, CITY OF, NC0343045 HARNETT REGIONAL WATER, NC0353010 SANFORD, CITY OF, NC0353130 PILGRIM'S PRIDE WATER SYSTEM, NC0410045 BRUNSWICK COUNTY WATER SYSTEM, NC0424820 GLOBAL CELLULOSE FIBER-RIEGELWOOD, NC0465010 CFPUA-WILMINGTON, NC5009012 BLADEN BLUFFS WATER SYSTEM, NC7071011 PENDER COUNTY UTILITIES

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN DISTINCT u.pwsid AS pwsid ORDER BY pwsid
```

## 2. (E, yesno) Does Sanford have a drinking-water intake downstream of the Asheboro wastewater plant?

**Answer:** yes

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT u.pwsid) AS river
RETURN $sanford IN river AS answer
```

## 3. (M, list) Which water systems are on the call list for a release at the Asheboro wastewater plant? The call list is every system with an intake downstream of it, plus every system that buys water from one of those, up to three sales deep.

**Answer:** 77 systems: NC0309527 SMITHFIELD FRESH MEATS CORP - TAR HEEL, NC0319025 GOLDSTON-GULF SANITARY DIST, NC0319050 CHATHAM CO-SW CHATHAM, NC0326010 FAYETTEVILLE PUBLIC WORKS COMM, NC0326020 SPRING LAKE, TOWN OF, NC0326030 STEDMAN, TOWN OF, NC0326035 FALCON WATER SYSTEM, NC0326045 LINDEN, TOWN OF, NC0326050 GODWIN, TOWN OF, NC0326118 BLAWELL S/D, NC0326210 OVERHILLS WATER COMPANY, NC0326280 EASTGATE SD FAYETTEVILLE PWC, NC0326286 BRETTONWOOD HILLS S/D, NC0326300 KELLY HILL S/D, NC0326365 WOODLAND RUN MH S/D, NC0326367 TANGLEWOOD SOUTH MHPFAYETTEVILLE PWC, NC0326375 RAIN TREE II FAYETTEVILLE PWC, NC0343010 DUNN, CITY OF, NC0343015 ANGIER, TOWN OF, NC0343020 COATS, TOWN OF, NC0343025 LILLINGTON WATER SYSTEM, NC0343045 HARNETT REGIONAL WATER, NC0347030 HOKE CO REGIONAL--ROCKFISH, NC0351010 SMITHFIELD, TOWN OF, NC0351020 CLAYTON, TOWN OF, NC0351025 BENSON, TOWN OF, NC0351035 FOUR OAKS, TOWN OF, NC0351070 JOHNSTON CO-WEST, NC0351160 WHITE OAK PLANTATION, NC0351166 WILLOWBROOK DEVELOPMENT, NC0351177 NEUSE COLONY S/D SECTION B, NC0351185 SOUTHGATE S/D, NC0351192 CREEKSIDE PLACE S/D, NC0351193 SOUTH PLANTATION S/D, NC0351195 FLOWERS PLANTATION, NC0353010 SANFORD, CITY OF, NC0353015 BROADWAY, TOWN OF, NC0353101 CAROLINA TRACE WATER SYSTEM, NC0353130 PILGRIM'S PRIDE WATER SYSTEM, NC0363045 MOORE CO PUBLIC UTIL-VASS, NC0363103 MOORE CO PUBLIC UTIL-HYLAND SD, NC0363108 MOORE CO PUBLIC UTIL-PINEHURST, NC0363114 WOODLAKE WATER & SEWER INC, NC0363138 SKYLINE ESTATES MH S/D, NC0392050 HOLLY SPRINGS, TOWN OF, NC0392055 FUQUAY-VARINA, TOWN OF, NC0392093 PEAR MEADOWS S/D, NC0410020 OAK ISLAND, TOWN OF, NC0410035 OCEAN ISLE BEACH, TOWN OF, NC0410045 BRUNSWICK COUNTY WATER SYSTEM, NC0410060 HOLDEN BEACH, TOWN OF, NC0410130 THE VILLAGE OF BALD HEAD ISLAND, NC0410140 OCEAN AIRE ESTATES, NC0424820 GLOBAL CELLULOSE FIBER-RIEGELWOOD, NC0465010 CFPUA-WILMINGTON, NC0465020 CFPUA - WRIGHTSVILLE BEACH, NC4019010 CHATHAM CO-ASBURY, NC4051002 WINSTON PLANTATION, NC4051007 SMITHFIELD SOUTH WATER DIST, NC4051012 WINSTON POINTE S/D, NC4051019 TOWN OF CLAYTON - NORTH, NC4092139 GRAYSTONE S/D, NC4392156 SUN RIDGE FARM S/D, NC5009012 BLADEN BLUFFS WATER SYSTEM, NC5026018 BROOKWOOD SOUTH/FAYETTEVILLE PWC, NC5026019 OLD NORTH UTILITIES SERVICES/FT BRAGG, NC5026027 EASTOVER SANITARY DISTRICT, NC5043001 FORT BRAGG LINDEN OAKS, NC5043002 LILLINGTON WATER SYSTEM-RIVERBLUFF, NC5043003 LILLINGTON WATER SYSTEM - VANDERCROFT, NC5063011 EAST MOORE WATER DISTRICT, NC5063021 MOORE CO PUBLIC UTILITIES - HIGHFALLS, NC5063024 MOORE CO PUBLIC UTIL-HIDDEN LAKES S/D, NC5082022 SAMPSON CO WTR DIST II - PLAINVIEW, NC7065007 PORT OF WILMINGTON, NC7065070 WILMINGTON CLINIC WATER SYSTEM, NC7071011 PENDER COUNTY UTILITIES

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
RETURN DISTINCT b.pwsid AS pwsid ORDER BY pwsid
```

## 4. (M, count) The Asheboro call list is every water system with a drinking-water intake downstream of the Asheboro wastewater plant, plus every system that buys water from one of those, up to three sales deep. How many people are served by the systems on the Asheboro call list, counting each system once?

**Answer:** 1,322,885

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH DISTINCT b
RETURN sum(coalesce(b.population, 0)) AS answer
```

## 5. (H, list) The Asheboro call list is every water system with a drinking-water intake downstream of the Asheboro wastewater plant, plus every system that buys water from one of those, up to three sales deep. Which systems are on it only because they buy water, with no intake downstream of the plant themselves?

**Answer:** 67 systems: NC0309527 SMITHFIELD FRESH MEATS CORP - TAR HEEL, NC0319025 GOLDSTON-GULF SANITARY DIST, NC0319050 CHATHAM CO-SW CHATHAM, NC0326020 SPRING LAKE, TOWN OF, NC0326030 STEDMAN, TOWN OF, NC0326035 FALCON WATER SYSTEM, NC0326045 LINDEN, TOWN OF, NC0326050 GODWIN, TOWN OF, NC0326118 BLAWELL S/D, NC0326210 OVERHILLS WATER COMPANY, NC0326280 EASTGATE SD FAYETTEVILLE PWC, NC0326286 BRETTONWOOD HILLS S/D, NC0326300 KELLY HILL S/D, NC0326365 WOODLAND RUN MH S/D, NC0326367 TANGLEWOOD SOUTH MHPFAYETTEVILLE PWC, NC0326375 RAIN TREE II FAYETTEVILLE PWC, NC0343015 ANGIER, TOWN OF, NC0343020 COATS, TOWN OF, NC0343025 LILLINGTON WATER SYSTEM, NC0347030 HOKE CO REGIONAL--ROCKFISH, NC0351010 SMITHFIELD, TOWN OF, NC0351020 CLAYTON, TOWN OF, NC0351025 BENSON, TOWN OF, NC0351035 FOUR OAKS, TOWN OF, NC0351070 JOHNSTON CO-WEST, NC0351160 WHITE OAK PLANTATION, NC0351166 WILLOWBROOK DEVELOPMENT, NC0351177 NEUSE COLONY S/D SECTION B, NC0351185 SOUTHGATE S/D, NC0351192 CREEKSIDE PLACE S/D, NC0351193 SOUTH PLANTATION S/D, NC0351195 FLOWERS PLANTATION, NC0353015 BROADWAY, TOWN OF, NC0353101 CAROLINA TRACE WATER SYSTEM, NC0363045 MOORE CO PUBLIC UTIL-VASS, NC0363103 MOORE CO PUBLIC UTIL-HYLAND SD, NC0363108 MOORE CO PUBLIC UTIL-PINEHURST, NC0363114 WOODLAKE WATER & SEWER INC, NC0363138 SKYLINE ESTATES MH S/D, NC0392050 HOLLY SPRINGS, TOWN OF, NC0392055 FUQUAY-VARINA, TOWN OF, NC0392093 PEAR MEADOWS S/D, NC0410020 OAK ISLAND, TOWN OF, NC0410035 OCEAN ISLE BEACH, TOWN OF, NC0410060 HOLDEN BEACH, TOWN OF, NC0410130 THE VILLAGE OF BALD HEAD ISLAND, NC0410140 OCEAN AIRE ESTATES, NC0465020 CFPUA - WRIGHTSVILLE BEACH, NC4019010 CHATHAM CO-ASBURY, NC4051002 WINSTON PLANTATION, NC4051007 SMITHFIELD SOUTH WATER DIST, NC4051012 WINSTON POINTE S/D, NC4051019 TOWN OF CLAYTON - NORTH, NC4092139 GRAYSTONE S/D, NC4392156 SUN RIDGE FARM S/D, NC5026018 BROOKWOOD SOUTH/FAYETTEVILLE PWC, NC5026019 OLD NORTH UTILITIES SERVICES/FT BRAGG, NC5026027 EASTOVER SANITARY DISTRICT, NC5043001 FORT BRAGG LINDEN OAKS, NC5043002 LILLINGTON WATER SYSTEM-RIVERBLUFF, NC5043003 LILLINGTON WATER SYSTEM - VANDERCROFT, NC5063011 EAST MOORE WATER DISTRICT, NC5063021 MOORE CO PUBLIC UTILITIES - HIGHFALLS, NC5063024 MOORE CO PUBLIC UTIL-HIDDEN LAKES S/D, NC5082022 SAMPSON CO WTR DIST II - PLAINVIEW, NC7065007 PORT OF WILMINGTON, NC7065070 WILMINGTON CLINIC WATER SYSTEM

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT u) AS roots, collect(DISTINCT u.pwsid) AS river
UNWIND roots AS u
MATCH chain = (u)<-[:BUYS_FROM]-{1,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
  AND NOT b.pwsid IN river
RETURN DISTINCT b.pwsid AS pwsid ORDER BY pwsid
```

## 6. (H, list) The Asheboro call list is every water system with a drinking-water intake downstream of the Asheboro wastewater plant, plus every system that buys water from one of those, up to three sales deep. Of the systems on it only because they buy water (no intake downstream of the plant themselves), which ones reach it only at the third sale, with no shorter chain of sales?

**Answer:** 2 systems: NC0351177 NEUSE COLONY S/D SECTION B, NC5063021 MOORE CO PUBLIC UTILITIES - HIGHFALLS

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT u) AS roots, collect(DISTINCT u.pwsid) AS river
UNWIND roots AS u
MATCH chain = (u)<-[:BUYS_FROM]-{1,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
  AND NOT b.pwsid IN river
WITH b, min(size(relationships(chain))) AS depth
WHERE depth = 3
RETURN b.pwsid AS pwsid ORDER BY pwsid
```

## 7. (M, yesno) The Asheboro call list is every water system with a drinking-water intake downstream of the Asheboro wastewater plant, plus every system that buys water from one of those, up to three sales deep. Is Oak Island on it because it buys water, directly or through up to three sales, from a system with an intake downstream of the plant?

**Answer:** yes

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u
MATCH chain = (u)<-[:BUYS_FROM]-{1,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH collect(DISTINCT b.pwsid) AS buyers
RETURN $oak_island IN buyers AS answer
```

## 8. (M, list) Which systems does Oak Island buy water from, directly or up to three sales back?

**Answer:** 1 systems: NC0410045 BRUNSWICK COUNTY WATER SYSTEM

```cypher
MATCH chain = (:Utility {pwsid: $oak_island})-[:BUYS_FROM]->{1,3}(x:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(n IN nodes(chain)[1..-1] WHERE n.active)
  AND x.pwsid <> $oak_island
RETURN DISTINCT x.pwsid AS pwsid ORDER BY pwsid
```

## 9. (M, count) How many systems buy water from Sanford, directly or through up to three sales?

**Answer:** 6

```cypher
MATCH (u:Utility {pwsid: $sanford})
MATCH chain = (u)<-[:BUYS_FROM]-{1,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
  AND b.pwsid <> $sanford
RETURN count(DISTINCT b) AS answer
```

## 10. (H, yesno) Does Oak Island buy water from Sanford, or Sanford from Oak Island, directly or through up to three sales?

**Answer:** no

```cypher
MATCH (a:Utility) WHERE a.pwsid IN [$oak_island, $sanford]
MATCH chain = (a)-[:BUYS_FROM]->{1,3}(b:Utility)
WHERE b.pwsid IN [$oak_island, $sanford] AND b.pwsid <> a.pwsid
  AND all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND a.active
RETURN count(chain) > 0 AS answer
```

## 11. (H, count) How many permitted outfalls are upstream of the intakes Oak Island's water comes from, counting the intakes of the systems it buys from, up to three sales back?

**Answer:** 609

```cypher
MATCH chain = (:Utility {pwsid: $oak_island})-[:BUYS_FROM]->{0,3}(u:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR nodes(chain)[0].active)
MATCH (u)-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN count(DISTINCT o) AS answer
```

## 12. (M, count) How many permitted outfalls are upstream of Sanford's own intake?

**Answer:** 527

```cypher
MATCH (:Utility {pwsid: $sanford})-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN count(DISTINCT o) AS answer
```

## 13. (H, count) How many permitted outfalls are upstream of a Fayetteville Public Works Commission intake but not upstream of Sanford's intake?

**Answer:** 50

```cypher
MATCH (:Utility {pwsid: $fayetteville})-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT o.id) AS fay
MATCH (:Utility {pwsid: $sanford})-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(s:Seg)
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH fay, collect(DISTINCT o.id) AS san
RETURN size([x IN fay WHERE NOT x IN san]) AS answer
```

## 14. (E, yesno) Is there any drinking-water intake downstream of Greensboro's T.Z. Osborne wastewater plant?

**Answer:** yes

```cypher
MATCH (:Outfall {id: $osborne})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN count(u) > 0 AS answer
```

## 15. (M, count) How many water systems have an intake downstream of the T.Z. Osborne plant?

**Answer:** 10

```cypher
MATCH (:Outfall {id: $osborne})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN count(DISTINCT u) AS answer
```

## 16. (H, list) Which systems have an intake downstream of both the Asheboro plant and the T.Z. Osborne plant?

**Answer:** 9 systems: NC0326010 FAYETTEVILLE PUBLIC WORKS COMM, NC0343010 DUNN, CITY OF, NC0343045 HARNETT REGIONAL WATER, NC0353010 SANFORD, CITY OF, NC0410045 BRUNSWICK COUNTY WATER SYSTEM, NC0424820 GLOBAL CELLULOSE FIBER-RIEGELWOOD, NC0465010 CFPUA-WILMINGTON, NC5009012 BLADEN BLUFFS WATER SYSTEM, NC7071011 PENDER COUNTY UTILITIES

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT u.pwsid) AS a
MATCH (:Outfall {id: $osborne})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH a, collect(DISTINCT u.pwsid) AS b
UNWIND [x IN a WHERE x IN b] AS pwsid
RETURN pwsid ORDER BY pwsid
```

## 17. (H, list) Which systems have an intake downstream of the Asheboro plant but not downstream of the T.Z. Osborne plant?

**Answer:** 1 systems: NC0353130 PILGRIM'S PRIDE WATER SYSTEM

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT u.pwsid) AS a
MATCH (:Outfall {id: $osborne})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH a, collect(DISTINCT u.pwsid) AS b
UNWIND [x IN a WHERE NOT x IN b] AS pwsid
RETURN pwsid ORDER BY pwsid
```

## 18. (M, yesno) Is there any drinking-water intake downstream of Wilmington's Northside wastewater plant?

**Answer:** no

```cypher
MATCH (:Outfall {id: $northside})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN count(u) > 0 AS answer
```

## 19. (H, count) Across the Cape Fear basin, how many permitted outfalls have at least one drinking-water intake downstream of them?

**Answer:** 610

```cypher
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(:Utility)
WITH DISTINCT s
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE NOT o.stormwater
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN count(DISTINCT o) AS answer
```

## 20. (H, list) The Asheboro call list is every water system with a drinking-water intake downstream of the Asheboro wastewater plant, plus every system that buys water from one of those, up to three sales deep. If Sanford's intake were taken off the river, which systems would drop off the Asheboro call list? Sanford itself stays on the list if it buys water from a system that remains.

**Answer:** 7 systems: NC0319025 GOLDSTON-GULF SANITARY DIST, NC0319050 CHATHAM CO-SW CHATHAM, NC0353010 SANFORD, CITY OF, NC0353015 BROADWAY, TOWN OF, NC0353101 CAROLINA TRACE WATER SYSTEM, NC4019010 CHATHAM CO-ASBURY, NC5063021 MOORE CO PUBLIC UTILITIES - HIGHFALLS

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH collect(DISTINCT b.pwsid) AS full
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
WHERE u.pwsid <> $sanford
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH full, collect(DISTINCT u) AS roots
UNWIND roots AS u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH full, collect(DISTINCT b.pwsid) AS kept
UNWIND [x IN full WHERE NOT x IN kept] AS pwsid
RETURN pwsid ORDER BY pwsid
```

## 21. (M, list) Treat every major permitted outfall in the box (south 34.95, north 35.1, west -78.95, east -78.75) as a starting point. Which systems have an intake downstream of any of them?

**Answer:** 5 systems: NC0410045 BRUNSWICK COUNTY WATER SYSTEM, NC0424820 GLOBAL CELLULOSE FIBER-RIEGELWOOD, NC0465010 CFPUA-WILMINGTON, NC5009012 BLADEN BLUFFS WATER SYSTEM, NC7071011 PENDER COUNTY UTILITIES

```cypher
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE o.major AND NOT o.stormwater AND o.lat >= 34.95 AND o.lat <= 35.1 AND o.lon >= -78.95 AND o.lon <= -78.75
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN DISTINCT u.pwsid AS pwsid ORDER BY pwsid
```

## 22. (H, count) Treat every major permitted outfall in the box (south 36.0, north 36.15, west -79.55, east -79.3) as a starting point. How many people are served by the systems with an intake downstream of any of them, plus the systems that buy water from those, up to three sales deep?

**Answer:** 1,330,651

```cypher
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE o.major AND NOT o.stormwater AND o.lat >= 36.0 AND o.lat <= 36.15 AND o.lon >= -79.55 AND o.lon <= -79.3
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH DISTINCT b
RETURN sum(coalesce(b.population, 0)) AS answer
```

## 23. (H, yesno) Treat every major permitted outfall in the box (south 35.4, north 35.6, west -79.3, east -79.05) as a starting point. Is Oak Island on the call list for this box, counting systems that buy water up to three sales deep?

**Answer:** yes

```cypher
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE o.major AND NOT o.stormwater AND o.lat >= 35.4 AND o.lat <= 35.6 AND o.lon >= -79.3 AND o.lon <= -79.05
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH DISTINCT u
MATCH chain = (u)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
WITH collect(DISTINCT b.pwsid) AS list
RETURN $oak_island IN list AS answer
```

## 24. (H, count) Treat every major permitted outfall in the box (south 34.6, north 35.1, west -78.95, east -77.95) as a starting point. How many of those outfalls have at least one drinking-water intake downstream?

**Answer:** 7

```cypher
MATCH (o:Outfall)-[:DISCHARGES_TO]->(s0:Seg)
WHERE o.major AND NOT o.stormwater AND o.lat >= 34.6 AND o.lat <= 35.1 AND o.lon >= -78.95 AND o.lon <= -77.95
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
RETURN count(DISTINCT o) AS answer
```

## 25. (H, count) The Asheboro call list is every water system with a drinking-water intake downstream of the Asheboro wastewater plant, plus every system that buys water from one of those, up to three sales deep. How many people are served by the systems on it only because they buy water, with no intake downstream of the plant themselves, counting each system once?

**Answer:** 516,036

```cypher
MATCH (:Outfall {id: $asheboro})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT u) AS roots, collect(DISTINCT u.pwsid) AS river
UNWIND roots AS u
MATCH chain = (u)<-[:BUYS_FROM]-{1,3}(b:Utility)
WHERE all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
  AND NOT b.pwsid IN river
WITH DISTINCT b
RETURN sum(coalesce(b.population, 0)) AS answer
```
