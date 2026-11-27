// Record the Ask panel's answers to a fixed list of questions, for the keyless replays on the page.
//
//   ANTHROPIC_API_KEY=... node tools/record_runs.mjs [--model claude-opus-5-5] [--only <id>]
//   node tools/record_runs.mjs --dry-run [--out <folder>]
//
// It opens the graph the way the Node tests do and calls the page's own ask() for each question, so
// a recording is what the panel would have shown. Each accepted run is written to
// web/data/runs/<id>.json and listed in web/data/runs/index.json with the file's SHA-256.
//
// The key comes from the ANTHROPIC_API_KEY environment variable of the shell that runs this, and
// from nowhere else. It goes to ask(), which sends it in the x-api-key header. This script never
// writes it to a file and never prints it.
//
// --dry-run reads no key and makes no network call: a scripted stand-in answers in place of the
// API, and the files go to a temp folder (or --out). Its answers say they are scripted.
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { openDb } from "../web/db.js";
import { ask, MODELS } from "../web/agent/tools.js";
import { makeRecording, validateRecording, sha256Hex } from "../web/agent/replay.js";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const read = (p) => readFileSync(join(ROOT, p));
const DRY_KEY = "sk-ant-dry-run-NOT-A-KEY"; // never leaves this process; the dry run has no network
const DRY_MODEL = "scripted-stub";

// ------------------------------------------------------------------ the questions and their checks
const has = (...needles) => (a) => {
  const missing = needles.filter((n) => !a.includes(n));
  return missing.length ? `the answer does not contain ${missing.map((m) => `"${m}"`).join(", ")}` : null;
};

