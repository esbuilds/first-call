// W7 step 7: web/data/receipts.json, a sale in the utility's own published words. Every receipt is a real BUYS_FROM link
// in the store, quotes a page that is the buyer's or the seller's own (never ncwater.org, never johnstonnc.gov/files/,
// which robots.txt keeps tools out of), and carries the date it was read.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { leadFor, lineFor } from "../../web/receipts.js";

const read = (p) => JSON.parse(readFileSync(new URL(`../../${p}`, import.meta.url)));
const receipts = read("web/data/receipts.json");
const graph = read("web/data/graph.json");
const sales = new Set(graph.rels.BUYS_FROM.map((r) => `${r.a}>${r.b}`));

test("every receipt's buyer and seller are a BUYS_FROM link in the store", () => {
  assert.ok(receipts.length >= 8);
  for (const r of receipts) assert.ok(sales.has(`${r.buyer}>${r.seller}`), `${r.buyer} buys from ${r.seller}`);
  assert.equal(new Set(receipts.map((r) => `${r.buyer}>${r.seller}`)).size, receipts.length, "one receipt per sale");
});

test("each receipt is a dated quote from the buyer's or seller's own page", () => {
  for (const r of receipts) {
    assert.deepEqual(Object.keys(r).sort(), ["buyer", "quote", "read", "said_by", "seller", "source", "url"], r.buyer);
    assert.match(r.read, /^\d{4}-\d{2}-\d{2}$/);
    assert.ok(["buyer", "seller"].includes(r.said_by));
    assert.match(r.url, /^https:\/\//);
    assert.doesNotMatch(r.url, /ncwater\.org|johnstonnc\.gov\/files\//);
    assert.ok(r.quote.length > 20 && !/[—]/.test(r.quote + r.source), r.buyer);
  }
});

test("the line reads as a quote with its source and date, and never as an endorsement", () => {
  const holly = receipts.find((r) => r.buyer === "NC0392050");
  assert.deepEqual(lineFor(holly), { lead: "In its own words", source: "Town of Holly Springs, Water and Wastewater Expansions page",
    quote: "“Currently, the Town gets its drinking water from Harnett Regional Water, which uses the Cape Fear River as its source.”",
    url: "https://www.hollyspringsnc.gov/2627/Water-Wastewater-Expansions", read: "read Dec 8, 2026" });
  assert.equal(leadFor(receipts.find((r) => r.buyer === "NC0465020")), "In its seller's words");
  for (const r of receipts) assert.doesNotMatch(JSON.stringify(lineFor(r)), /endorse|review|approv|confirm/i);
});
