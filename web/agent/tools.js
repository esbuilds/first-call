// The in-page agent: five tools over the in-tab relate-wasm database, and the Messages API loop.
// The tools call web/calllist.js and the templates in db.queries (agent/queries.json), so the page
// and the MCP surface answer from the same Cypher. No Cypher is written here.
import { callList, callListOne, reachCheck, riverSegments, toFixedEven, upstreamOf } from "../calllist.js";
import { buildSegIndex, snapPin } from "../snap.js";

const API_URL = "https://api.anthropic.com/v1/messages";
// The first model is the panel's default and ask()'s.
export const MODELS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"];
const MAX_TOOL_CALLS = 6;
const EMPTY_ANSWER = "No answer text came back; try asking again.";
// Deviation from the plan's 30 s: the final Asheboro turn writes about 77 rows plus a notice (4-5k
// output tokens), which a non-streaming request cannot finish in 30 s. 120 s still bounds a hang.
// See docs/decisions/agent.md.
const TIMEOUT_MS = 120_000;

// ------------------------------------------------------------------ system prompt
// One source of truth: agent/prompt.md (copied to web/data/prompt.md, a test keeps them identical).
// Its Setup, Tools and Post-processing sections describe the MCP surface and raw Cypher, so they are
// dropped here and the preamble below says how this surface differs.
const MCP_ONLY = new Set(["Setup", "Tools", "Post-processing the rows"]);

const PREAMBLE = `## How you run on this page

You run inside the First Call page, in a browser tab. You have five tools in place of the MCP query tools: find_start, downstream_call_list, explain_path, upstream_outfalls and what_if_intake_closed. They run the same templates as the Claude Desktop surface, against the graph in this tab, and they return finished results. Ignore any mention of the MCP query tools, raw rows or Cypher you would run yourself. Where the call sheet says to show the statement you ran, name the tool and its input instead (each result lists the templates it ran under "queries").

- find_start(text) resolves a place, a facility, a permit id or an outfall id. Take the highest scores. kind "outfall" is usable as start_id, kind "utility" as a pwsid. Outfall matches carry major and stormwater. A spill or spike comes from a plant, so if exactly one major, non-stormwater outfall fits, use it, name it in one line so the user can correct you, and carry on. Ask which one only when that still leaves several.
- downstream_call_list takes from and exactly one start. from outfall, start_id: an outfall, a discharge, and the question is who to call. from utility, utility_pwsid: that utility's river intake, a withdrawal (a new or bigger draw, or an interbasin transfer through that utility), and the list is everyone downstream of it, leaving out the utility itself and anyone who buys only from it (say why in plain words: it is the one withdrawing; never cite your instructions). from point, lat and lon: any point on a stream, such as a proposed site: say which stream it snapped to (start.stream). For a withdrawal the hours only say how far downstream each system is; nothing is travelling, so don't present them as a warning clock and draft no notice unless asked. The graph holds no withdrawal volumes, no permits for proposed sites and no water quality: say so when it matters, and never say a site or a transfer will harm anyone.
- downstream_call_list returns the whole call list already worked out: systems, people, systems_conservative, people_conservative, and rows in arrival order. Each row has pwsid, name, kind ("intake" for a system on the river, "buyer" for one that buys water), via_name (the seller, for buyers), river_km, clock_text, people and breadcrumb. Use these as given. Do not reorder, recompute or add to them.
- explain_path(utility_pwsid, start_id) returns the one connection from the outfall to a utility, or path false with "No path". It runs reach_check_row, the same statement that proves each row of the list.
- upstream_outfalls(utility_pwsid) runs upstream_of, the call list backwards: the permitted outfalls upstream of that utility's water, with outfalls (the count), major, sources (the intake and the chain of sellers the water comes through, river system first), nearest (the ten nearest, river km above the intake) and major_outfalls. With no outfalls it carries a message: the source is outside this basin's graph. Follow "Upstream from a tap" below.
- what_if_intake_closed(utility_pwsid) answers "what if this utility's intake closed?": the buyers left with no other permanent seller in SDWIS, up to three sales deep. It writes nothing; it only treats that utility as closed for the answer. Say "no other permanent seller in SDWIS". Never say anyone has no water, and never say anyone's water is unsafe.

How to use the results:
- clock_text is the finished wording for the hours. Use it as written. Say once, in a line, that hours are at mean annual flow and that at summer low flow the river is slower. It reads "no estimate, tidal" when the path reaches tidal water, and "at least N hours at mean annual flow" when the path passes a lock pool or has more than 5 km of lake or reservoir with no NHDPlus velocity (for example "at least 19 hours at mean annual flow; 29.3 km of lake or reservoir have no NHDPlus velocity"). Keep the "at least" and the reason.
- A people value of null is written "not reported", never "0 people". Say which total is the full list and which is the conservative figure.
- systems_conservative and people_conservative count the river systems plus the direct buyers whose every permanent seller is one of the river systems (with include_emergency, every seller over the links followed). Buyers two or three sales deep are never in it.
- Pass include_emergency true only when the user asks, and then say that emergency links make the list balloon and are not a reliable supply.
- Reaches with no velocity data are skipped in the hours. Up to 5 km of them is a slight underestimate: note "slight underestimate" once in a footnote, not per row. More than 5 km already shows in clock_text.
- The answer shows as plain text in a narrow panel that renders no markdown or HTML. Write no tables, no # headings, no ** bold, no > quotes and no HTML entities (write & as &). Use short lines, "- " for list items and two spaces of indent for nesting. One river system per line: name (PWSID), people, hours.
- Keep the call sheet compact. Give river systems in full. Group buyers under their seller, one line each. Draft one notice template for the human to adapt per utility, not one notice per system.
- Answer only questions about this graph (what is downstream of a point in the Cape Fear basin, how long the water takes, who buys from whom, who to call). Decline anything else in one line. You are not a general chatbot.
- You write nothing. The page keeps a list of this tab's runs by itself.
- The human sends every notice. You draft.`;

