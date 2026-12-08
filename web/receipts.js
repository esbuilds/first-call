// A sale in an opened row, in the utility's own published words (W7 step 7). web/data/receipts.json holds one quote per
// buyer>seller pair, each read from the buyer's or the seller's own page on the date given. A quote says what that
// page says, nothing more: no utility reviewed or endorsed this page. app.js imports this module when a row opens,
// never on load, so the first screen's requests stay as they are.
import { esc } from "./esc.js";

let data = null;
const load = () => (data ??= fetch(new URL("./data/receipts.json", import.meta.url))
  .then((r) => (r.ok ? r.json() : []))
  .then((rs) => new Map(rs.map((r) => [`${r.buyer}>${r.seller}`, r])))
  .catch(() => ((data = null), new Map())));

/** The receipt for buyer>seller, or null. */
export const receiptFor = async (buyer, seller) => (await load()).get(`${buyer}>${seller}`) ?? null;

const DAY = { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" };

/** The line's lead: the buyer's own words, or its seller's (the source label names whose page it is). */
export const leadFor = (r) => (r.said_by === "buyer" ? "In its own words" : "In its seller's words");

/** The line for one receipt, as text parts: {lead, quote, source, url, read}. */
export function lineFor(r) {
  const read = new Date(`${r.read}T12:00:00Z`).toLocaleDateString("en-US", DAY);
  return { lead: leadFor(r), quote: `“${r.quote}”`, source: r.source, url: r.url, read: `read ${read}` };
}

/**
 * steps: [[li, "buyer>seller"]] for each sale step of an opened row's path. Adds the line under each step
 * that has a receipt. Resolves to the number of lines added.
 */
export async function ownWords(steps) {
  const map = await load();
  let n = 0;
  for (const [li, cut] of steps) {
    const r = cut && map.get(cut);
    if (!r || !li.isConnected || li.querySelector(":scope > .own-words")) continue;
    const l = lineFor(r);
    const p = document.createElement("p");
    p.className = "small own-words";
    const a = Object.assign(document.createElement("a"), { href: l.url, target: "_blank", rel: "noopener", textContent: l.source });
    p.append(`${l.lead}: ${l.quote} (`, a, `, ${l.read})`);
    li.append(p);
    n++;
  }
  return n;
}

/** The same line as HTML, for a caption: lead, quote, linked source and date. */
export function htmlFor(r) {
  const l = lineFor(r);
  return `${esc(l.lead)}: ${esc(l.quote)} (<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.source)}</a>, ${esc(l.read)})`;
}
