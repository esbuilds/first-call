import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { esc } from "../../web/esc.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");

test("the page runs no Cypher of its own: the picker reads outfall_picker from the shared templates", () => {
  const app = read("web/app.js");
  assert.ok(!/MATCH \(|\bRETURN [a-z]/.test(app), "web/app.js holds Cypher text");
  assert.ok(app.includes("db.queries.outfall_picker"));
  assert.ok(JSON.parse(read("web/data/queries.json")).outfall_picker.startsWith("MATCH (o:Outfall) WHERE NOT o.stormwater"));
});

test("esc escapes the five HTML characters and stringifies null", () => {
  assert.equal(esc(`<b>"Tom's" & co</b>`), "&lt;b&gt;&quot;Tom&#39;s&quot; &amp; co&lt;/b&gt;");
  assert.equal(esc(null), "");
  assert.equal(esc(42), "42");
});

test("?start= opens an outfall, a pin snaps like a click, anything else falls back to the Asheboro story with its message", () => {
  const app = read("web/app.js");
  assert.ok(app.includes('parseStart(new URLSearchParams(location.search).get("start"), (id) => outfallById.has(id))'), "boot does not read ?start=");
  // Wave 11: no param, or Asheboro's own id, opens the finished list (the story plays on ?pace=slow, or one press away).
  assert.ok(app.includes("if (boot.kind === \"default\" || (boot.kind === \"outfall\" && boot.id === ASHEBORO)) {\n    show(ASHEBORO, { animate: SLOW && !tourAuto });"), "no param (or Asheboro's id) no longer opens the finished Asheboro list");
  assert.ok(app.includes("} else if (boot.kind === \"outfall\") {\n    show(boot.id);"), "a known id does not open its call list");
  assert.ok(app.includes("const hit = snapPin(boot.lat, boot.lon, segIndex);") && app.includes("if (hit.error) fallBack(hit.error);"), "a pin is not snapped at boot, or its error is dropped");
  assert.ok(app.includes("fallBack(`No outfall with id ${") && app.includes("in this graph. Search for one by name or permit ID`);"), "an unknown id has no error line");
  assert.ok(app.includes("status(`${message}. Showing the Asheboro story.`, true);") && app.includes("setStartParam(null, true);\n  show(ASHEBORO);"), "a fallback does not replace the bad link and show the Asheboro story with the message");
});

test("picking an outfall pushes ?start= onto history (fallback replaces), Back reopens it, and a pin drop writes its rounded point", () => {
  const app = read("web/app.js");
  assert.ok(app.includes("history[replace ? \"replaceState\" : \"pushState\"](null, \"\", url)"), "no pushState write");
  assert.ok(/addEventListener\("popstate", \(\) => \{[\s\S]*?openFromUrl\(\);/.test(app), "Back does not reopen the start in the address");
  assert.ok(app.includes("url.searchParams.set(\"start\", value)") && app.includes("url.searchParams.delete(\"start\")"));
  assert.ok(/function choose\(id\) \{[\s\S]*?setStartParam\(id\);\s*show\(id\);/.test(app), "search pick does not write the param");
  assert.ok(/const \{ lat, lon \} = roundPin\(e\.latlng\.lat, e\.latlng\.lng\);[\s\S]*?setStartParam\(pinParam\(lat, lon\)\);\s*show\(\{ seg: hit\.segId/.test(app), "pin drop does not write its rounded point");
});

test("the call list comes from one statement: call_list_one for an outfall, call_list_one_seg for a pin, and the drawer names them", () => {
  const app = read("web/app.js");
  assert.ok(app.includes("callListOne(traced, start,"), "show() does not use callListOne");
  assert.ok(!/\bcallList\(/.test(app), "the stitched callList still runs on the page");
  assert.ok(app.includes('({ pin: "call_list_one_seg", storm: "call_list_many" })[view?.kind] ?? "call_list_one"'), "the river tab does not switch to the pin or storm statement");
  assert.ok(!app.includes("call_list_buyers"), "the page still names the stitched buyers walk");
});

test("a row click and Check a system run reach_check_row, the statement that proves the row, with no key", () => {
  const app = read("web/app.js");
  assert.ok(app.includes('reachCheck(traced, view.start, r.pwsid, $("emergency").checked, "reach_check_row")'), "row click does not prove the row");
  assert.ok(app.includes('$("sheet").addEventListener("click"'), "rows have no click handler");
  assert.ok(app.includes("No path. This system is not reached from here by the river or by up to three sales."), "the fixed No path sentence changed");
  assert.ok(app.includes('findUtility(traced, text)'), "Check a system does not look the name up in the full-text index");
  assert.ok(!/api[._-]?key|x-api-key/i.test(app.replace(/ask-key|Anthropic/g, "")), "the row path touches a key");
});

test("the phone column is labelled as a public administrative contact from SDWIS, never as a duty line", () => {
  const app = read("web/app.js");
  const html = read("web/index.html");
  assert.ok(html.includes("<span>Public administrative contact (SDWIS)</span>"), "the phone column header is missing");
  assert.ok(html.includes(">Listed contacts, not emergency lines.</p>"), "the line under the list is missing");
  assert.ok(app.includes("no number on file"), "a missing number is not labelled");
  // The print header's "not duty lines" says the opposite, so only an unnegated "duty line" fails.
  for (const text of [app, html]) assert.ok(!/(?<!not )duty line|emergency number|after-hours/i.test(text), "a phone is called a duty or emergency line");
});

test("the print sheet: US letter, the warning labels kept, and the footer counts from graph.json", () => {
  const app = read("web/app.js");
  const html = read("web/index.html");
  assert.ok(html.includes("@page { size: letter;"), "no US letter page size");
  assert.ok(app.includes("`at least ${h} h <span"), "the at-least label lost its text");
  assert.ok(app.includes('`no estimate, <span class="ktag">tidal</span>`'), "the tidal label lost its text");
  // The counts come from the graph the page already loaded (db.js), so a cold load fetches graph.json once.
  assert.ok(read("web/db.js").includes("counts: graph.counts,") && app.includes("db.counts.nodes") && app.includes("db.counts.relationships"));
  assert.ok(!app.includes('getJson("data/graph.json")'), "the footer fetches graph.json a second time");
  assert.ok(app.includes('getJson("vendor/relate-wasm/package.json")') && app.includes("pkg.version"));
});

test("on a phone the contact moves under the name: five columns that fit 390 px, and the desktop grid is untouched", () => {
  const html = read("web/index.html");
  // The base grid, in markup order, is what the print sheet uses; the screen moves the phone ahead of the name (next test).
  assert.ok(html.includes(".cols, .sys > .rowline {\n  display: grid; grid-template-columns: 22px minmax(0, 1fr) 50px 88px 64px 118px; gap: 10px;"), "the desktop grid changed");
  const m = html.match(/@media screen and \(max-width: 560px\) \{([\s\S]*?)\n\}/);
  assert.ok(m, "no phone-width rule");
  const cols = m[1].match(/\.cols, \.sys > \.rowline \{ grid-template-columns: ([^;]+); gap: \d+px (\d+)px; \}/);
  assert.ok(cols, "the phone-width rule sets no columns");
  const fixed = cols[1].split(" ").filter((t) => /^\d+px$/.test(t)).map((t) => parseInt(t, 10));
  // 390 px less the sheet's 16 px padding each side; the name column must keep at least 90 px.
  assert.ok(fixed.length === 4 && fixed.reduce((a, b) => a + b, 0) + 4 * Number(cols[2]) + 90 <= 390 - 32, `fixed columns ${fixed} leave too little for the name`);
  assert.ok(m[1].includes(".cols span:nth-child(6), .rowline > :nth-child(6) { grid-column: 2 / -1; }"), "the contact does not move under the name");
  assert.ok(m[1].includes(".buyer > :nth-child(3) { grid-column: 1 / -1;"), "a buyer's contact does not move under its name");
});

test("on screen the name comes first, then the labelled number, then the figures, at 1440 and on a phone, and row 1 is labelled the first call", () => {
  const html = read("web/index.html");
  const screen = html.slice(html.indexOf("/* ===== The chart sheet"));
  // B5: the name is the 1fr column, the number second (its "Call" label is in the markup); narrower panes switch to the two-line rows by container query.
  assert.ok(screen.includes(".cols, .sys > .rowline { grid-template-columns: 22px minmax(130px, 1fr) 172px 44px 76px 60px; column-gap: 8px;"), "the screen grid does not put the name first");
  for (const [k, area] of [[2, "1 / 2"], [6, "1 / 3"], [5, "1 / 6"]]) assert.ok(screen.includes(`.rowline > :nth-child(${k}) { grid-area: ${area}; }`), `cell ${k} is not at ${area}`);
  const phone = screen.match(/@media screen and \(max-width: 560px\) \{([\s\S]*?)\n\}/);
  assert.ok(phone && phone[1].includes(".rowline > :nth-child(2) { grid-area: 1 / 2 / 2 / -1; }") && phone[1].includes(".rowline > :nth-child(6) { grid-area: 3 / 2 / 4 / -1; }"), "on a phone the name is not on the first line, or the number is not on its own line");
  assert.ok(read("web/app.js").includes('<span class="calllbl">ADMIN LINE</span>'), "the SDWIS number has no visible ADMIN LINE label");
  assert.ok(read("web/app.js").includes('<span class="calllbl">YOUR NUMBER</span>'), "your number has no visible YOUR NUMBER label");
});

test("the print sheet's People column holds a seven-character figure at print size, so it cannot run into the phone", () => {
  const html = read("web/index.html");
  const print = html.slice(html.indexOf("@media print {"));
  // Wave 11: a seventh, blank column after the phone ("Called / time / reached").
  const cols = print.match(/\.cols, \.sys > \.rowline \{ grid-template-columns: 14px minmax\(0, 1fr\) 36px 92px (\d+)px 138px 66px;/);
  const buyer = print.match(/\.buyer \{ grid-template-columns: minmax\(0, 1fr\) (\d+)px 138px 66px;/);
  const size = print.match(/\.rowline \.num \{ font-size: ([\d.]+)pt; \}/);
  assert.ok(cols && buyer && size, "the print grid or the print size of a row's figures is missing");
  // JetBrains Mono advances 0.6 em; pt to px is 96 / 72. "226,441" is seven characters.
  const need = 7 * 0.6 * Number(size[1]) * 96 / 72;
  assert.ok(Number(cols[1]) >= need, `People is ${cols[1]}px, "226,441" needs ${need}px`);
  assert.equal(buyer[1], cols[1], "a buyer's People column no longer lines up with the row above");
});

test("user-facing text has no em dashes and no banned words", () => {
  const banned = /\b(leverage|robust|seamless|comprehensive|actionable|delve|unlock|empower|elevate|landscape)\b/i;
  // A cited document's own title is a quote, not our wording (wave 12: Oak Island's 2017 plan).
  const titles = (t) => t.replaceAll("Comprehensive Land Use Plan", "");
  for (const p of ["web/app.js", "web/index.html", "web/calllist.js", "web/snap.js"]) {
    const text = titles(read(p));
    assert.ok(!text.includes("\u2014"), `${p} has an em dash`);
    assert.ok(!banned.test(text), `${p} has a banned word`);
  }
});

test("map tooltips escape data names", () => {
  const map = read("web/map.js");
  assert.ok(map.includes('import { esc } from "./esc.js"'));
  for (const raw of ["${p.utility}", "${p.name}", "bindTooltip(label"]) assert.ok(!map.includes(raw), raw);
});

test("What if this intake closed: a river row writes the flag in the tab, shows the stranded buyers, and undoes", () => {
  const app = read("web/app.js");
  assert.ok(app.includes("What if this intake closed?"), "the row has no what-if action");
  assert.ok(app.includes("db.queries.set_intake_closed") && app.includes("db.queries.stranded_buyers"), "the what-if does not run the shared templates");
  assert.ok(app.includes("QUERY_ORDER = [") && app.includes('"set_intake_closed", "stranded_buyers"'), "the drawer does not show the SET and the read");
  assert.ok(app.includes("no other permanent seller in SDWIS"), "the result wording is missing");
  assert.ok(app.includes("Undo"), "no undo");
  assert.ok(!/no water(?! system)/.test(app.slice(app.indexOf("// ---------------------------------------------------------------- what if"), app.indexOf("// Footer:"))), "the what-if says no water");
  assert.ok(app.includes("await closeIntake(") || app.includes("closeIntake("), "no close handler");
  assert.ok(/async function show\([\s\S]*?if \(closed\) await reopenIntake\(\)/.test(app), "a new start does not undo the flag, so the tab would keep it");
});

test("the page's stranded text uses no em dash or banned word", () => {
  const app = read("web/app.js").replaceAll("Comprehensive Land Use Plan", ""); // a cited document's own title
  assert.ok(!app.includes("—"));
  assert.ok(!/\b(leverage|robust|seamless|comprehensive|actionable|delve|unlock|empower|elevate|landscape)\b/i.test(app));
});

test("the right column at rest: the what-if shows only in an opened row, and the sweep folds to one line", () => {
  const html = read("web/index.html"), app = read("web/app.js");
  assert.ok(html.includes(".sys:not(:has(> .trail, > .whatif)) > .rowline .bt[data-whatif] { display: none; }"));
  const sweep = app.slice(app.indexOf("function renderSweep("), app.indexOf("async function toggleSweepMap("));
  assert.ok(sweep.includes('<details class="more"><summary>') && sweep.includes("</details>"), "the sweep sentence sits in a closed details");
});

test("a new start or toggle clears the Check a system answer, which was run for the previous one", () => {
  const app = read("web/app.js");
  const show = app.slice(app.indexOf("async function show("), app.indexOf("renderHead();", app.indexOf("async function show(")));
  assert.ok(show.includes('$("checkout").innerHTML = "";'), "show() must clear #checkout before drawing the new start");
});

test("Upstream from a tap: click only, upstream_of in the drawer, and the copy guardrail", () => {
  const app = read("web/app.js");
  const part = app.slice(app.indexOf("// ---------------------------------------------------------------- upstream from a tap"), app.indexOf("// ---------------------------------------------------------------- what if"));
  assert.ok(part.length > 0);
  assert.ok(part.includes("permitted outfalls upstream"), "the panel must say permitted outfalls upstream");
  assert.ok(part.includes("its source is outside this basin's graph"), "an empty result must read as outside this basin");
  assert.ok(!/nothing (is )?upstream/i.test(part), "never 'nothing upstream'");
  for (const w of [/pollut/i, /contamin/i, /harm/i, /fault/i, /unsafe/i, /blame/i, /source of /i]) assert.ok(!w.test(part), `upstream copy says ${w}`);
  assert.ok(part.includes('$("incident").hidden = true;'), "the upstream view hides the start's incident card, so no concentration sits beside the system's name");
  assert.equal(app.match(/upstreamOf\(/g).length, 1, "upstream_of runs from the click handler only, never on load");
  assert.ok(/document\.addEventListener\("click", \(e\) => \{\s*const up = e\.target\.closest\("\[data-upstream\]"\)/.test(app), "the upstream walk is a click");
  assert.ok(app.includes('"reach_check_row", "upstream_of",'), "the drawer has no upstream_of tab");
  assert.ok(app.includes('b.type = "button"') && app.includes('<button type="button" class="bt" data-downstream>'), "inside the Check a system form these buttons would submit it");
});

test("Basin sweep: sweep.json loads only after the first call list, the terms are defined, and the run is a click", () => {
  const app = read("web/app.js");
  const boot = app.slice(app.indexOf("let db, nc, rivers, intakes, utilities, outfalls, place, intakeById;"), app.indexOf("outfalls = (await db.query"));
  assert.ok(boot.length > 0 && !boot.includes("sweep"), "sweep.json must not load with the graph");
  assert.equal(app.match(/getJson\("data\/sweep\.json"\)/g).length, 1);
  assert.ok(/interactiveMs = [^\n]*\n\s*loadSweep\(\);/.test(app), "sweep.json loads once the first call list is interactive");
  const part = app.slice(app.indexOf("// ---------------------------------------------------------------- basin sweep"), app.indexOf("// ---------------------------------------------------------------- upstream from a tap"));
  for (const t of ["not stormwater-only", "permanent", "three", "active"]) assert.ok(part.includes(t), `the sweep sentence does not define "${t}"`);
  assert.ok(part.includes('title="'), "terms are defined on hover");
  assert.ok(part.includes("data-sweep-run") && part.includes("data-sweep-map"));
  assert.ok(!/leaderboard|worst|ranked/i.test(part), "a sentence and a layer, not a ranking");
  const html = read("web/index.html");
  assert.ok(html.includes('id="sweep"') && /\.sweep[^{]*\{/.test(html));
});

test("Plan tab: PROFILE runs on click only, never on the write template, and shows the engine's own names", () => {
  const app = read("web/app.js");
  assert.equal(app.match(/profile: true/g).length, 1, "one PROFILE call site");
  const part = app.slice(app.indexOf("// ---------------------------------------------------------------- plan tab"), app.indexOf("// ---------------------------------------------------------------- status"));
  assert.ok(part.includes("profile: true") && part.includes('closest("[data-view]")'), "PROFILE runs from the Plan click");
  assert.ok(part.includes("NO_PLAN") && /NO_PLAN = new Set\(\["set_intake_closed"\]\)/.test(part), "PROFILE would execute the SET");
  assert.ok(part.includes("n.operator") && part.includes("n.details") && part.includes("db_hits"), "operator names and numbers as returned");
  assert.ok(read("web/index.html").includes('id="qplan"'));
});

test("Storm mode: a box of major outfalls, the cap stated on screen, a hypothetical in plain words", () => {
  const app = read("web/app.js");
  const part = app.slice(app.indexOf("// ---------------------------------------------------------------- storm mode"), app.indexOf("// Outfall picker"));
  assert.ok(part.length > 0 && part.includes("o.major"), "storm sources are major outfalls");
  const head = app.slice(app.indexOf('} else if (view.kind === "storm") {'), app.indexOf('$("sheettitle")'));
  assert.ok(head.includes('starting ${n === 1 ? "point" : "points"}'), 'the header reads "N starting points"');
  const row = app.slice(app.indexOf('view.kind === "storm" ? `<small>'), app.indexOf("</small>` : \"\";", app.indexOf('view.kind === "storm" ? `<small>')));
  const words = (code) => code.replace(/\/\/[^\n]*/g, "").replace(/\b(?:r|cl\.rows\[0\])\.sources?\b|sources?:/g, ""); // copy, not identifiers
  for (const copy of [head, row, part]) assert.ok(!/\bsources?\b/i.test(words(copy)), "storm copy calls a plant a source; say starting point");
  assert.ok(head.includes("STORM_MAX") && head.includes("No event is modeled"), "the cap and the hypothetical are on screen");
  for (const w of [/pollut/i, /contamin/i, /harm/i, /fault/i, /unsafe/i, /spill/i]) assert.ok(!w.test(part + head), `storm copy says ${w}`);
  assert.ok(app.includes('"call_list_one_seg", "call_list_many",'), "the drawer shows call_list_many");
  assert.ok(read("web/map.js").includes("boxZoom.disable()"), "Shift-drag draws a storm box instead of zooming");
  assert.ok(read("web/index.html").includes('id="storm"'));
});

// The guided tour: seven stops in order, one Next in the caption card, and copy that passes the wording rules.
const tourPart = (app) => app.slice(app.indexOf("// ---------------------------------------------------------------- guided tour"), app.indexOf("// Boot: ?start=<id>"));
const tourLines = (part) => [...part.matchAll(/line: "([^"]+)"/g)].map((m) => m[1]);

test("the tour has seven stops, in order, each with the one line the caption shows", () => {
  const part = tourPart(read("web/app.js"));
  const lines = tourLines(part);
  assert.equal(lines.length, 7, "the tour needs exactly seven stop lines");
  const order = ["one Cypher statement", "The Plan tab", "Holly Springs buys its water from Harnett Regional Water", "Walking upstream from Oak Island", "Raleigh has no path", "Storm mode:", "Take one sale record away"];
  const at = order.map((k) => lines.findIndex((l) => l.includes(k)));
  assert.deepEqual(at, [0, 1, 2, 3, 4, 5, 6], "the stops are out of order or missing");
  assert.ok(part.includes("[[35.5, -80.3], [36.4, -78.8]]"), "the storm stop is not the upper-basin box");
  assert.ok(part.includes('$("sheet").querySelector(`[data-pwsid="${OAK}"] [data-upstream]`)'), "the upstream stop does not press Oak Island's button");
  assert.ok(part.includes('startStorm([[35.5'), "the storm stop does not call startStorm");
  assert.ok(part.includes('$("check").requestSubmit()') && part.includes('$("checkname").value = "Raleigh"'), "the check stop does not run Check a system");
  assert.ok(part.includes('$("asheboro").click()') && part.includes("[data-skip]"), "Start over does not return to the finished Asheboro list");
  assert.ok(!/MATCH \(|db\.query|traced\.query|reachCheck\(|upstreamOf\(/.test(part.replace(/\/\/[^\n]*/g, "")), "the tour runs queries of its own");
});

test("?tour=1 is the only way the tour starts on load, and it starts stop 1 once the story is done", () => {
  const app = read("web/app.js");
  const part = tourPart(app);
  assert.equal(app.match(/get\("tour"\)/g).length, 1, "the page reads ?tour in more than one place");
  assert.ok(part.includes('get("tour") === "1"'), "?tour is not read as exactly 1");
  assert.ok(/if \(stage === "done" && tourAuto\) \{\s*tourAuto = false;[\s\S]*?tourAdvance\(\)/.test(part), "the auto start is not tied to the finished story");
  assert.equal(part.match(/tourAdvance\(\);/g).length, 2, "a tour step runs from somewhere other than the Next click and the story's end");
  assert.ok(!/^(?!async function|function)\S.*tourAdvance\(\)/m.test(part), "tourAdvance runs at load");
});

test("the tour copy passes the wording rules: no source, no harm words, Oak Island as a buyer, upstream as permitted outfalls", () => {
  const part = tourPart(read("web/app.js"));
  const copy = [...tourLines(part), ...[...part.matchAll(/"(Next|Start over|Walk[^"]*)"/g)].map((m) => m[1])].join(" \n ");
  const code = part.replace(/\/\/[^\n]*/g, "");
  for (const line of tourLines(part)) {
    assert.ok(!line.includes("—") && !line.includes("–"), `a dash in: ${line}`);
    assert.ok(!/\b(leverage|unlock|empower|harness|elevate|robust|seamless|streamline|comprehensive|actionable|delve)\b/i.test(line), `banned word in: ${line}`);
    assert.ok(!/unsafe|contaminat|harm|fault|pollut|spill|sources?\b/i.test(line), `wording rule in: ${line}`);
    const words = line.split(/\s+/).length;
    assert.ok(words >= 8 && words <= 20, `about 15 words, got ${words}: ${line}`);
  }
  assert.ok(!/—|–/.test(code), "a dash in the tour code");
  assert.ok(!/\bsources?\b/i.test(code.replace(/\.sources?\b/g, "")), "the tour says source");
  const lead = tourLines(part).filter((l) => l.startsWith("Holly Springs")); // wave 12: the lead example
  assert.ok(lead.length === 1 && lead.every((l) => /downstream of|buys (its )?water from|people served/.test(l)), "Holly Springs copy is not a buyer or downstream line");
  assert.ok(tourLines(part)[3].includes("permitted outfalls upstream"), "the upstream stop does not say permitted outfalls upstream");
  assert.ok(tourLines(part)[5].includes("starting points"), "the storm stop does not say starting points");
  assert.ok(copy.includes("Start over") && copy.includes("Next"), "the button copy is missing");
  assert.ok(part.includes("`Start the ${TOUR.length}-step tour`"), "the finished card's button does not say what it starts");
});

test("the Next button is a real type=button in the caption, which is the page's live region", () => {
  const app = read("web/app.js");
  const html = read("web/index.html");
  assert.ok(app.includes('<button type="button" class="btn tour-next" data-tour-next'), "the Next button is not a type=button");
  assert.ok(html.includes('id="caption" aria-live="polite"'), "the caption is not a live region");
  assert.ok(app.includes('cap.insertAdjacentHTML("beforeend", `<div class="tour">'), "the strip is not inside the caption");
  assert.ok(app.includes('focus({ preventScroll: true })'), "focus is not given back to the rebuilt button");
  assert.ok(html.includes("#caption[data-tour] > p.line:not(.tour-line)"), "the beat's line is not hidden while the tour speaks");
});

// The Edit view: opening it runs nothing; only the Run and Plan buttons reach the guard; edited runs
// leave the shown statement, the runs record, the map and window.__firstCall alone.
const editPart = (app) => app.slice(app.indexOf("// ---------------------------------------------------------------- edit view"), app.indexOf("document.addEventListener(\"click\", (e) => {\n  const v = e.target.closest(\"[data-view]\")"));
const fnBody = (app, sig, next) => app.slice(app.indexOf(sig), app.indexOf(next, app.indexOf(sig)));

test("Edit view: opening it runs nothing; the guard is reached only from Run and Plan", () => {
  const app = read("web/app.js");
  const part = editPart(app);
  assert.ok(part.length > 0, "edit view section not found");
  const open = fnBody(app, "function showEdit()", "function editParams()");
  assert.ok(!/db\.(query|editRun)\(|runEdit\(|frame\(/.test(open), "showEdit calls the database or runs");
  // Wave 6 A: the guard runs in the Edit worker, never on the page's engine.
  assert.equal(app.match(/db\.editRun\(/g), null, "the page's engine runs edited text");
  assert.equal(read("web/edit-worker.js").match(/db\.editRun\(/g).length, 1, "one guard call site, in the worker");
  assert.ok(fnBody(app, "async function runEdit(", "$(\"qedit-run\")").includes("editCall("), "runEdit sends the edit to the worker");
  assert.ok(app.includes('$("qedit-run").addEventListener("click", () => runEdit(false));'));
  assert.ok(app.includes('$("qedit-plan").addEventListener("click", () => runEdit(true));'));
  assert.ok(/else if \(v\.dataset\.view === "edit"\) showEdit\(\);/.test(app), "the Edit button opens the view, it does not run");
  const keys = fnBody(app, 'for (const id of ["qedit-text", "qedit-params"])', "document.addEventListener(\"click\", (e) => {\n  const v");
  assert.ok(keys.includes("runEdit(false)") && keys.includes("e.ctrlKey || e.metaKey"), "Ctrl or Cmd+Enter runs the edit");
});

test("Edit view: an edited run never writes the page's records, the map, or the timing numbers", () => {
  const app = read("web/app.js");
  const part = editPart(app).replace(/\/\/[^\n]*/g, ""); // code only, not the comments
  for (const forbidden of ["traced", "runs.set", "pending", "__firstCall", "shownQuery =", "map.", "callList", "setView(\"plan\")"]) {
    assert.ok(!part.includes(forbidden), `the edit view touches ${forbidden}`);
  }
  assert.ok(!part.includes("PROFILE") || /\bprofile \}/.test(part), "PROFILE is passed through the guard, not built here");
  assert.ok(app.includes("planLines(r.plan)") && app.includes("function planLines(plan)"), "Plan reuses the plan tree renderer");
  assert.ok(app.includes("n.warnings.map(warnText)") && !app.includes("n.warnings.join("), "plan warnings are notification objects: shown by title and description, never [object Object]");
});

test("Edit view markup: the one-line note, the two fields, and the Edit button", () => {
  const html = read("web/index.html");
  assert.ok(html.includes('data-view="edit"') && html.includes('id="qedit"'));
  assert.ok(html.includes("Edits run read-only in this tab and change nothing."));
  assert.ok(html.includes('<textarea id="qedit-text"') && html.includes('<textarea id="qedit-params"'));
  assert.ok(/\.qedit textarea \{[^}]*font: 12\.5px\/1\.5 var\(--mono\)/.test(html), "the fields are monospace");
  const edit = html.slice(html.indexOf('id="qedit"'), html.indexOf('id="qedit-out"'));
  assert.ok(!/[—–]/.test(edit), "no dashes in the edit markup");
  assert.ok(!/\b(leverage|unlock|empower|harness|elevate|robust|seamless|streamline|comprehensive|actionable)\b/i.test(edit + html.slice(html.indexOf(".qedit {"), html.indexOf(".qedit th {") + 40)), "banned word in the edit copy");
});

test("one proof row: only Oak Island's sale from Brunswick County carries a public source, and it quotes the plan", () => {
  const app = read("web/app.js").toString();
  const block = app.slice(app.indexOf("const SALE_SOURCE = new Map(["), app.indexOf("function trailSteps"));
  assert.equal((block.match(/"NC\d{7}>NC\d{7}"/g) ?? []).length, 3, "three sale sources: Oak Island's, Johnston Co-West's and Holly Springs'");
  assert.ok(block.includes('"NC0343045>NC0351070"'), "Harnett Regional Water (seller) to Johnston Co-West (buyer)");
  assert.ok(block.includes('"NC0343045>NC0392050"'), "Harnett Regional Water (seller) to Holly Springs (buyer)");
  assert.ok(block.includes('"NC0410045>NC0410020"'), "Brunswick County (seller) to Oak Island (buyer)");
  assert.ok(block.includes("https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=04-10-020&year=2025"));
  assert.ok(block.includes('"Town of Oak Island contract with Brunswick County to supply all water needs."'), "the plan's own sentence, verbatim");
});

test("the first screen says what the page is for, and the finished card keeps the story one press away", () => {
  const app = read("web/app.js"), html = read("web/index.html");
  assert.ok(html.includes('<p class="purpose">For the duty officer with one hour to call downstream: each system downstream, in the order the river reaches its intake, and each system that buys from them.</p>\n      <p class="incline" id="incline" hidden></p>\n      <p class="answer-head"'), "no purpose line above the figures");
  assert.ok(html.includes('<p class="gloss">Relate is Neo4j\'s embedded graph database; here it runs inside this tab.</p>'), "no line on what Relate is");
  assert.ok(app.includes('<button type="button" class="bt" data-play>Play it step by step</button>') && /setCaption\("done", `\$\{playHead\(\)\}\n/.test(app), "the finished card has no Play it step by step");
  assert.ok(app.includes('if (e.target.closest("[data-play]") && view) show(view.start, { animate: true, at: { lat: view.lat, lon: view.lon } });'), "Play it step by step does not replay this start's story");
  // Wave 13 (cold judge 7 B7): a pick, a pin or a ?start= link opens finished; only Play (and ?pace=slow) walks it.
  assert.ok(app.includes("async function show(start, { animate = SLOW, at, reveal = false } = {}) {"), "a pick plays the walk-through by default");
});

test("the list prints and copies as a call sheet, its numbers dial, and its hours say their basis (wave 11)", () => {
  const app = read("web/app.js"), html = read("web/index.html");
  // The video's capture finds the button by this exact name.
  assert.ok(html.includes('<button type="button" class="bt" id="print-sheet">Print call sheet</button><button type="button" class="bt" id="copy-list">Copy list</button>'), "no Print call sheet and Copy list by the list");
  assert.ok(app.includes('addEventListener("beforeprint", fillPrintHead)') && app.includes("Phone numbers are SDWIS administrative contacts, not duty lines.") && app.includes("Hours at ${esc(hoursBasis(true))}"), "the printed sheet has no header");
  assert.ok(html.includes('.cols::after { content: "Called / time / reached"; }'), "the printed sheet has no column to note each call");
  assert.ok(app.includes('`<a class="phone" href="${telHref(r)}">'), "the numbers are not tel: links");
  assert.ok(html.includes('Hours<span class="wide">, <span id="hours-basis">mean annual flow</span></span>') && app.includes('$("hours-basis").textContent = hoursBasis(false);'), "the column header does not name the hours' basis");
  assert.ok(app.includes('["No.", "Buyer no.", "System", "PWSID", "Buys from", "People served", "River km", `Hours (${basis})`, "Phone (SDWIS contact)"].join("\\t")'), "Copy list has no header row with Buys from");
  assert.ok(app.includes('say("Diesel in North Buffalo Creek, Greensboro"') && app.includes('say("Sewer overflow to Thorntons Creek, Coats"'), "an incident preset does not name itself above the figures");
});

test("the Outfall 002 card: Eric's naming, the order's own words, two dates kept apart, one rerun (wave 12)", () => {
  const app = read("web/app.js"), html = read("web/index.html");
  // The menu and the headline describe the start; the company's name is the order's own, in its source line only.
  assert.ok(html.includes('<button class="btn" id="chemours" aria-pressed="false">Outfall 002, 2019 consent order</button>'), "no menu entry");
  assert.ok(app.includes('headline: "Outfall 002 under a 2019 NC consent order"') && app.includes('party: "The Chemours Company FC, LLC, Fayetteville Works"'));
  assert.ok(app.includes("Feb 25, 2019 Consent Order, ${esc(CASE_002.party)}</a>, paragraph 15."), "the source line does not name the order and its party");
  assert.ok(!/Chemours (Fayetteville|Company FC)/.test(html), "the company is named outside the source line");
  assert.ok(app.includes('quote: "Chemours shall provide notice to downstream public water utilities, DEQ, and Cape Fear River Watch within one (1) hour of knowledge of the condition.'), "the order is not quoted");
  assert.ok(app.includes('<p class="case-duty">"${esc(CASE_002.excerpt)}"</p>') && app.includes('paragraph 15. The order names no utilities; it has the company keep its own contact list, updated from DEQ.</p>') && app.includes("<summary>Paragraph 15's notice duty, in full</summary>"), "the excerpt, or the full duty one press in, is missing");
  assert.ok(app.includes('text: "October 6, 2017: a spill at the plant, described by NC DEQ on November 16, 2017"') && app.includes("<li>This list: the graph as of ${esc(dataDate())}</li>"), "the two dates are not kept apart");
  assert.ok(app.includes("Rerun the statement: river only, then with water sales") && app.includes("The river stops at the supplier") && app.includes("A sale record reaches the buyer"));
  assert.ok(!/ng\/L|GenX levels|not notified/.test(app), "a level or a notification claim on the page");
});

test("Oak Island's receipt: why the graph lists it, the town's own dated documents, and what the graph can't say (wave 12)", () => {
  const app = read("web/app.js");
  assert.ok(app.includes("Why it's on the list: the EPA SDWIS sale record, Brunswick County Water System to Oak Island, is the last step of the path above."));
  assert.ok(app.includes('label: "Town of Oak Island Comprehensive Land Use Plan, certified Feb 8, 2017, page 92"') && app.includes("OakIslandCompPlan_Cert8FEB2017.pdf#page=92"));
  assert.ok(app.includes("The water source is treated ground water from the Castle Hayne Aquifer, which is the most productive in the state."));
  assert.ok(app.includes("bought from Brunswick County on 365 of 365 days, under a contract to 2061;") && app.includes("Town of Oak Island contract with Brunswick County to supply all water needs."));
  assert.ok(app.includes("which source supplied a particular tap on a given day is not in this graph."));
});

test("a strike is stated once: the caption's cutline, or the small line when the caption shows something else (wave 12)", () => {
  const html = read("web/index.html");
  assert.ok(html.includes(".answerblock:has(#caption .cutline) #strike-line { display: none; }"), "the strike sentence shows twice");
});

test("Holly Springs, the lead example: tour stop 3 and its receipt, quoted as FLAGSHIP.md records them (wave 12)", () => {
  const app = read("web/app.js").toString();
  assert.ok(app.includes('line: "Holly Springs buys its water from Harnett Regional Water, whose Cape Fear intake is 174.4 river km below this outfall."'));
  assert.ok(app.includes("Why it's on the list: the EPA SDWIS sale record, Harnett Regional Water to Holly Springs, is the last step of the path above."));
  assert.ok(app.includes("https://www.hollyspringsnc.gov/2191/Drinking-Water") && app.includes("The Town of Holly Springs purchases water from the Cape Fear River, which is treated at Harnett County's Regional Water Treatment Plant."));
  assert.ok(app.includes("https://www.harnett.org/downloads/2024-finish-ccr.pdf") && app.includes("The Water that is used by this system comes from the Cape Fear River, which is formed by the confluence of the Deep, and Haw River along the border between Chatham and Lee counties."));
});

test("Johnston Co-West, the row the strike removes, carries the county's own 2025 report (wave 12 audit)", () => {
  const app = read("web/app.js").toString();
  assert.ok(app.includes('url: "https://johnstonnc.gov/files/utils/waterqualityreports/CCRWE2025.pdf"') && app.includes('label: "Johnston County West 2025 water report, read by a person Dec 7, 2026"'));
  for (const q of ["The water that is used by this system is surface water from the Neuse River",
    "Johnston County purchases bulk water from the Town of Smithfield, Harnett County and the City of Raleigh to provide additional water supply to Johnston County West.",
    "the Harnett County supply is the Cape Fear River."]) assert.ok(app.includes(q), q);
});