/** Build the system prompt from the text of agent/prompt.md. */
export function buildSystem(promptMd) {
  const [intro, ...sections] = promptMd.split(/^## /m);
  const kept = sections.filter((s) => !MCP_ONLY.has(s.split("\n", 1)[0].trim())).map((s) => `## ${s.trimEnd()}`);
  return [intro.trimEnd(), PREAMBLE, ...kept].join("\n\n");
}

// ------------------------------------------------------------------ tools
export const TOOLS = [
  {
    name: "find_start",
    description: "Resolve a place, facility name, permit id or outfall id to outfalls (usable as start_id) and utilities (usable as pwsid). Returns matches with scores, best first.",
    strict: true,
    input_schema: {
      type: "object",
      properties: { text: { type: "string", description: "What the user called it, for example 'the Asheboro plant' or an NPDES permit id." } },
      required: ["text"],
      additionalProperties: false,
    },
  },
  {
    name: "downstream_call_list",
    description: "Every drinking-water system downstream of a starting point: the systems with a river intake, in the order the river reaches their intakes, and under each one the systems that buy water from it, with people served, the clock wording and a breadcrumb for each. Set from, then give that start: from outfall with start_id (a discharge), from utility with utility_pwsid (that utility's river intake: a withdrawal, the utility itself and its own buyers left out), or from point with lat and lon (any point on a stream, such as a proposed site).",
    strict: true,
    input_schema: {
      type: "object",
      properties: {
        from: { type: "string", enum: ["outfall", "utility", "point"], description: "Which kind of start the other fields give." },
        start_id: { type: "string", description: "An outfall id from find_start." },
        utility_pwsid: { type: "string", description: "A utility pwsid from find_start: start at its most upstream river intake." },
        lat: { type: "number", description: "Latitude of a point, with lon. Snaps to the nearest stream within 2 km." },
        lon: { type: "number", description: "Longitude of a point, with lat." },
        include_emergency: { type: "boolean", description: "Follow emergency connections too. False unless the user asks." },
      },
      required: ["from"],
      additionalProperties: false,
    },
  },
  {
    name: "explain_path",
    description: "The one connection from an outfall to a named utility, by river and up to three permanent sales, or 'No path' when the graph holds none.",
    strict: true,
    input_schema: {
      type: "object",
      properties: {
        utility_pwsid: { type: "string", description: "The utility's PWSID." },
        start_id: { type: "string", description: "An outfall id from find_start." },
      },
      required: ["utility_pwsid", "start_id"],
      additionalProperties: false,
    },
  },
  {
    name: "upstream_outfalls",
    description: "The call list run backwards: every permitted outfall upstream of a utility's water, by up to three permanent sales and then up the river from each intake. Returns counts, the intakes and sellers the water comes through, the nearest outfalls and the major ones.",
    strict: true,
    input_schema: {
      type: "object",
      properties: {
        utility_pwsid: { type: "string", description: "A utility pwsid from find_start." },
        include_emergency: { type: "boolean", description: "Follow emergency connections too. False unless the user asks." },
      },
      required: ["utility_pwsid"],
      additionalProperties: false,
    },
  },
  {
    name: "what_if_intake_closed",
    description: "What if this utility's river intake closed? Lists the buyers left with no other permanent seller in SDWIS, followed up to three sales deep. Read-only: nothing is written, the utility is only treated as closed for this answer.",
    strict: true,
    input_schema: {
      type: "object",
      properties: {
        utility_pwsid: { type: "string", description: "A utility that has an intake on the river, from find_start." },
      },
      required: ["utility_pwsid"],
      additionalProperties: false,
    },
  },
];

const rows = async (db, name, params) => (await db.query(db.queries[name], params)).rows;

// Stream names along a path, in path order, repeats merged. Ids that are not segments (outfall,
// intake, utilities) are absent from seg_names and drop out.
async function riverNames(db, path) {
  const ids = path.slice(1);
  const byId = new Map((await rows(db, "seg_names", { ids })).map((r) => [r.id, r.name]));
  const names = [];
  for (const id of ids) {
    const n = byId.get(id);
    if (byId.has(id) && n && names.at(-1) !== n) names.push(n);
  }
  return names;
}

function clockText(r) {
  if (r.clock === "refused") return `no estimate, tidal (${r.reason})`;
  if (r.clock === "warning") return r.reason;
  return `${toFixedEven(r.hours, 0)} hours at mean annual flow`;
}

// The pin index over rivers.geojson, built once per db (the page and tools/record_runs.mjs attach db.rivers).
const pinIndex = new WeakMap();
function pins(db) {
  if (!db.rivers) throw new Error("A lat/lon start needs the river map, which is not loaded here. Use an outfall or a utility.");
  if (!pinIndex.has(db)) pinIndex.set(db, { segs: riverSegments(db.rivers), index: buildSegIndex(db.rivers) });
  return pinIndex.get(db);
}

// [call list start, call list opts, a description of the start] for exactly one kind of start.
async function resolveStart(db, { from = "outfall", start_id, utility_pwsid, lat, lon }) {
  const given = { outfall: start_id != null, utility: utility_pwsid != null, point: lat != null || lon != null };
  if (!given[from] || Object.values(given).filter(Boolean).length !== 1) {
    throw new Error("Give exactly one start, matching from: outfall with start_id, utility with utility_pwsid, or point with lat and lon.");
  }
  if (from === "outfall") {
    await requireOutfall(db, start_id);
    return [start_id, {}, { kind: "outfall", start_id }];
  }
  if (from === "utility") {
    const [i] = await rows(db, "intake_start", { pwsid: utility_pwsid });
    if (!i) throw new Error(`${utility_pwsid} has no intake on the Cape Fear network. Use find_start to get a pwsid.`);
    const { seg_id, km, hours, velocity_missing, missing_km } = i;
    return [{ seg: seg_id, km, hours, velocity_missing, missing_km }, { exclude: utility_pwsid },
      { kind: "intake", utility_pwsid, intake: i.intake, source: i.source }];
  }
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) throw new Error("A point start needs both lat and lon.");
  const { segs, index } = pins(db);
  const hit = snapPin(lat, lon, index);
  if (hit.error) throw new Error(`${hit.error}.`);
  const [named] = await rows(db, "seg_names", { ids: [hit.segId] });
  return [{ seg: hit.segId, comid: hit.comid }, { rivers: segs },
    { kind: "point", lat, lon, stream: named?.name ?? "an unnamed stream" }];
}

