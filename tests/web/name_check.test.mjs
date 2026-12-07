// Wave 6 A, judge.md J5 (F4): Check a system commits to a match only past a similarity floor; below it the
// page asks "Did you mean" from nearNames and commits to nothing.
import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { findUtility, ftText, nameCovers, nearNames } from "../../web/calllist.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const utilities = JSON.parse(read("web/data/utilities.json"));
let db;
before(async () => {
  db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });
});

test('"oak iland" commits to nothing and offers Oak Island', async () => {
  assert.equal(await findUtility(db, "oak iland"), null, "committed to a system the text does not name");
  assert.deepEqual(nearNames(utilities, "oak iland").map((u) => u.name), ["OAK ISLAND, TOWN OF"]);
  assert.equal((await findUtility(db, "Oak Island"))?.pwsid, "NC0410020");
});

test('"Wilmingtn" still gets "Did you mean", and Wilmington still resolves', async () => {
  assert.equal(await findUtility(db, "Wilmingtn"), null);
  assert.ok(nearNames(utilities, "Wilmingtn").length > 0);
  assert.equal((await findUtility(db, "Wilmington"))?.pwsid, "NC0465010");
});

test("a garbage string gives no match and no nearest system", async () => {
  for (const t of ["<img src=x onerror=alert(1)>", "water", "city of"]) {
    assert.equal(await findUtility(db, t), null, t);
    assert.deepEqual(nearNames(utilities, t), [], t);
  }
});

test("kind words and word starts still find the system", async () => {
  for (const [t, pwsid] of [["Raleigh", "NC0392010"], ["City of Raleigh", "NC0392010"], ["Raleigh water", "NC0392010"], ["Town of Cary", "NC0392020"],
    ["Brunswick County", "NC0410045"], ["Johnston Co-West", "NC0351070"], ["Fayetteville", "NC0326010"], ["Harnett", "NC0343045"]]) {
    assert.equal((await findUtility(db, t))?.pwsid, pwsid, t);
  }
  assert.equal(nameCovers("oak iland", "WHITE OAK PLANTATION"), false);
  assert.equal(nameCovers("harn", "HARNETT REGIONAL WATER"), true);
  assert.equal(nameCovers("har", "HARNETT REGIONAL WATER"), false, "a start of 3 letters is too short to count");
});

test("every one of the 700 utilities resolves to itself through Check a system's lookup", async () => {
  // Names with " - " or parentheses used to make the full-text parser reject the query (27 of them); the 8
  // out-of-state systems with no name but their PWSID resolve by PWSID.
  assert.equal(utilities.length, 700);
  const wrong = [];
  for (const u of utilities) {
    const hit = await findUtility(db, u.name ?? u.pwsid);
    if (hit?.pwsid !== u.pwsid) wrong.push(`${u.name} -> ${hit?.pwsid ?? null}`);
  }
  assert.deepEqual(wrong, []);
  assert.equal((await findUtility(db, "TOWN OF CLAYTON - NORTH"))?.pwsid, "NC4051019");
  assert.equal((await findUtility(db, "nc0410020"))?.pwsid, "NC0410020", "a PWSID in any case");
});

test("ftText makes operators and rejected characters plain words", () => {
  assert.equal(ftText("TOWN OF CLAYTON - NORTH"), "town of clayton north");
  assert.equal(ftText("PINE LEVEL, TOWN OF (FIRETOWER)"), "pine level town of firetower");
  assert.equal(ftText('cary OR "x"^2 [a] {b} +c !d :e /f'), "cary or x 2 a b c d e f");
});
