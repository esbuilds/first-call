// The call log's CSV and shift handoff (web/drill.js logCsv, handoffText; wave 13, U-C4). Pure: an export and the list's rows.
import test from "node:test";
import assert from "node:assert/strict";
import { LOG_COLUMNS, handoffText, logCsv } from "../../web/drill.js";

const file = {
  format: "first-call.drill/v1",
  drill: { label: "Asheboro WWTP", query: "call_list_one", params: {} },
  revisions: [{ n: 1, at: "2026-12-09T01:00:00Z", supersedes: null }, { n: 2, at: "2026-12-09T02:00:00Z", supersedes: 1 }],
  attempts: [
    { n: 1, pwsid: "NC0000003", status: "acknowledged", at: "2026-12-09T01:10:00Z" }, // revision 1: does not count now
    { n: 2, pwsid: "NC0000001", status: "called", at: "2026-12-09T02:05:00Z" },
    { n: 2, pwsid: "NC0000001", status: "acknowledged", at: "2026-12-09T02:07:00Z" },
    { n: 2, pwsid: "NC0000002", status: "called", at: "=HYPERLINK(1)" },
  ],
};
const rows = [
  { no: "1", pwsid: "NC0000001", name: "SANFORD, CITY OF", phone: "(919) 555-0100" },
  { no: "1.10", pwsid: "NC0000002", name: 'A "QUOTED" TOWN', phone: "(910) 555-0101 ext 2" },
  { no: "2", pwsid: "NC0000003", name: "LAST TOWN", phone: "" },
];

test("logCsv: the columns, one line per system, the current revision only, quoted and formula-safe", () => {
  const lines = logCsv(file, rows).split("\r\n");
  assert.deepEqual(LOG_COLUMNS, ["Revision", "No.", "Buyer no.", "System", "PWSID", "Phone (SDWIS contact)", "Called at", "Acknowledged at", "Status"]);
  assert.equal(lines[0], LOG_COLUMNS.join(","));
  assert.equal(lines[1], '2,1,,"SANFORD, CITY OF",NC0000001,(919) 555-0100,2026-12-09T02:05:00Z,2026-12-09T02:07:00Z,reached');
  assert.equal(lines[2], `2,1,10,"A ""QUOTED"" TOWN",NC0000002,(910) 555-0101 ext 2,'=HYPERLINK(1),,"called, not reached"`);
  assert.equal(lines[3], "2,2,,LAST TOWN,NC0000003,,,,not called");
  assert.equal(lines.length, 5);
  assert.equal(lines[4], "");
});

test("handoffText: reached, called and not reached, not called, and who is left, in list order", () => {
  const text = handoffText(file, rows, { now: new Date("2026-12-09T03:00:00Z"), timeZone: "UTC" });
  assert.equal(text, [
    "Call log handoff, Dec 9, 3:00 AM: Asheboro WWTP, message revision 2.",
    "2 of 3 systems have not acknowledged it.",
    "",
    "Reached, acknowledged (1):",
    "  1  SANFORD, CITY OF  (919) 555-0100  acknowledged Dec 9, 2:07 AM",
    "",
    "Called, not reached (1):",
    '  1.10  A "QUOTED" TOWN  (910) 555-0101 ext 2  called =HYPERLINK(1)',
    "",
    "Not called yet (1):",
    "  2  LAST TOWN  no number on file",
    "",
    'First open system on the list: 1.10 A "QUOTED" TOWN.',
    "Numbers are SDWIS administrative contacts, not duty lines. Nothing was sent from First Call; this log holds what the caller marked.",
    "",
  ].join("\n"));
});

test("handoffText: an empty group says none, and a list with everyone reached says so", () => {
  const all = { ...file, attempts: rows.map((r) => ({ n: 2, pwsid: r.pwsid, status: "acknowledged", at: "2026-12-09T02:30:00Z" })) };
  const text = handoffText(all, rows, { now: new Date("2026-12-09T03:00:00Z"), timeZone: "UTC" });
  assert.match(text, /0 of 3 systems have not acknowledged it\./);
  assert.match(text, /Called, not reached \(0\):\n {2}none\n/);
  assert.match(text, /Every system on the list has acknowledged\./);
});