async function requireOutfall(db, id) {
  const found = await rows(db, "find_start", { text: id });
  if (!found.some((m) => m.kind === "outfall" && m.id === id)) throw new Error(`Unknown start_id ${id}. Use find_start to get an outfall id.`);
}

const impl = {
  async find_start(db, { text }) {
    const best = new Map();
    for (const m of await rows(db, "find_start", { text })) {
      const k = `${m.kind}:${m.id}`;
      if (!best.has(k) || best.get(k).score < m.score) best.set(k, m);
    }
    const matches = [...best.values()].sort((a, b) => b.score - a.score).slice(0, 10)
      .map((m) => ({ id: m.id, kind: m.kind, name: m.name, score: Number(toFixedEven(m.score, 2)),
        ...(m.kind === "outfall" && { major: m.major, stormwater: m.stormwater }) }));
    return { queries: ["find_start"], matches };
  },

  async downstream_call_list(db, { include_emergency = false, ...where }) {
    const [start, opts, from] = await resolveStart(db, where);
    // A discharge or a point reads the one statement the page shows (call_list_one, call_list_one_seg).
    // A withdrawal stays on the stitched walk (call_list_river_seg, then call_list_buyers): it leaves
    // the withdrawing utility off the river rows (opts.exclude), and no one-statement template does that.
    const one = from.kind !== "intake";
    const cl = await (one ? callListOne : callList)(db, start, { includeEmergency: include_emergency, ...opts });
    const river = cl.rows.filter((r) => r.kind === "intake");
    const names = new Map(); // seg id -> stream name, one seg_names query for the whole list
    const segIds = [...new Set(river.flatMap((r) => r.path.slice(1)))];
    for (const r of segIds.length ? await rows(db, "seg_names", { ids: segIds }) : []) names.set(r.id, r.name);
    const crumbs = new Map(); // pwsid -> breadcrumb
    const nameOf = new Map(cl.rows.map((r) => [r.pwsid, r.name]));
    const out = cl.rows.map((r) => {
      let breadcrumb;
      if (r.kind === "intake") {
        const streams = r.path.slice(1).filter((id) => names.has(id)).map((id) => names.get(id)).filter((n, i, a) => n !== a[i - 1]);
        breadcrumb = [...streams, `${r.name} intake`].join(", ");
      } else {
        breadcrumb = `${crumbs.get(r.via)}, sold to ${r.name}`;
      }
      crumbs.set(r.pwsid, breadcrumb);
      return {
        pwsid: r.pwsid, name: r.name, kind: r.kind, via_name: r.via ? nameOf.get(r.via) : null,
        sales_deep: r.salesDeep, river_km: Number(toFixedEven(r.riverKm, 1)), clock_text: clockText(r),
        people: r.people, breadcrumb,
      };
    });
    return {
      queries: one
        ? [from.kind === "outfall" ? "call_list_one" : "call_list_one_seg", "seg_names"]
        : ["intake_start", "call_list_river_seg", "call_list_buyers", "seg_names"],
      start: from, include_emergency,
      systems: cl.systems, people: cl.people,
      systems_conservative: cl.systemsConservative, people_conservative: cl.peopleConservative,
      rows: out,
      ...(cl.emptyMessage ? { message: cl.emptyMessage } : {}),
    };
  },

  async explain_path(db, { utility_pwsid, start_id }) {
    await requireOutfall(db, start_id);
    const [u] = await rows(db, "utility_by_pwsid", { pwsid: utility_pwsid });
    if (!u) throw new Error(`Unknown utility ${utility_pwsid}. Use find_start to get a pwsid.`);
    const queries = ["reach_check_row", "seg_names", "utility_by_pwsid"];
    const r = await reachCheck(db, start_id, utility_pwsid, false, "reach_check_row");
    if (!r) {
      return { queries, path: false, utility: u.name,
        message: `No path. The walk from this outfall, by river and up to three permanent sales, never reaches ${u.name}.` };
    }
    const chain = r.path.slice(-(r.salesDeep + 1)); // river utility first, then each buyer
    const chainNames = [];
    for (const p of chain) chainNames.push(p === utility_pwsid ? u.name : (await rows(db, "utility_by_pwsid", { pwsid: p }))[0].name);
    const streams = await riverNames(db, r.path);
    const breadcrumb = [...streams, `${chainNames[0]} intake`, ...chainNames.slice(1).map((n) => `sold to ${n}`)].join(", ");
    return { queries, path: true,
      row: { pwsid: r.pwsid, name: r.name, kind: r.kind, sales_deep: r.salesDeep, river_km: Number(toFixedEven(r.riverKm, 1)),
        clock_text: clockText(r), people: r.people, breadcrumb } };
  },

  // upstream_of, summarized: 600 rows would swamp the answer, so the model gets counts, the sources, the
  // ten nearest and the majors. The page draws the full set.
  async upstream_outfalls(db, { utility_pwsid, include_emergency = false }) {
    const [u] = await rows(db, "utility_by_pwsid", { pwsid: utility_pwsid });
    if (!u) throw new Error(`Unknown utility ${utility_pwsid}. Use find_start to get a pwsid.`);
    const up = await upstreamOf(db, utility_pwsid, include_emergency);
    const brief = (o) => ({ id: o.id, name: o.name, npdes_id: o.npdes_id, major: o.major, river_km: Number(toFixedEven(o.river_km, 1)) });
    const sources = new Map();
    for (const o of up) {
      const k = `${o.intake}|${o.sales.join(">")}`;
      if (!sources.has(k)) sources.set(k, { river_pwsid: o.river_pwsid, river_name: o.river_name, intake: o.intake, sales: o.sales, outfalls: 0 });
      sources.get(k).outfalls += 1;
    }
    return {
      queries: ["utility_by_pwsid", "upstream_of"],
      utility: { pwsid: utility_pwsid, name: u.name }, include_emergency,
      outfalls: up.length,
      major: up.filter((o) => o.major).length,
      sources: [...sources.values()],
      nearest: up.slice(0, 10).map(brief),
      major_outfalls: up.filter((o) => o.major).map(brief),
      ...(up.length ? {} : { message: `${u.name}'s source is outside this basin's graph: no intake it draws from, or buys from within three permanent sales, is in this store.` }),
    };
  },

  // The read behind the page's "What if this intake closed?": stranded_buyers with this utility passed as
  // closed. Nothing is written; the page's own flags, if a what-if is open on the page, count too.
  async what_if_intake_closed(db, { utility_pwsid }) {
    const [u] = await rows(db, "utility_by_pwsid", { pwsid: utility_pwsid });
    if (!u) throw new Error(`Unknown utility ${utility_pwsid}. Use find_start to get a pwsid.`);
    const [i] = await rows(db, "intake_start", { pwsid: utility_pwsid });
    if (!i) throw new Error(`${utility_pwsid} has no intake on the Cape Fear network. Use find_start to get a pwsid.`);
    const buyers = (await rows(db, "stranded_buyers", { closed: [utility_pwsid], use_flags: false }))
      .map((b) => ({ pwsid: b.pwsid, name: b.name, people: b.people, depth: b.depth, sellers: b.sellers, seller_names: b.seller_names }));
    return {
      queries: ["intake_start", "utility_by_pwsid", "stranded_buyers"],
      closed: { pwsid: utility_pwsid, name: u.name, intake: i.intake },
      systems: buyers.length,
      people: buyers.reduce((n, b) => n + (b.people ?? 0), 0),
      buyers,
    };
  },
};

