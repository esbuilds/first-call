// Your numbers (wave 13, J7 step 8, U-C5): a contact sheet you download, fill with numbers for nights and weekends you have
// confirmed with each system, and load back. Kept in this browser's localStorage only; never uploaded, never written
// to the graph. app.js reads the stored set on load (no import) and imports this module only when a control is pressed.
// A loaded file is untrusted: every field is checked here and the whole load is refused on the first bad row.

export const FORMAT = "first-call.numbers/v1";
export const KEY = "first-call.numbers";
export const MAX_BYTES = 1 << 20;
export const SHEET_COLUMNS = ["PWSID", "System", "Buys from", "People served", "Phone (SDWIS contact)",
  "Your number (nights and weekends)", "Contact name", "Date confirmed (YYYY-MM-DD)"];
const [PWSID, , , , , YOURS, NAME, DATE] = SHEET_COLUMNS;

// The same cell rules as the call log's CSV: quoted when needed, a formula-looking cell kept as text.
const cell = (v) => {
  let s = v == null ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

/** The sheet: rows [{pwsid, name, seller, people, phone}] in the list's order; mine: the stored rows, prefilled. */
export function sheetCsv(rows, mine = {}) {
  const lines = rows.map((r) => {
    const m = mine[r.pwsid];
    return [r.pwsid, r.name, r.seller ?? "", r.people ?? "", r.phone ?? "", m ? phoneText(m) : "", m?.name ?? "", m?.confirmed ?? ""];
  });
  return [SHEET_COLUMNS, ...lines].map((l) => l.map(cell).join(",")).join("\r\n") + "\r\n";
}

/** RFC 4180 rows from text (quoted fields, "" escapes, CRLF or LF). */
export function parseCsv(text) {
  const rows = [];
  let row = [], f = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) {
      if (c === '"' && text[i + 1] === '"') (f += '"'), i++;
      else if (c === '"') q = false;
      else f += c;
    } else if (c === '"' && f === "") q = true;
    else if (c === ",") row.push(f), (f = "");
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(f), rows.push(row), (row = []), (f = "");
    } else f += c;
  }
  if (f !== "" || row.length) row.push(f), rows.push(row);
  return rows;
}

export const phoneText = (m) => `${m.phone}${m.ext ? ` ext ${m.ext}` : ""}`;
const unguard = (s) => s.trim().replace(/^'(?=[=+\-@])/, "");
// A number: digits, spaces and ()+-. with 7 to 15 digits, then an optional "ext 12" (or x12).
const PHONE = /^([+\d\s().-]+?)\s*(?:(?:ext\.?|x)\s*(\d{1,6}))?$/i;
function phoneOf(s) {
  const m = PHONE.exec(s);
  const digits = m?.[1].replace(/\D/g, "").length ?? 0;
  return m && digits >= 7 && digits <= 15 ? { phone: m[1].trim(), ext: m[2] ?? null } : null;
}
// YYYY-MM-DD, or M/D/YYYY as a spreadsheet saves it; a real calendar day, not after today.
function dateOf(s, today) {
  let y, mo, d;
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) [y, mo, d] = s.split("-").map(Number);
  else if (/^\d{1,2}\/\d{1,2}\/\d{4}$/.test(s)) [mo, d, y] = s.split("/").map(Number);
  else return null;
  const t = new Date(Date.UTC(y, mo - 1, d));
  if (t.getUTCMonth() !== mo - 1 || t.getUTCDate() !== d) return null;
  const iso = t.toISOString().slice(0, 10);
  return iso <= today ? iso : null;
}

/**
 * The sheet read back: {rows: {pwsid: {phone, ext, name, confirmed}}, n} or {error}. known: Set of PWSIDs in this graph.
 * Rows with the three columns of yours blank are skipped, so the download loads back as it is.
 */
export function parseSheet(text, known, { today = new Date().toISOString().slice(0, 10) } = {}) {
  if (text.length > MAX_BYTES) return { error: "the file is over 1 MB" };
  const [head, ...body] = parseCsv(text.replace(/^﻿/, ""));
  const col = Object.fromEntries((head ?? []).map((h, i) => [h.trim(), i]));
  for (const h of [PWSID, YOURS, NAME, DATE]) if (!(h in col)) return { error: `it has no "${h}" column; download the contact sheet and fill that in` };
  const rows = {};
  let n = 0;
  for (const [i, r] of body.entries()) {
    const at = `row ${i + 2}`, get = (h) => unguard(r[col[h]] ?? "");
    const pwsid = get(PWSID).toUpperCase(), yours = get(YOURS), name = get(NAME), date = get(DATE);
    if (!yours && !name && !date) continue;
    if (!known.has(pwsid)) return { error: `${at}, ${pwsid || "a blank PWSID"} is not a system in this graph` };
    if (rows[pwsid]) return { error: `${at}, ${pwsid} is in the sheet twice` };
    if (!yours) return { error: `${at}, ${pwsid} has a contact name or date but no number` };
    const p = phoneOf(yours);
    if (!p) return { error: `${at}, "${yours.slice(0, 30)}" is not a phone number (7 to 15 digits, then any "ext 12")` };
    if (name.length > 80 || /[\u0000-\u001f]/.test(name)) return { error: `${at}, the contact name is over 80 characters or holds a control character` };
    const confirmed = date ? dateOf(date, today) : null;
    if (date && !confirmed) return { error: `${at}, "${date.slice(0, 20)}" is not a date on or before today (YYYY-MM-DD)` };
    rows[pwsid] = { ...p, name: name || null, confirmed };
    n++;
  }
  return n ? { rows, n } : { error: "no row has a number of yours in it" };
}

