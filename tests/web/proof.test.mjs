// The 139 card quotes Second Opinion's recorded run (the proof line under the cards until wave 9). Its counts and date come from
// web/data/second-opinion.json, never typed in on their own.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync("web/index.html", "utf8");
const rec = JSON.parse(readFileSync("web/data/second-opinion.json", "utf8"));

test("the 139 card's count and the date in its title are the recorded run's", () => {
  // Wave 9 A6: the proof line's "All 139 links matched ... on December 2, 2026" folds into the 139 card: "matched"
  // beside the figure (a line in the body would make all four cards taller), the full sentence as the figure's title.
  const day = new Date(`${rec.recorded}T12:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
  assert.equal(rec.expect.matched, rec.expect.hops);
  const card = `<span class="n ash" data-recorded="${rec.recorded}" title="All ${rec.expect.matched} links matched EPA and USGS records on ${day}">${rec.expect.hops} <small class="wide" id="second-n">links</small></span>`;
  assert.ok(html.includes(card), card);
});

test("the 139 card dates only a live pass in this browser; with none it says the check runs live (wave 13, U-C2)", () => {
  // Wave 11 put the recorded run's date on the card; next to the page's live feeds it read as stale. The recorded date stays
  // in the figure's title (above); the card says "matched on <day>" only after a pass with every answer live (app.js secondCard).
  const o = `<span class="ash"><span class="wide" id="second-o">Each one checked live against EPA and USGS when you press</span>`
    + `<span class="narrow" id="second-o-narrow">links. Check each live with EPA, USGS</span></span>`;
  assert.ok(html.includes(o), o);
  const cardText = html.slice(html.indexOf('id="second-n"'), html.indexOf('<span class="t">Source check</span>'));
  assert.ok(!/December|Dec \d/.test(cardText), "a date is typed on the card");
  const app = readFileSync("web/app.js", "utf8");
  assert.ok(app.includes('res.from.nldi === "live" && !res.from.epa.recorded && !res.from.epa.none') && app.includes("res.matched === res.hops.length"),
    "the card can be dated by a pass that used recorded answers");
});