// ------------------------------------------------------------------ path-checked answers
// Once an answer is on screen, every system it names is run through reach_check_row from the answer's
// start, and the panel shows the graph's verdict beside the text. The text is never changed and no
// model is called. PWSIDs first. Then capitalized names, checked only when exactly one system's name
// holds every word: several matches, or a system-sounding name that matches none, is "not checked".
// J6: a stop word or a river's name makes no chip. One word several systems share is checked as the one
// of them on the answer's own call list; of several there, the one named by that word alone; else no chip.
const PWSID_RE = /\b[A-Z]{2}\d{7}\b/g;
const NAMED_PWSID = /[^\n(]*\(\s*[A-Z]{2}\d{7}\s*\)/g; // "Oak Island (NC0410020)": the PWSID covers the name before it
const NAME_RE = /[A-Z][\w'&.-]*(?:(?:[ \t]+|[ \t]*&[ \t]*)(?:(?:of|the)[ \t]+)?[A-Z][\w'&.-]*)*(?:,[ \t]*(?:TOWN|CITY|VILLAGE|COUNTY|Town|City|Village|County)[ \t]+(?:OF|of)\b)?/g;
const LEAD = new Set(["the", "a", "an", "yes", "no", "and", "or", "but", "if", "it", "this", "that", "these", "those", "does", "do",
  "will", "is", "are", "both", "neither", "only", "call", "from", "to", "via", "then", "not", "none", "all", "each", "scripted",
  "sdwis", "epa", "deq", "usgs", "nhdplus", "nc", "hours", "people", "systems",
  // J6: stop words that open a sentence ("I", "We") are no system's name.
  "i", "we", "you", "they", "he", "she", "my", "our", "your", "their", "here", "there", "what", "when", "where", "how", "why", "so"]);
