// GitHub Pages serves web/ under /first-call/, not /. These tests keep the page able to run there:
// no root-absolute paths, a workflow that uploads web/ and nothing else, and no file too large.
// The last test pins the numbers behind the README's hosted deep links.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join, relative } from "node:path";
import { openDb } from "../../web/db.js";
import { callListOne, riverSegments } from "../../web/calllist.js";
import { buildSegIndex, parseStart, snapPin } from "../../web/snap.js";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const read = (p) => readFileSync(join(ROOT, p));

function walk(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = join(dir, e.name);
    return e.isDirectory() ? walk(p) : [p];
  });
}
const webFiles = walk(join(ROOT, "web"));
const TEXT = /\.(html|js|mjs|css|json|geojson|md|txt|svg)$/;

test("no file under web/ references a root-absolute path, so the page runs under /first-call/", () => {
  // A quote, backtick or url( followed by /data, /vendor or /agent would resolve against the host root.
  const rootAbsolute = /(["'`]|url\()\/(data|vendor|agent)\b/;
  const texts = webFiles.filter((p) => TEXT.test(p));
  assert.ok(texts.length >= 10, `only ${texts.length} text files found under web/`);
  for (const p of texts) {
    const hit = readFileSync(p, "utf8").match(rootAbsolute);
    assert.equal(hit, null, `${relative(ROOT, p)} has a root-absolute path: ${hit?.[0]}`);
  }
  const html = read("web/index.html").toString();
  assert.equal(html.match(/\b(src|href)\s*=\s*["']\/(?!\/)/), null, "web/index.html has a root-absolute src or href");
  assert.equal(html.match(/\b(src|href)\s*=\s*["'](https?:)?\/\//), null, "web/index.html loads from another host");
});

test("the Pages workflow uploads web/ on a push to main, with no build step, no tests and no secrets", () => {
  const yml = read(".github/workflows/pages.yml").toString();
  assert.match(yml, /^on:\n {2}push:\n {4}branches: \[main\]$/m, "the workflow does not run on a push to main");
  assert.match(yml, /uses: actions\/upload-pages-artifact@v\d+\n\s+with:\n\s+path: web\n/, "the workflow does not upload web/");
  assert.match(yml, /uses: actions\/deploy-pages@v\d+/, "the workflow does not deploy");
  const steps = yml.replace(/^\s*#.*$/gm, "");
  assert.ok(!/secrets\./.test(steps), "the workflow reads a secret");
  assert.ok(!/^\s*-?\s*run:/m.test(steps), "the workflow has a run step: web/ needs no build, and tests need data/raw");
});

test("no single file under web/ exceeds 25 MB", () => {
  const LIMIT = 25 * 1024 * 1024;
  for (const p of webFiles) {
    const { size } = statSync(p);
    assert.ok(size <= LIMIT, `${relative(ROOT, p)} is ${(size / 1048576).toFixed(1)} MB`);
  }
});

test("the README's deep links: Asheboro 77 / 1,322,885, Chemours 14 / 452,109, the Lillington pin 33 / 804,864, the Greensboro diesel pin 78 / 1,330,651, the Coats overflow pin 33 / 804,864", async () => {
  const geo = JSON.parse(read("web/data/rivers.geojson"));
  const rivers = riverSegments(geo);
  const db = await openDb({
    wasm: read("web/vendor/relate-wasm/relate_bg.wasm"),
    graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("web/data/queries.json")),
  });
  const { rows: outfalls } = await db.query("MATCH (o:Outfall) RETURN o.id AS id");
  const known = new Set(outfalls.map((r) => r.id));
  const index = buildSegIndex(geo);
  const open = async (param) => {
    const boot = parseStart(param, (id) => known.has(id));
    if (boot.kind === "outfall") return callListOne(db, boot.id, { rivers });
    assert.equal(boot.kind, "pin", `${param} is neither an outfall nor a pin`);
    const hit = snapPin(boot.lat, boot.lon, index);
    assert.equal(hit.error, undefined, `${param} did not snap`);
    return callListOne(db, { seg: hit.segId, comid: hit.comid }, { rivers });
  };
  const cases = [
    ["NC0026123001", 77, 1_322_885],
    ["NC0003573002", 14, 452_109],
    ["pin:35.405,-78.81", 33, 804_864],
    ["pin:36.08587,-79.79704", 78, 1_330_651], // North Buffalo Creek, Greensboro: the Nov 16, 2026 diesel spill
    ["pin:35.40662,-78.68063", 33, 804_864], // Coats: NC DEQ incident 202601886, a Nov 22, 2026 sewer overflow to Thorntons Creek
  ];
  for (const [param, systems, people] of cases) {
    const cl = await open(param);
    assert.equal(cl.systems, systems, `?start=${param} systems`);
    assert.equal(cl.people, people, `?start=${param} people`);
  }
  // The Coats route: the unnamed reach, Thorntons Creek, the Cape Fear, and Dunn's intake first.
  const coats = await open("pin:35.40662,-78.68063");
  const names = new Map(geo.features.map((f) => [f.properties.id, f.properties.name]));
  const first = coats.rows.find((r) => !r.salesDeep);
  assert.equal(first.pwsid, "NC0343010");
  const route = first.path.filter((s) => names.has(s)).map((s) => names.get(s) ?? "unnamed").filter((n, i, a) => n !== a[i - 1]);
  assert.deepEqual(route, ["unnamed", "Thorntons Creek", "Cape Fear River"]);
  // README, Starts: with "Include emergency connections" ticked, Coats is 94 / 1,781,440 (every E link, not only Harnett's from Dunn).
  const hit = snapPin(35.40662, -78.68063, index);
  const em = await callListOne(db, { seg: hit.segId, comid: hit.comid }, { rivers, includeEmergency: true });
  // #sales-mode on Coats: River only is the 7 river systems; water sales make it 33 (call_list_one_seg, $max_sales 0 and 3).
  const riverOnly = await callListOne(db, { seg: hit.segId, comid: hit.comid }, { rivers, maxSales: 0 });
  assert.deepEqual([riverOnly.systems, riverOnly.people], [7, 635_574]);
  assert.deepEqual(riverOnly.rows.map((r) => r.pwsid), coats.rows.filter((r) => r.kind === "intake").map((r) => r.pwsid));
  assert.deepEqual([em.systems, em.people], [94, 1_781_440]);
  const readme = read("README.md").toString();
  for (const [param] of cases) {
    assert.ok(readme.includes(`https://esbuilds.github.io/first-call/?start=${param}`), `the README has no hosted link for ?start=${param}`);
  }
});
