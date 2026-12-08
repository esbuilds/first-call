// Writes web/data/reruns.json for eval.html's "Rerun all" line (A2): every Cypher statement the board's graph agent
// wrote in the Nov 30 run (eval/web/transcripts/graph/run*/q*.json) whose recorded tool result held rows, with the
// SHA-256 of those rows as web/eval.js hashes them. Statements numbered in the order the model wrote them.
//   node tools/export_reruns.mjs
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { rowsHash } from "../web/eval.js";

const ROOT = new URL("../", import.meta.url);
const dir = "eval/web/transcripts/graph";
// Why the four that don't match in relate-wasm 1.6.0 don't (tests/web/reruns.test.mjs pins that these are the only four).
const NOTES = {
  "run1/q17/4": "Same rows, other order: it has no ORDER BY.",
  "run2/q24/3": "It ends in LIMIT 3 with no ORDER BY, so which 3 rows come back isn't fixed.",
  "run3/q16/6": "Same rows, other order: it has no ORDER BY.",
  "run3/q23/1": "It walks FLOWS_TO up to 60 deep from every reach, with no start or end bound; relate-wasm 1.6.0 refuses it at about 5 s at its 256 MB limit on one value, and the native CLI finished it inside 10 s.",
};
const statements = [];
for (const run of readdirSync(new URL(dir, ROOT)).sort()) {
  for (const f of readdirSync(new URL(`${dir}/${run}`, ROOT)).sort()) {
    const t = JSON.parse(readFileSync(new URL(`${dir}/${run}/${f}`, ROOT)));
    const uses = [], results = new Map();
    for (const m of t.messages) {
      if (typeof m.content === "string") continue;
      for (const b of m.content) {
        if (b.type === "tool_use") uses.push(b);
        if (b.type === "tool_result") results.set(b.tool_use_id, typeof b.content === "string" ? b.content : b.content.map((x) => x.text ?? "").join(""));
      }
    }
    for (const [i, u] of uses.entries()) {
      let rec;
      try { rec = JSON.parse(results.get(u.id)); } catch { continue; } // a result cut at 8,000 characters
      if (!rec?.rows) continue; // the tool's error reply (timeout, refusal)
      const id = `${run}/${f.replace(".json", "")}/${i + 1}`;
      statements.push({ id, run: Number(run.slice(3)), q: Number(f.slice(1, 3)), n: i + 1, cypher: u.input.statement, params: u.input.parameters ?? {}, rows: rec.rows.length, sha: await rowsHash(rec.rows) });
    }
  }
}
const out = { recorded: "2026-11-30", model: "claude-sonnet-5-5", notes: NOTES, statements };
writeFileSync(new URL("web/data/reruns.json", ROOT), JSON.stringify(out) + "\n");
console.log(`web/data/reruns.json: ${statements.length} statements`);
