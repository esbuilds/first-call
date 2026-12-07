// The 139 card quotes Second Opinion's recorded run (the proof line under the cards until wave 9). Its counts and date come from
// web/data/second-opinion.json, never typed in on their own.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync("web/index.html", "utf8");
const rec = JSON.parse(readFileSync("web/data/second-opinion.json", "utf8"));

test("the 139 card's count, its matched and the date in its title are the recorded run's", () => {
  // Wave 9 A6: the proof line's "All 139 links matched ... on December 2, 2026" folds into the 139 card: "matched"
  // beside the figure (a line in the body would make all four cards taller), the full sentence as the figure's title.
  const day = new Date(`${rec.recorded}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
  assert.equal(rec.expect.matched, rec.expect.hops);
  const card = `<span class="n ash" title="All ${rec.expect.matched} links matched EPA and USGS records on ${day}">${rec.expect.hops} <small class="wide">matched</small></span>`;
  assert.ok(html.includes(card), card);
});

test("the 139 card shows the recorded run's date: in full from 561 px up, short below", () => {
  // Wave 11: the date was only in the figure's title; it is back on the card, read from second-opinion.json's recorded.
  const at = new Date(`${rec.recorded}T12:00:00Z`), on = (month) => at.toLocaleDateString("en-US", { month, day: "numeric", timeZone: "UTC" });
  const o = `<span class="ash"><span class="wide">on ${on("long")}. Check each link live against EPA and USGS</span>`
    + `<span class="narrow">matched ${on("short")}. Check live with EPA, USGS</span></span>`;
  assert.ok(html.includes(o), o);
});