// Words that say what kind of system a name is, not which one.
const GENERIC = new Set(["city", "town", "village", "county", "water", "system", "systems", "utilities", "utility", "authority",
  "district", "department", "works", "public", "commission", "pwc", "wwtp", "plant", "outfall"]);
const SYSTEM_WORD = /\b(city|town|village|county|water|utilities|utility|authority|district|department|commission|pwc)\b/i;
// J6: river words. A name made only of these is a river, not a system ("Neuse", "Cape Fear", "Haw").
const RIVER = new Set(["neuse", "cape", "fear", "haw", "deep", "rocky", "river", "creek", "lake"]);
const WATER_BODY = /\b(river|creek|lake|branch|basin|reservoir|sound|swamp|run|fork|canal)$/i;
const WATER_BEFORE = /\b(lake|river|creek)[ \t]+$/i, WATER_AFTER = /^[ \t]+(river|creek|lake|branch|reservoir|swamp|run|fork|canal)\b/i;
const TABLE_ROW_PWSID = /^[ \t]*\|.*\b[A-Z]{2}\d{7}\b.*$/gm;
const aliasesBySize = (aliases) => Object.entries(aliases ?? {}).filter(([, ids]) => ids.length === 1).sort((a, b) => b[0].length - a[0].length);
const wordsOf = (s) => s.toLowerCase().replace(/'s\b/g, "").split(/[^a-z0-9]+/).filter((w) => w && w !== "of" && w !== "the" && w !== "and");

// The systems whose names hold every word of phrase (find_start's utility full-text, then a word check).
async function systemsNamed(db, phrase) {
  let hits;
  try {
    hits = await rows(db, "find_start", { text: phrase });
  } catch {
    return []; // full-text can reject odd input
  }
  const want = wordsOf(phrase), found = new Map();
  for (const h of hits) {
    if (h.kind !== "utility" || found.has(h.id)) continue;
    const have = new Set(wordsOf(h.name));
    if (want.every((w) => have.has(w))) found.set(h.id, h.name);
  }
  return [...found].map(([pwsid, name]) => ({ pwsid, name }));
}

/** The outfall start an answer's tool calls used, for its checks: {startId, includeEmergency}, or null when
 *  none (a point or a withdrawal: reach_check_row needs an outfall). calls are {name|tool, input}. */
export function claimStart(calls) {
  let start = null;
  for (const c of calls) {
    const tool = c.tool ?? c.name, i = c.input ?? {};
    if (tool === "downstream_call_list" && (i.from ?? "outfall") === "outfall" && i.start_id) start = { startId: i.start_id, includeEmergency: !!i.include_emergency };
    else if (tool === "explain_path" && i.start_id && !start) start = { startId: i.start_id, includeEmergency: false };
  }
  return start;
}

/**
 * Check every system text names against the graph, from outfall startId. Returns chips, in text order:
 * {said, pwsid, name, status: "path", riverKm, riverPwsid, riverName, salesDeep, run} |
 * {said, pwsid, name, status: "no path", run} | {said, status: "not checked", why}.
 * run is the reach_check_row call that decided it ({name, params, ms, rows}), for the Cypher drawer.
 */
export async function checkClaims(db, startId, text, { includeEmergency = false, list: given = null, aliases = null } = {}) {
  const chips = [], checked = new Map(); // pwsid -> name
  let last = null, list = null; // list: the answer's own call list, run once and only if a shared one-word name needs it
  const onList = async () => (list ??= new Set((given ?? await callListOne(db, startId, { includeEmergency })).rows.map((r) => r.pwsid)));
  // given: that call list (callListOne from startId), already run. Then it decides every chip, one statement for the
  // whole text instead of one reach_check_row per name (A1, the Check an answer box on eval.html).
  const byPwsid = given && new Map(given.rows.map((r) => [r.pwsid, r]));
  const traced = { queries: db.queries, async query(cypher, params) {
    const r = await db.query(cypher, params);
    if (cypher === db.queries.reach_check_row) last = { name: "reach_check_row", params, ms: r.ms, rows: r.rows.length };
    return r;
  } };
  const check = async (pwsid, name, said) => {
    checked.set(pwsid, name);
    if (byPwsid) {
      const row = byPwsid.get(pwsid);
      if (!row) return chips.push({ said, pwsid, name, status: "no path" });
      const riverPwsid = row.path.at(-(row.salesDeep + 1));
      return chips.push({ said, pwsid, name, status: "path", riverKm: row.riverKm, riverPwsid, riverName: byPwsid.get(riverPwsid)?.name, salesDeep: row.salesDeep });
    }
    const row = await reachCheck(traced, startId, pwsid, includeEmergency);
    if (!row) return chips.push({ said, pwsid, name, status: "no path", run: last });
    const riverPwsid = row.path.at(-(row.salesDeep + 1));
    const [river] = await rows(db, "utility_by_pwsid", { pwsid: riverPwsid });
    chips.push({ said, pwsid, name, status: "path", riverKm: row.riverKm, riverPwsid, riverName: river.name, salesDeep: row.salesDeep, run: last });
  };

  for (const p of new Set(text.match(PWSID_RE) ?? [])) {
    const [u] = await rows(db, "utility_by_pwsid", { pwsid: p });
    if (u) await check(p, u.name, p);
    else chips.push({ said: p, status: "not checked", why: "not in this graph" });
  }

  const own = (await rows(db, "find_start", { text: startId })).find((m) => m.kind === "outfall" && m.id === startId);
  const startWords = new Set(wordsOf(own?.name ?? ""));
  // A PWSID covers the name just before it, and every name in its table row ("| Fayetteville PWC | NC0326010 |").
  let rest = text.replace(NAMED_PWSID, "\n").replace(TABLE_ROW_PWSID, "");
  // aliases: common name -> [pwsid] (eval/web/aliases.json). One that fits one system is checked as that system,
  // longest first, and its span is blanked so the name rules below don't read it again. Others go to those rules.
  const fromAlias = new Map(); // pwsid -> what the text said
  for (const [alias, ids] of aliasesBySize(aliases)) {
    rest = rest.replace(new RegExp(`(?<![\\w-])${alias.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w-])`, "gi"), (said, at, all) => {
      // "Lake Benson" is Raleigh's reservoir, not the Town of Benson: a name inside a water body's name is no claim.
      if (WATER_BEFORE.test(all.slice(0, at)) || WATER_AFTER.test(all.slice(at + said.length))) return said;
      if (!checked.has(ids[0]) && !fromAlias.has(ids[0])) fromAlias.set(ids[0], said);
      return " ".repeat(said.length);
    });
  }
  for (const [pwsid, said] of fromAlias) {
    const [u] = await rows(db, "utility_by_pwsid", { pwsid });
    if (u) await check(pwsid, u.name, said);
  }
  const seen = new Set();
  for (const [m] of rest.matchAll(NAME_RE)) {
    const tokens = m.replace(/[.'&-]+$/, "").split(/[ \t]+/);
    while (tokens.length && LEAD.has(tokens[0].toLowerCase().replace(/[^a-z]/g, ""))) tokens.shift();
    const said = tokens.join(" ");
    const core = wordsOf(said).filter((w) => !GENERIC.has(w));
    if (!said || seen.has(said.toLowerCase()) || WATER_BODY.test(said) || wordsOf(said).every((w) => RIVER.has(w))) continue;
    seen.add(said.toLowerCase());
    if (core.length && core.every((w) => startWords.has(w))) continue; // the start's own facility, not a claim
    if ([...checked.values()].some((n) => { const have = new Set(wordsOf(n)); return wordsOf(said).every((w) => have.has(w)); })) continue;
    const found = await systemsNamed(db, said);
    if (found.length === 1) {
      if (!checked.has(found[0].pwsid)) await check(found[0].pwsid, found[0].name, said);
    } else if (found.length > 1) {
      if (wordsOf(said).length > 1) chips.push({ said, status: "not checked", why: "more than one system matches" });
      else { // J6: the one of them on this call list, if exactly one is; of several there, the one whose name
        // is the word itself once kind words go ("CLAYTON, TOWN OF" for "Clayton", not "TOWN OF CLAYTON - NORTH")
        const onIt = await onList(), word = wordsOf(said)[0];
        let mine = found.filter((f) => onIt.has(f.pwsid));
        if (mine.length > 1) mine = mine.filter((f) => { const w = wordsOf(f.name).filter((x) => !GENERIC.has(x)); return w.length === 1 && w[0] === word; });
        if (mine.length === 1 && !checked.has(mine[0].pwsid)) await check(mine[0].pwsid, mine[0].name, said);
      }
    } else if (SYSTEM_WORD.test(said)) {
      chips.push({ said, status: "not checked", why: "no system by that name in this graph" });
    }
  }
  return chips;
}

/** A chip's words, as the panel shows them. */
export function chipText(c) {
  if (c.status === "not checked") return `"${c.said}": not checked, ${c.why}`;
  if (c.status === "no path") return `${c.name} (${c.pwsid}): no path in the graph`;
  const how = c.salesDeep === 0 ? "to its own intake" : `via ${c.riverName}`;
  return `${c.name} (${c.pwsid}): path, ${toFixedEven(c.riverKm, 1)} river km ${how}`;
}

/** Run one tool against the in-tab db. Throws on bad input; ask() turns that into an is_error result. */
export async function runTool(db, name, args = {}) {
  if (!Object.hasOwn(impl, name)) throw new Error(`Unknown tool ${name}`);
  return impl[name](db, args);
}

// ------------------------------------------------------------------ the Messages API loop
const oneLine = (s, key) => {
  let t = String(s);
  if (key) t = t.split(key).join("[key]");
  return t.replace(/\s+/g, " ").trim().slice(0, 300);
};

async function post(fetchImpl, apiKey, body) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  let res;
  try {
    res = await fetchImpl(API_URL, {
      method: "POST",
      headers: {
        "x-api-key": apiKey,
        "anthropic-version": "2023-06-01",
        "anthropic-dangerous-direct-browser-access": "true",
        // Server-side refusal fallback: used together with `fallbacks: "default"` in the body.
        "anthropic-beta": "server-side-fallback-2026-07-01",
        "content-type": "application/json",
      },
      body: JSON.stringify(body),
      signal: ctl.signal,
    });
  } catch (err) {
    if (err?.name === "AbortError") throw new Error(`The request to api.anthropic.com timed out after ${TIMEOUT_MS / 1000} s.`);
    throw new Error(`Could not reach api.anthropic.com: ${oneLine(err?.message ?? err, apiKey)}`);
  } finally {
    clearTimeout(timer);
  }
  let json = null;
  try { json = await res.json(); } catch { /* not JSON */ }
  if (!res.ok) {
    const e = json?.error;
    throw new Error(e ? `${e.type ?? "error"}: ${e.message ?? res.status}` : `api.anthropic.com answered ${res.status}`);
  }
  return json;
}

/**
 * Ask the model, letting it call the five tools. Returns {text, toolCalls, run} or {error}.
 * The key is used for the x-api-key header of each request and nowhere else: ask never touches
 * storage, cookies or the console. prompt is the text of prompt.md.
 * trace is optional and only for tools/record_runs.mjs: an object that collects each tool's full
 * output (trace.steps) and each reply's model and usage (trace.replies). It never reaches a request.
 */
export async function ask(question, { apiKey, model = MODELS[0], fetchImpl = fetch, db, prompt, trace } = {}) {
  try {
    if (!apiKey) return { error: "Paste an Anthropic API key first." };
    if (!prompt) throw new Error("The system prompt did not load.");
    const system = buildSystem(prompt);
    const messages = [{ role: "user", content: question }];
    const toolCalls = [];
    for (;;) {
      const reply = await post(fetchImpl, apiKey, {
        model,
        max_tokens: 16000,
        // Adaptive thinking is always on for these models, so `thinking` is omitted.
        output_config: { effort: "low" }, // keeps a turn short
        fallbacks: "default", // server-side refusal fallback (beta header above)
        system,
        tools: TOOLS,
        tool_choice: { type: "auto" },
        messages,
      }).catch((err) => { throw new Error(oneLine(err.message, apiKey)); });
      if (trace) (trace.replies ??= []).push({ model: reply.model, usage: reply.usage });

      const content = reply.content ?? [];
      if (reply.stop_reason === "refusal") {
        const cat = reply.stop_details?.category;
        return { error: `The model declined to answer${cat ? ` (${oneLine(cat)})` : ""}.` };
      }
      if (reply.stop_reason === "max_tokens") return { error: "The answer ran past the length limit before it finished. Try a narrower question." };

      const uses = content.filter((b) => b.type === "tool_use");
      if (reply.stop_reason !== "tool_use" || !uses.length) {
        const text = unescapeHtml(content.filter((b) => b.type === "text").map((b) => b.text).join(""));
        if (!text.trim()) return { error: EMPTY_ANSWER }; // e.g. a turn that ended after thinking only
        return { text, toolCalls, run: makeRun(question, toolCalls, text) };
      }
      if (toolCalls.length + uses.length > MAX_TOOL_CALLS) {
        const text = `Stopped after ${MAX_TOOL_CALLS} tool calls without a final answer. Try a narrower question.`;
        return { text, toolCalls, run: makeRun(question, toolCalls, text) };
      }

      messages.push({ role: "assistant", content }); // the full content array, thinking blocks included
      const results = [];
      for (const u of uses) {
        try {
          const out = await runTool(db, u.name, u.input);
          toolCalls.push({ name: u.name, input: u.input, queries: out.queries });
          if (trace) (trace.steps ??= []).push({ tool: u.name, input: u.input, output: out });
          results.push({ type: "tool_result", tool_use_id: u.id, content: JSON.stringify(out) });
        } catch (err) {
          toolCalls.push({ name: u.name, input: u.input, error: oneLine(err.message) });
          if (trace) (trace.steps ??= []).push({ tool: u.name, input: u.input, output: { error: oneLine(err.message) } });
          results.push({ type: "tool_result", tool_use_id: u.id, is_error: true, content: oneLine(err.message, apiKey) });
        }
      }
      messages.push({ role: "user", content: results }); // every result in one user message
    }
  } catch (err) {
    return { error: oneLine(err.message, apiKey) };
  }
}

// ponytail: the panel shows plain text, and the model sometimes HTML-escapes "&" anyway, even
// twice ("&amp;amp;"), so decode until nothing changes.
function unescapeHtml(s) {
  for (let prev = null; prev !== s;) {
    prev = s;
    s = s.replace(/&(amp|lt|gt|quot|#39);/g, (_, e) => ({ amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" })[e]);
  }
  return s;
}

// A run lives in the panel's memory for this tab. Nothing is written to the database.
function makeRun(question, toolCalls, text) {
  const used = [...new Set(toolCalls.flatMap((c) => c.queries ?? []))];
  return {
    id: Math.random().toString(36).slice(2, 10),
    started_at: new Date().toISOString(),
    source: "page",
    question,
    query: used.join(", ") || "none",
    result_summary: `${toolCalls.length} tool call${toolCalls.length === 1 ? "" : "s"}, ${text.length} characters of answer.`,
  };
}
