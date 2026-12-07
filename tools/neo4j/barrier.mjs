// The planner note for Neo4j 2026.10: it plans a shortest-path step from the start before the intake match
// above it, and the walk from Asheboro's outfall does not finish. One WITH line before the step changes the plan.
// NC's Cypher stays as written; parity.mjs applies this at run time and the table says so.
const STEP = /^(MATCH p = ALL SHORTEST|MATCH ANY SHORTEST)/;
export const BARRIER = "WITH *, 1 AS barrier";

/** One barrier line before each line that starts a shortest-path MATCH; nowhere else; idempotent. */
export function addBarrier(cypher) {
  const out = [];
  for (const line of cypher.split("\n")) {
    if (STEP.test(line) && out.at(-1) !== BARRIER) out.push(BARRIER);
    out.push(line);
  }
  return out.join("\n");
}
