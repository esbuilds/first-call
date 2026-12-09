// Your numbers (web/contacts.js; wave 13, J7 step 8): the contact sheet's columns, the sheet read back, and every refusal.
import test from "node:test";
import assert from "node:assert/strict";
import { SHEET_COLUMNS, parseCsv, parseSheet, sheetCsv } from "../../web/contacts.js";

const known = new Set(["NC0353130", "NC0326020", "NC0410020"]);
const rows = [
  { pwsid: "NC0353130", name: "HARNETT CO, TOWN OF", seller: "", people: 1200, phone: "(910) 555-0100" },
  { pwsid: "NC0326020", name: "SPRING LAKE", seller: "HARNETT REGIONAL WATER", people: 11000, phone: "" },
  { pwsid: "NC0410020", name: "OAK ISLAND", seller: "BRUNSWICK COUNTY", people: null, phone: "(910) 555-0102 ext 4" },
];
const today = "2026-12-09";
// What a person does with the download: fill the last three columns of some rows.
const filled = (edits) => parseCsv(sheetCsv(rows)).map((r, i) => (edits[i] ? [...r.slice(0, 5), ...edits[i]] : r))
  .map((r) => r.map((c) => (/[",]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c)).join(",")).join("\n");

test("sheetCsv: the columns, one line per system in the list's order, yours blank or prefilled", () => {
  assert.deepEqual(SHEET_COLUMNS, ["PWSID", "System", "Buys from", "People served", "Phone (SDWIS contact)",
    "Your number (nights and weekends)", "Contact name", "Date confirmed (YYYY-MM-DD)"]);
  const lines = sheetCsv(rows).split("\r\n");
  assert.equal(lines[0], SHEET_COLUMNS.join(","));
  assert.equal(lines[1], 'NC0353130,"HARNETT CO, TOWN OF",,1200,(910) 555-0100,,,');
  assert.equal(lines[3], "NC0410020,OAK ISLAND,BRUNSWICK COUNTY,,(910) 555-0102 ext 4,,,");
  assert.equal(lines.length, 5);
  const pre = sheetCsv(rows, { NC0326020: { phone: "+1 910 555 0199", ext: null, name: "Night desk", confirmed: "2026-12-08" } }).split("\r\n");
  assert.equal(pre[2], "NC0326020,SPRING LAKE,HARNETT REGIONAL WATER,11000,,'+1 910 555 0199,Night desk,2026-12-08");
});

test("parseSheet: the download loads back with yours in it; blank rows are skipped, spreadsheet dates and the formula guard read", () => {
  const got = parseSheet(filled({ 1: ["(910) 555-0199 ext 12", "Night desk", "12/8/2026"], 3: ["'+1 910 555 0142", "", ""] }), known, { today });
  assert.equal(got.error, undefined);
  assert.equal(got.n, 2);
  assert.deepEqual(got.rows, {
    NC0353130: { phone: "(910) 555-0199", ext: "12", name: "Night desk", confirmed: "2026-12-08" },
    NC0410020: { phone: "+1 910 555 0142", ext: null, name: null, confirmed: null },
  });
  // The download itself, untouched, has no number of yours: nothing to load.
  assert.match(parseSheet(sheetCsv(rows), known, { today }).error, /no row has a number of yours/);
});

test("parseSheet: every bad row refuses the whole load and names the row", () => {
  const bad = [
    [{ 1: ["910-555-0199", "", ""] }, (t) => t.replace("NC0353130", "NC9999999"), /row 2, NC9999999 is not a system in this graph/],
    [{ 1: ["call Bob", "", ""] }, null, /row 2, "call Bob" is not a phone number/],
    [{ 1: ["555-01", "", ""] }, null, /not a phone number/],
    [{ 2: ["", "Night desk", ""] }, null, /row 3, NC0326020 has a contact name or date but no number/],
    [{ 1: ["910-555-0199", "x".repeat(81), ""] }, null, /over 80 characters/],
    [{ 1: ["910-555-0199", "", "2026-02-30"] }, null, /"2026-02-30" is not a date/],
    [{ 1: ["910-555-0199", "", "2027-01-01"] }, null, /not a date on or before today/],
    [{ 1: ["910-555-0199", "", ""] }, (t) => `${t}\nNC0353130,again,,,,910-555-0100,,`, /NC0353130 is in the sheet twice/],
    [{}, (t) => t.replace("Contact name", "Name"), /no "Contact name" column/],
  ];
  for (const [edits, change, why] of bad) {
    const text = filled(edits);
    assert.match(parseSheet(change ? change(text) : text, known, { today }).error ?? "", why);
  }
  assert.match(parseSheet("x".repeat((1 << 20) + 1), known).error, /over 1 MB/);
});

test("parseCsv: quotes, doubled quotes, commas and both line ends", () => {
  assert.deepEqual(parseCsv('a,"b, c","say ""hi"""\r\nd,,e\nf'), [["a", "b, c", 'say "hi"'], ["d", "", "e"], ["f"]]);
});
