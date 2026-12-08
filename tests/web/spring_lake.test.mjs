// W7 step 8: Spring Lake buys from two sellers, and its own 2025 report says so (web/data/receipts.json). With the
// Harnett Regional Water to Spring Lake sale record struck from Asheboro's list, call_list_cut keeps all 77 systems and
// Spring Lake, now through Fayetteville PWC; no other row changes seller. The page's card and row say exactly this.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callListOne } from "../../web/calllist.js";
import { htmlFor } from "../../web/receipts.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const ASHEBORO = "NC0026123001", SPRING_LAKE = "NC0326020", HARNETT = "NC0343045", FAYETTEVILLE_PWC = "NC0326010";

test("without Harnett's sale to Spring Lake: 77 stay, Spring Lake on Fayetteville PWC, no other row moves", async () => {
  const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")),
    queries: JSON.parse(read("agent/queries.json")) });
  const full = await callListOne(db, ASHEBORO), cut = await callListOne(db, ASHEBORO, { cut: [`${SPRING_LAKE}>${HARNETT}`] });
  assert.equal(full.systems, 77);
  assert.equal(cut.systems, 77);
  assert.deepEqual(cut.rows.map((r) => r.pwsid).sort(), full.rows.map((r) => r.pwsid).sort());
  assert.equal(full.rows.find((r) => r.pwsid === SPRING_LAKE).via, HARNETT);
  assert.equal(cut.rows.find((r) => r.pwsid === SPRING_LAKE).via, FAYETTEVILLE_PWC);
  const moved = cut.rows.filter((r) => r.kind !== "intake" && full.rows.find((x) => x.pwsid === r.pwsid).via !== r.via);
  assert.deepEqual(moved.map((r) => r.pwsid), [SPRING_LAKE]);
});

test("Spring Lake's own sentence names both sellers, on both of its sales", () => {
  const rs = JSON.parse(read("web/data/receipts.json")).filter((r) => r.buyer === SPRING_LAKE);
  assert.deepEqual(rs.map((r) => r.seller).sort(), [FAYETTEVILLE_PWC, HARNETT]);
  for (const r of rs) {
    assert.equal(r.said_by, "buyer");
    assert.match(r.quote, /purchased from Fayetteville Public Works Commission and Harnett Regional Water\.$/);
    assert.match(htmlFor(r), /^In its own words: “The water .+” \(<a href="https:\/\/www\.townofspringlake\.com\/.+" target="_blank" rel="noopener">Town of Spring Lake, 2025 Water Quality Report<\/a>, read Dec 8, 2026\)$/);
  }
});
