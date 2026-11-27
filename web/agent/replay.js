// Keyless replays of recorded Ask runs. A recording (web/data/runs/<id>.json, written by
// tools/record_runs.mjs) keeps the question, each tool call with a digest of its output, and the
// model's answer. A replay runs every tool call again in this tab with runTool and compares digests,
// so the queries are live and only the wording is a recording. No model is called and no key is read.
import { runTool } from "./tools.js";

export const FORMAT_VERSION = 1;
const ID = /^[a-z0-9][a-z0-9-]{0,63}$/;
const HEX64 = /^[0-9a-f]{64}$/;

/** JSON with object keys sorted at every level, so the same value always gives the same text. */
export function canonicalJson(value) {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().filter((k) => value[k] !== undefined)
      .map((k) => `${JSON.stringify(k)}:${canonicalJson(value[k])}`).join(",")}}`;
  }
  return JSON.stringify(value ?? null);
}

/** SHA-256 of a string (UTF-8) as lowercase hex. crypto.subtle exists in the browser and in Node 18 and later. */
export async function sha256Hex(text) {
  const buf = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export const digestOf = (output) => sha256Hex(canonicalJson(output));

const int = (n) => Number(n).toLocaleString("en-US");

/** A short human line for one tool output. */
export function summarize(tool, out) {
  if (out?.error) return `error: ${out.error}`;
  if (tool === "find_start") return out.matches.length ? `${out.matches.length} matches, best ${out.matches[0].id}` : "no matches";
  if (tool === "downstream_call_list") return `${int(out.systems)} systems, ${int(out.people)} people`;
  if (tool === "explain_path") return `path ${out.path}`;
  if (tool === "what_if_intake_closed") return `${int(out.systems)} buyers, ${int(out.people)} people`;
  if (tool === "upstream_outfalls") return `${int(out.outfalls)} permitted outfalls upstream, ${int(out.major)} major`;
  return "ran";
}

// The same one-line shape ask() gives a failed tool call, so a step that failed when recorded
// replays to the same digest.
const oneLine = (s) => String(s).replace(/\s+/g, " ").trim().slice(0, 300);

/** Run one tool the way a recording stores it: the output, or {error} when the tool refuses the input. */
export async function runStep(db, tool, input) {
  try {
    return await runTool(db, tool, input);
  } catch (err) {
    return { error: oneLine(err.message) };
  }
}

/**
 * Build a version 1 recording from what ask() traced. trace.steps holds {tool, input, output};
 * trace.replies holds {model, usage} per API reply. Outputs are digested here and not stored.
 */
export async function makeRecording({ id, question, model, recordedAt, engine, graph, trace, answer }) {
  const steps = [];
  for (const s of trace.steps ?? []) {
    steps.push({ tool: s.tool, input: s.input, queries: s.output.queries ?? [], digest: await digestOf(s.output), summary: summarize(s.tool, s.output) });
  }
  const replies = trace.replies ?? [];
  const sum = (k) => replies.reduce((n, r) => n + (r.usage?.[k] ?? 0), 0);
  return {
    v: FORMAT_VERSION,
    id,
    question,
    model: replies.at(-1)?.model ?? model, // the model that wrote the answer, when the API names it
    recorded_at: recordedAt,
    engine,
    graph,
    steps,
    answer,
    usage: { requests: replies.length, input_tokens: sum("input_tokens"), output_tokens: sum("output_tokens") },
  };
}

/** Problems with a recording's shape, as a list of strings. Empty means it is a valid version 1 recording. */
export function validateRecording(rec) {
  const bad = [];
  const str = (k) => { if (typeof rec[k] !== "string" || !rec[k].trim()) bad.push(`${k} is missing`); };
  if (!rec || typeof rec !== "object") return ["not an object"];
  if (rec.v !== FORMAT_VERSION) bad.push(`v is ${rec.v}, expected ${FORMAT_VERSION}`);
  if (!ID.test(rec.id ?? "")) bad.push("id is missing or malformed");
  for (const k of ["question", "model", "recorded_at", "engine", "answer"]) str(k);
  if (Number.isNaN(Date.parse(rec.recorded_at))) bad.push("recorded_at is not a date");
  if (!Number.isInteger(rec.graph?.nodes) || !Number.isInteger(rec.graph?.rels)) bad.push("graph.nodes and graph.rels must be whole numbers");
  if (!Array.isArray(rec.steps)) bad.push("steps is not a list");
  else {
    rec.steps.forEach((s, i) => {
      if (typeof s.tool !== "string" || !s.tool) bad.push(`steps[${i}].tool is missing`);
      if (!s.input || typeof s.input !== "object") bad.push(`steps[${i}].input is missing`);
      if (!Array.isArray(s.queries) || s.queries.some((q) => typeof q !== "string")) bad.push(`steps[${i}].queries is not a list of names`);
      if (!HEX64.test(s.digest ?? "")) bad.push(`steps[${i}].digest is not a SHA-256`);
      if (typeof s.summary !== "string" || !s.summary) bad.push(`steps[${i}].summary is missing`);
    });
  }
  if (!rec.usage || typeof rec.usage !== "object") bad.push("usage is missing");
  if ("error" in rec || "rejected" in rec) bad.push("a rejected or failed run is not a recording");
  return bad;
}

/** Problems with index.json's shape. */
export function validateIndex(index) {
  if (!Array.isArray(index)) return ["index.json is not a list"];
  const bad = [];
  index.forEach((e, i) => {
    if (!ID.test(e?.id ?? "")) bad.push(`[${i}].id is missing or malformed`);
    if (typeof e?.question !== "string" || !e.question.trim()) bad.push(`[${i}].question is missing`);
    if (!HEX64.test(e?.sha256 ?? "")) bad.push(`[${i}].sha256 is not a SHA-256`);
  });
  return bad;
}

const day = (rec) => String(rec.recorded_at).slice(0, 10);

/**
 * Run every step of a recording again against db and compare digests. Never throws for a step:
 * a tool that refuses its input is an {error} output, digested like any other.
 * Returns {steps: [{tool, queries, summary, matches}], allMatch}.
 */
export async function replayRecording(db, rec) {
  const steps = [];
  for (const s of rec.steps) {
    const out = await runStep(db, s.tool, s.input);
    steps.push({ tool: s.tool, queries: out.queries ?? s.queries, summary: summarize(s.tool, out), matches: (await digestOf(out)) === s.digest });
  }
  return { steps, allMatch: steps.every((s) => s.matches) };
}

/** One line for a replayed step. */
export function stepLine(step, rec) {
  const templates = step.queries.length ? step.queries.join(", ") : "no template";
  const verdict = step.matches
    ? "re-ran in this tab, matches the recording"
    : `differs from the recording (the graph changed since ${day(rec)})`;
  return `${step.tool} [${templates}]: ${step.summary}; ${verdict}`;
}

/** The label over a replayed answer. It always says the wording is a recording. */
export function answerLabel(rec) {
  const ran = rec.steps.length ? "The queries above just ran in your tab; the wording is replayed." : "It ran no query; the wording is replayed.";
  return `Recorded answer from ${rec.model} on ${day(rec)}. ${ran}`;
}

// ------------------------------------------------------------------ loading from the page
const runsUrl = (name) => new URL(`../data/runs/${name}`, import.meta.url);

/** The page's loader: index.json and one run file, each as text so its hash can be checked. */
export const pageLoader = {
  async index() {
    const r = await fetch(runsUrl("index.json"));
    return r.ok ? r.json() : [];
  },
  async run(id) {
    const r = await fetch(runsUrl(`${id}.json`));
    if (!r.ok) throw new Error(`Could not load the recording ${id}: ${r.status}`);
    return r.text();
  },
};

/** The usable entries of index.json, or [] when it is missing, malformed or empty. */
export async function loadIndex(loader = pageLoader) {
  try {
    const index = await loader.index();
    return validateIndex(index).length ? [] : index;
  } catch {
    return [];
  }
}

/** Load one indexed run, check the file against the index hash and the format, and replay it. */
export async function replayById(db, entry, loader = pageLoader) {
  const text = await loader.run(entry.id);
  if ((await sha256Hex(text)) !== entry.sha256) throw new Error("This recording does not match its entry in the index, so it is not shown.");
  const rec = JSON.parse(text);
  const bad = validateRecording(rec);
  if (bad.length || rec.id !== entry.id) throw new Error("This recording is not in the expected format, so it is not shown.");
  return { rec, ...(await replayRecording(db, rec)) };
}
