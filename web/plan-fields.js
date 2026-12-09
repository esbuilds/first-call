// The engine's own account in the Plan view (wave 12, D1). relate-wasm 1.5.0's PROFILE returns more per operator than
// rows, db hits and ms: the traversal rung that served the walk (kernel.rung), why the frontier rung declined it
// (frontier_decline), the chosen start (start element, direction and reason), the planner's estimate beside the actual rows, and a parse / plan /
// execute split for the statement. These print them with the engine's own words, in plain labels. A field the engine
// leaves out prints nothing, so an older or newer engine degrades quietly. No interpretation beyond the spec's own words.
import { esc } from "./esc.js";

const int = (n) => Number(n).toLocaleString("en-US");
const w = (s) => `<code>${esc(String(s))}</code>`;

/** The plain labels for one operator's engine fields, in order. Empty for an operator with nothing to add (or one counted above). */
export function engineFields(n) {
  const a = n?.actual;
  if (!a) return [];
  const out = [];
  const k = a.kernel;
  if (k?.rung) out.push(`Kernel: ${w(k.rung)}${k.hops != null ? `, ${int(k.hops)} ${k.hops === 1 ? "hop" : "hops"}` : ""}`);
  if (a.frontier_decline) out.push(`Frontier declined: ${w(a.frontier_decline)}`);
  const f = a.frontier;
  if (f?.edge_visits || f?.levels || f?.endpoints) out.push(`Frontier: ${int(f.edge_visits)} edges, ${int(f.levels)} levels, ${int(f.endpoints)} endpoints`);
  // ProduceResults carries a start for the RETURN's pattern comprehension, which reports no kernel, so the page prints a
  // start only beside a kernel. Same order as the CLI's Details cell: [start #k, forward|backward, reason].
  if (k?.rung && a.start?.reason) out.push(`Start: ${a.start.element != null ? `#${a.start.element}, ` : ""}${a.start.backward ? "backward" : "forward"}, ${w(a.start.reason)}`);
  if (n.estimated_rows != null) out.push(`Estimated ${int(n.estimated_rows)} ${n.estimated_rows === 1 ? "row" : "rows"}${n.estimate_provenance ? ` (${esc(n.estimate_provenance)})` : ""}, got ${int(a.rows)}`);
  if (k?.rung && a.node_reads) out.push(`Node reads ${int(a.node_reads)}`);
  return out;
}

/** One grey line under the operator, or "" when the engine gave nothing more. */
export const engineLine = (n) => {
  const f = engineFields(n);
  return f.length ? `<span class="ope">${f.join(" · ")}</span>` : "";
};

/** "parse 3.9 ms · plan 2.4 ms · execute 47.3 ms" from the run's envelope, or "" when the engine gave no split. */
export function phaseSplit(t) {
  if (!t || ![t.parse_ms, t.plan_ms, t.execute_ms].every(Number.isFinite)) return "";
  return `parse ${t.parse_ms.toFixed(1)} ms · plan ${t.plan_ms.toFixed(1)} ms · execute ${t.execute_ms.toFixed(1)} ms`;
}

// Quoted from Relate's CLI spec, docs/api/cli/spec.md (PROFILE), at tag v1.6.0, the engine in this tab (checked 2026-12-08).
export const SPEC_AT = "v1.6.0";
// One line under the operators, beside the full-enumeration notes it explains. Link: docs/relate.md's section on call_list_one.
export const PLAN_NOTE = `<p class="pnote">Rewrites that anchor the walk first did not measure faster in relate-wasm 1.6.0; see <a href="https://github.com/esbuilds/first-call/blob/main/docs/relate.md#why-call_list_one-is-written-this-way">docs/relate.md</a>.</p>`;
export const LEGEND = `<details class="olegend"><summary>Grey lines are PROFILE's own fields, as relate-wasm returns them. What they mean</summary>`
  + `<p>From Relate's CLI spec (docs/api/cli/spec.md, PROFILE, at ${SPEC_AT}, the version in this tab):</p><ul>`
  + `<li>Kernel names "the traversal rung that actually served a MATCH clause": ${w("chain")} "the unrolled fixed-k kernel", ${w("hub-star")} "the hub candidate intersection", ${w("frontier-nfa")} "the frontier-NFA rung", ${w("shortest-route")} "the layered shortest-path search answered at least one of the clause's SHORTEST evaluations", or ${w("walker")} "the per-row walker, every gate's decline".</li>`
  + `<li>Frontier declined: a plan-time reason such as ${w("full-enumeration")} or ${w("path-consumer")} "names the first gate that kept a single-quantified-pattern clause off the rung".</li>`
  + `<li>${w("strategy:")} in an operator's own line is the planner's choice for that MATCH clause (${w("FrontierNfa")}, ${w("MorselPipeline")}); Kernel is the rung that ran it. When they differ, Frontier declined says which gate turned the clause away.</li>`
  + `<li>Start: "the chosen start" of the walk, as #element of the pattern, forward or backward, and one of ${w("bound-pivot")}, ${w("cheapest")}, ${w("seek-anchored")} or ${w("index-0")}.</li>`
  + `<li>Estimated: the planner's row estimate with its ladder level (${w("measured")}, ${w("sampled")}, ${w("statistic")} or ${w("defaulted")}), beside the rows the operator produced. Ten times over or more raises an Estimation miss.</li></ul></details>`;

// ponytail: the page's stylesheet lives in index.html, which another builder owns today; these few rules ride with the module.
if (typeof document !== "undefined" && !document.getElementById("plan-fields-css")) {
  const s = document.createElement("style");
  s.id = "plan-fields-css";
  s.textContent = ".qedit .ope { margin: 0 0 4px; color: var(--muted, #9fb2bb); }" + ".qplan .ope { flex-basis: 100%; color: var(--muted, #9fb2bb); font-size: 11.5px; }"
    + ".qplan .ope code, .olegend code { font: inherit; color: var(--ink, #dde6ea); }"
    + ".olegend { margin: 0 0 8px; color: var(--muted, #9fb2bb); font-size: 11.5px; }"
    + ".cypher .olegend summary { display: list-item; list-style: disclosure-closed inside; padding: 0; cursor: pointer; font: inherit; text-transform: none; letter-spacing: 0; color: var(--water, #8fc7ff); }"
    + ".cypher .olegend[open] summary { list-style: disclosure-open inside; } .cypher .olegend summary::before { content: none; display: none; }"
    + ".olegend ul { margin: 4px 0 0; padding-left: 18px; } .olegend p { margin: 4px 0 0; }";
  document.head.append(s);
}
