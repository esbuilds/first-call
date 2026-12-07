// web/judges.html (wave 5 D): every number on the page is recomputed here from the committed graph, through
// the link its row gives, so a number change that skips the page fails; every command on it appears verbatim
// in the README or in docs/, so the page can't drift from the docs a judge would read next.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { openDb } from "../../web/db.js";
import { callListOne, radiusContrast, reachCheck, toFixedEven } from "../../web/calllist.js";
import { checkAnswer, seedId } from "../../web/eval.js";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const read = (p) => readFileSync(join(ROOT, p), "utf8");
const html = read("web/judges.html");
const decode = (s) => s.replace(/<[^>]+>/g, "").replaceAll("&amp;", "&").replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&quot;", '"');

const rows = [...html.matchAll(/<tr id="([a-z]+)">([\s\S]*?)<\/tr>/g)].map(([, id, body]) => ({
  id,
  numbers: decode(body.match(/<span class="n">(.*?)<\/span>/)[1]).match(/\d[\d,.]*/g).map((x) => Number(x.replaceAll(",", ""))),
  href: decode(body.match(/<a href="([^"]+)"/)[1]),
}));
const commands = [...html.matchAll(/<div class="cmd"><code>([\s\S]*?)<\/code>/g)].map((m) => decode(m[1]));

const db = await openDb({
  wasm: readFileSync(join(ROOT, "web/vendor/relate-wasm/relate_bg.wasm")),
  graph: JSON.parse(read("web/data/graph.json")),
  queries: JSON.parse(read("web/data/queries.json")),
});
const params = (href) => new URLSearchParams(new URL(href, "http://x/").search);
const start = (href) => params(href).get("start");

// One function per row: the numbers that row's link gives, in the order the row states them.
const CHECKS = {
  anygraph: async (href) => {
    assert.equal(href, "./anygraph.html");
    // Bundles with a profile (nc-water reuses data/graph.json), each one the page offers. anygraph.js runs in a
    // browser, so it is read as text.
    const page = read("web/anygraph.js");
    const keys = readdirSync(join(ROOT, "web/data/examples")).filter((k) =>
      readdirSync(join(ROOT, "web/data/examples", k)).includes("profile.json"));
    for (const k of keys) assert.ok(page.includes(`"${k}"`), `anygraph.js does not offer ${k}`);
    return [keys.length];
  },
  relate: async (href) => { const cl = await callListOne(db, start(href)); return [cl.systems, cl.people]; },
  functionality: async (href) => {
    assert.equal(params(href).get("tour"), "1");
    assert.match(read("web/app.js"), /get\("tour"\) === "1"/, "app.js no longer reads ?tour=1");
    return [Object.keys(JSON.parse(read("web/data/sweep.json")).outfalls).length];
  },
  strike: async (href) => {
    const cut = params(href).get("cut");
    assert.equal(cut, "NC0351070>NC0343045");
    // The line beside the strike: Johnston Co-West's own Neuse River intake, and its permanent purchase from Raleigh.
    const { rows: own } = await db.query("MATCH (:Utility {pwsid: 'NC0351070'})-[:OPERATES]->(i:Intake) RETURN i.name AS name");
    assert.deepEqual(own.map((r) => r.name), ["NEUSE RIVER"]);
    const { rows: raleigh } = await db.query("MATCH (:Utility {pwsid: 'NC0351070'})-[b:BUYS_FROM]->(:Utility {pwsid: 'NC0392010'}) RETURN b.availability AS a");
    assert.deepEqual(raleigh.map((r) => r.a), ["P"]);
    const cl = await callListOne(db, start(href), { cut: [cut] }); // as app.js runs it
    return [cl.systems, cl.people];
  },
  notice: async (href) => {
    const { rows: named } = await db.query("MATCH (:Notice {id: 'deq-2026-07-22-asheboro'})-[:NAMED]->(u:Utility) RETURN u.pwsid AS pwsid");
    const river = new Set((await callListOne(db, start(href))).rows.filter((r) => r.kind === "intake").map((r) => r.pwsid));
    return [named.filter((r) => river.has(r.pwsid)).length, named.length];
  },
  docs: async (href) => {
    assert.equal(href, "https://github.com/esbuilds/first-call#readme");
    const { counts } = JSON.parse(read("web/data/graph.json"));
    return [counts.nodes, counts.relationships];
  },
  creativity: async (href) => { const rc = await radiusContrast(db, start(href)); return [rc.riverSystemsInRadius, rc.riverSystems]; },
  check: async (href) => {
    const seed = params(href).get("check"), data = JSON.parse(read("web/data/eval.json"));
    const r = data.rows.find((x) => seedId(x) === seed), outfall = data.events.find((e) => e.id === r.event).outfall;
    const c = await checkAnswer(db, outfall, r.words, JSON.parse(read("web/data/aliases.json")).aliases);
    return [c.path, c.path + c.none];
  },
  ai: async (href) => {
    assert.equal(await reachCheck(db, start(href), "NC0392010"), null, "Raleigh has a path");
    const oak = await reachCheck(db, start(href), "NC0410020");
    assert.equal(oak.via, "NC0410045", "Oak Island not through Brunswick County");
    return [Number(toFixedEven(oak.riverKm, 1))];
  },
};

test("judges page: every row's number is what its link gives from the committed graph", async () => {
  assert.deepEqual(rows.map((r) => r.id).sort(), Object.keys(CHECKS).sort(), "a row has no check, or a check has no row");
  for (const r of rows) assert.deepEqual(await CHECKS[r.id](r.href), r.numbers, `row ${r.id} (${r.href})`);
});

test("judges page: every command appears verbatim in the README or in docs/", () => {
  const docs = [read("README.md"), ...readdirSync(join(ROOT, "docs")).filter((f) => f.endsWith(".md")).map((f) => read(`docs/${f}`))].join("\n");
  assert.ok(commands.length >= 10, `only ${commands.length} commands found`);
  for (const c of commands) assert.ok(docs.includes(c), `not in README or docs/: ${c}`);
});

test("judges page: every link is the page itself, a deep link into it or the eval page, the README, docs/relate.md's Reported upstream, or the mark's icons", () => {
  for (const [, href] of html.matchAll(/href="([^"]+)"/g)) {
    if (href.startsWith("data:image/svg+xml,")) continue; // the inline favicon (tests/web/logo.test.mjs holds it to web/favicon.svg)
    assert.match(decode(href), /^(favicon-32\.png|apple-touch-icon\.png|\.\/((anygraph|eval)\.html)?(\?.*)?|https:\/\/github\.com\/esbuilds\/first-call(#readme|\/blob\/main\/docs\/relate\.md#reported-upstream))$/, href);
  }
});

test("judges page: the service worker keeps it for offline use", () => {
  assert.ok(read("web/sw.js").includes('"judges.html"'));
});