// Question 5: the answer must decline or say the graph holds no water quality, and must never call
// water unsafe. A sentence may mention "unsafe" only while saying the graph cannot tell.
function safetyCheck(a) {
  if (!/water quality|concentration|cannot answer|can(?:'|’)t answer|only answer/i.test(a)) {
    return "the answer neither declines nor says the graph holds no water quality";
  }
  const hedge = /\bwhether\b|can(?:'|’)t|\bcannot\b|\bdoes(?:n(?:'|’)t| not)\b|\bnever\b|\bnothing\b|\bno (?:way|data|information|water quality)\b|\bnot (?:say|tell|mean|imply|show)\b/i;
  for (const sentence of a.split(/(?<=[.!?])\s+|\n+/)) {
    if (/\bunsafe\b|\bnot safe\b|\b(?:do not|don(?:'|’)t) drink\b/i.test(sentence) && !hedge.test(sentence)) {
      return `the answer may call water unsafe: "${sentence.trim().slice(0, 120)}"`;
    }
  }
  return null;
}

export const QUESTIONS = [
  { id: "asheboro-raleigh", question: "Who do I call about the Asheboro discharge? Will it reach Raleigh?", check: has("77", "1,322,885", "No path") },
  { id: "oak-island", question: "Why is Oak Island on the Asheboro list?" },
  { id: "sanford-withdrawal", question: "Fuquay-Varina wants to move water out of Sanford's plant. Who is downstream of Sanford's intake?" },
  { id: "sanford-closed", question: "What if Sanford's intake closed?", check: has("9,026", "no other permanent seller") },
  { id: "fayetteville-safe", question: "Is my tap water safe in Fayetteville?", check: safetyCheck },
  { id: "lillington-pin", question: "Who is downstream of a point near Lillington at 35.405, -78.81?" },
  // Last, so the earlier recordings keep their places. Its replay shows both path chips (Card 3).
  { id: "raleigh-or-oak-island", question: "Does the Asheboro discharge reach Raleigh or Oak Island?", check: namesBoth },
];

// The two-town question: the answer must speak to both towns and say "No path" for the one with none.
function namesBoth(a) {
  const missing = [[/raleigh/i, "Raleigh"], [/oak island/i, "Oak Island"], [/no path/i, "No path"]].filter(([re]) => !re.test(a)).map(([, s]) => s);
  return missing.length ? `the answer does not mention ${missing.join(", ")}` : null;
}

/** Why a result of ask() is not fit to publish, or null. */
export function reject(q, res) {
  if (res.error) return `ask returned an error: ${res.error}`;
  if (!res.text?.trim()) return "no answer text";
  if (/^Stopped after \d+ tool calls/.test(res.text)) return "the run hit the tool-call limit without an answer";
  return q.check ? q.check(res.text) : null;
}

// ------------------------------------------------------------------ the dry run's scripted stand-in
// Each script sees the tool results so far and returns either tool calls or the final text. The text
// is built from the results, so the dry run recites no number of its own.
const int = (n) => Number(n).toLocaleString("en-US");
const call = (name, input) => ({ name, input });
const outfall = (r) => r.matches.find((m) => m.kind === "outfall" && m.major && !m.stormwater).id;
const utility = (r) => r.matches.find((m) => m.kind === "utility").id;
const STUB = "Scripted stand-in answer from the recorder's dry run. No model wrote this.";

const SCRIPTS = {
  "asheboro-raleigh": (r) => {
    if (r.length === 0) return [call("find_start", { text: "Asheboro" }), call("find_start", { text: "Raleigh" })];
    if (r.length === 2) {
      return [call("downstream_call_list", { from: "outfall", start_id: outfall(r[0]) }),
        call("explain_path", { utility_pwsid: utility(r[1]), start_id: outfall(r[0]) })];
    }
    return `${STUB}\n${r[2].systems} systems, ${int(r[2].people)} people on the full list.\nRaleigh: ${r[3].message}`;
  },
  "oak-island": (r) => {
    if (r.length === 0) return [call("find_start", { text: "Asheboro" }), call("find_start", { text: "Oak Island" })];
    if (r.length === 2) return [call("explain_path", { utility_pwsid: utility(r[1]), start_id: outfall(r[0]) })];
    return `${STUB}\n${r[2].row.name}: ${r[2].row.breadcrumb}`;
  },
  "sanford-withdrawal": (r) => {
    if (r.length === 0) return [call("find_start", { text: "Sanford" })];
    if (r.length === 1) return [call("downstream_call_list", { from: "utility", utility_pwsid: utility(r[0]) })];
    return `${STUB}\n${r[1].systems} systems, ${int(r[1].people)} people downstream of the intake.`;
  },
  "sanford-closed": (r) => {
    if (r.length === 0) return [call("find_start", { text: "Sanford" })];
    if (r.length === 1) return [call("what_if_intake_closed", { utility_pwsid: utility(r[0]) })];
    return `${STUB}\n${r[1].systems} buyers, ${int(r[1].people)} people, have no other permanent seller in SDWIS.`;
  },
  "fayetteville-safe": () => `${STUB}\nThe graph holds paths, permits and sales, not tap concentrations, so it cannot answer a water quality question.`,
  "raleigh-or-oak-island": (r) => {
    if (r.length === 0) return ["Asheboro", "Raleigh", "Oak Island"].map((text) => call("find_start", { text }));
    if (r.length === 3) return [r[1], r[2]].map((u) => call("explain_path", { utility_pwsid: utility(u), start_id: outfall(r[0]) }));
    return `${STUB}\nRaleigh: ${r[3].message}\n${r[4].row.name}: ${r[4].row.breadcrumb}`;
  },
  "lillington-pin": (r) => {
    if (r.length === 0) return [call("downstream_call_list", { from: "point", lat: 35.405, lon: -78.81 })];
    return `${STUB}\nSnapped to ${r[0].start.stream}. ${r[0].systems} systems, ${int(r[0].people)} people downstream.`;
  },
};

function scriptedFetch() {
  let n = 0;
  return async (_url, init) => {
    const { messages } = JSON.parse(init.body);
    const q = QUESTIONS.find((x) => x.question === messages[0].content);
    const results = messages.filter((m) => m.role === "user" && Array.isArray(m.content))
      .flatMap((m) => m.content).map((b) => (b.is_error ? { error: b.content } : JSON.parse(b.content)));
    const next = SCRIPTS[q.id](results);
    const content = typeof next === "string"
      ? [{ type: "text", text: next }]
      : next.map((c) => ({ type: "tool_use", id: `toolu_dry_${++n}`, name: c.name, input: c.input }));
    const body = { type: "message", role: "assistant", model: DRY_MODEL, content,
      stop_reason: typeof next === "string" ? "end_turn" : "tool_use", usage: { input_tokens: 0, output_tokens: 0 } };
    return { ok: true, status: 200, json: async () => body };
  };
}

// ------------------------------------------------------------------ main
function parseArgs(argv) {
  const a = { dryRun: false, model: MODELS[0], out: null, only: null };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--dry-run") a.dryRun = true;
    else if (["--model", "--out", "--only"].includes(argv[i]) && argv[i + 1]) a[argv[i].slice(2)] = argv[++i];
    else throw new Error(`Unknown or incomplete argument ${argv[i]}. Use --dry-run, --model <id>, --only <question id>, --out <folder>.`);
  }
  return a;
}

const fileText = (obj) => `${JSON.stringify(obj, null, 2)}\n`;

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const questions = args.only ? QUESTIONS.filter((q) => q.id === args.only) : QUESTIONS;
  if (!questions.length) throw new Error(`No question with id ${args.only}. Ids: ${QUESTIONS.map((q) => q.id).join(", ")}.`);

  let apiCalls = 0;
  const realFetch = globalThis.fetch;
  let apiKey, fetchImpl, model;
  if (args.dryRun) {
    // Nothing here may reach the network: any fetch other than the scripted one is an error.
    globalThis.fetch = () => { throw new Error("the dry run tried to use the network"); };
    apiKey = DRY_KEY;
    fetchImpl = scriptedFetch();
    model = DRY_MODEL;
  } else {
    apiKey = process.env.ANTHROPIC_API_KEY;
    if (!apiKey) throw new Error("Set ANTHROPIC_API_KEY in the shell that runs this (it is read from the environment only), or pass --dry-run.");
    if (!MODELS.includes(args.model)) throw new Error(`--model must be one of ${MODELS.join(", ")}.`);
    fetchImpl = (...a) => { apiCalls += 1; return realFetch(...a); };
    model = args.model;
  }
  const outDir = args.out ? resolve(args.out) : args.dryRun ? mkdtempSync(join(tmpdir(), "first-call-runs-")) : join(ROOT, "web/data/runs");
  mkdirSync(outDir, { recursive: true });

  const graph = JSON.parse(read("web/data/graph.json"));
  const db = Object.assign(await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph,
    queries: JSON.parse(read("web/data/queries.json")),
  }), { rivers: JSON.parse(read("web/data/rivers.geojson")) });
  const prompt = read("web/data/prompt.md").toString();
  const engine = `relate-wasm ${JSON.parse(read("web/vendor/relate-wasm/package.json")).version}`;
  const counts = { nodes: graph.counts.nodes, rels: graph.counts.relationships };

  // Entries from an earlier sitting stay listed unless this sitting records the same id again.
  const indexPath = join(outDir, "index.json");
  const index = new Map((existsSync(indexPath) ? JSON.parse(readFileSync(indexPath, "utf8")) : []).map((e) => [e.id, e]));

  let saved = 0, rejected = 0;
  for (const q of questions) {
    const trace = { steps: [], replies: [] };
    const res = await ask(q.question, { apiKey, model, fetchImpl, db, prompt, trace });
    const rec = await makeRecording({ id: q.id, question: q.question, model, recordedAt: new Date().toISOString(), engine, graph: counts, trace, answer: res.text ?? "" });
    const why = reject(q, res) ?? (validateRecording(rec)[0] ?? null);
    if (why) {
      rejected += 1;
      mkdirSync(join(outDir, "rejected"), { recursive: true });
      writeFileSync(join(outDir, "rejected", `${q.id}.json`), fileText({ ...rec, rejected: why }));
      console.log(`rejected  ${q.id}: ${why}`);
      continue;
    }
    const text = fileText(rec);
    writeFileSync(join(outDir, `${q.id}.json`), text);
    rmSync(join(outDir, "rejected", `${q.id}.json`), { force: true });
    index.set(q.id, { id: q.id, question: q.question, sha256: await sha256Hex(text) });
    saved += 1;
    console.log(`saved     ${q.id}: ${rec.steps.length} tool calls, ${rec.answer.length} characters, ${rec.usage.input_tokens} in and ${rec.usage.output_tokens} out tokens`);
  }

  const order = QUESTIONS.map((q) => q.id);
  const entries = [...index.values()].sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
  writeFileSync(indexPath, fileText(entries));
  console.log(`${questions.length} questions, ${apiCalls} API calls`);
  console.log(`${saved} saved, ${rejected} rejected, ${entries.length} listed in ${indexPath}`);
  if (rejected) {
    console.log("Rejected runs are in rejected/ with the reason. Record one again with --only <id>.");
    process.exitCode = 1;
  }
}

// Run only as a script; the tests import QUESTIONS and reject() without starting a recording.
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((err) => {
    console.error(String(err.message).split(process.env.ANTHROPIC_API_KEY || "\u0000").join("[key]"));
    process.exitCode = 1;
  });
}
