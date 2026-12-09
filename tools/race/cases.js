// The four reported shapes, on the river data. One source for the race page's worker (tools/race/worker.js),
// the Node runner (tools/race/bench.mjs) and its test (tests/web/race.test.mjs).
// Each case's `want` is the answer a fixed engine gives; a 1.5.0 lane is checked against `before`.

export const STOP_MS = 5000;
const ASHEBORO = "NC0026123001";
const P1 = { start_id: ASHEBORO, include_emergency: false, max_sales: 3 };
const SALE = { a: "NC0351070", b: "NC0343045" }; // JOHNSTON CO-WEST buys from HARNETT REGIONAL WATER: the page's strike

export function open(RelateDb, opts) {
  const raw = opts ? new RelateDb(null, null, opts) : new RelateDb();
  const exec = (q, p) => {
    const r = JSON.parse(raw.execute(q, p == null ? null : JSON.stringify(p)));
    if (r.error) throw new Error(typeof r.error === "string" ? r.error : JSON.stringify(r.error));
    return r;
  };
  return { raw, exec };
}

// The page's own store, built from graph.json with its own load statements, then warmed: the page's list once (77 rows).
export function river(RelateDb, graph, queries) {
  const d = open(RelateDb);
  for (const s of graph.load.indexes) d.exec(s);
  for (const part of ["nodes", "rels"]) for (const [k, stmt] of Object.entries(graph.load[part])) {
    const rows = graph[part][k] ?? [];
    for (let i = 0; i < rows.length; i += 5000) d.exec(stmt, { rows: rows.slice(i, i + 5000) });
  }
  const warm = d.exec(queries.call_list_one, P1).rows.length;
  if (warm !== 77) throw new Error(`warm-up list gave ${warm} rows, not 77`);
  return { ...d, queries };
}

const intakes = (d, q) => `${d.exec(q, { start_id: ASHEBORO, min: -1 }).rows[0].intakes} intakes downstream`;

export const CASES = [
  {
    id: "tx", issue: "#1246", fix: "fixed in #1251", ask: "Delete one sale record, read the list, roll back",
    want: "77 systems, 61 with the record deleted, 77 after rollback", before: "no begin",
    run(d) {
      if (typeof d.raw.begin !== "function") return { no: "no begin" };
      const n = () => d.exec(d.queries.call_list_one, P1).rows.length;
      const before = n();
      d.raw.begin();
      d.exec("MATCH (:Utility {pwsid: $a})-[x:BUYS_FROM]->(:Utility {pwsid: $b}) DELETE x", SALE);
      const inside = n();
      d.raw.rollback();
      return { text: `${before} systems, ${inside} with the record deleted, ${n()} after rollback` };
    },
  },
  {
    id: "pred", issue: "#1253", fix: "fixed in #1270", ask: "A filter inside the river search",
    want: "11 intakes downstream", before: "stopped",
    run: (d) => ({ text: intakes(d, "MATCH (o:Outfall {id: $start_id})-[:DISCHARGES_TO]->(s0:Seg) MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake) "
      + "MATCH p = ANY SHORTEST (s0)-[f:FLOWS_TO WHERE f.km >= $min]->{0,200}(s) RETURN count(DISTINCT i) AS intakes") }),
  },
  {
    id: "exists", issue: "#1102", fix: "fixed in #1308", ask: "EXISTS over the river with both ends known",
    want: "11 intakes downstream", before: "stopped",
    run: (d) => ({ text: intakes(d, "MATCH (o:Outfall {id: $start_id})-[:DISCHARGES_TO]->(s0:Seg) MATCH (s:Seg)<-[:DRAWS_FROM]-(i:Intake) "
      + "WHERE EXISTS { (s0)-[:FLOWS_TO]->{0,200}(s) } RETURN count(DISTINCT i) AS intakes") }),
  },
  {
    id: "depth", issue: "#1156", fix: "option added in #1107, merged about ten hours before our report", ask: "A walk of 501 hops",
    want: "501 hops", before: "refused",
    // A 600-segment line, built when the lane loads; the engine is opened with the hop limit raised to 2000.
    prep(RelateDb) {
      const c = open(RelateDb, { maxTraversalDepth: 2000 });
      c.exec("UNWIND range(1, 600) AS k CREATE (:Seg {id: k})");
      c.exec("MATCH (a:Seg), (b:Seg) WHERE b.id = a.id + 1 CREATE (a)-[:R]->(b)");
      return c;
    },
    run: (d) => ({ text: `${d.chain.exec("MATCH p = (:Seg {id: 1}) ((a:Seg)-[:R]->(b:Seg)){1,501} (:Seg {id: 502}) RETURN length(p) AS n").rows[0].n} hops` }),
  },
];

// What a lane shows when an engine can't answer: the big line, then the small one.
export function refusal(no) {
  if (no === "no begin") return ["Can't", "This build has no begin() or rollback()."];
  if (/TraversalDepth/.test(no)) return ["Refused", "Limit of 500 hops, with no way to raise it in the browser"];
  return ["Can't", no.slice(0, 90)];
}
