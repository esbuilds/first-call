// Notice chain: the call list folded into the order a notice travels. The roots are the systems that
// draw from the river; each buyer hangs under the seller it buys water from, one SDWIS sale record per edge.
// The page imports this file on the first open of #tree; nothing here runs before that press.
import { esc } from "./esc.js";

// Every sale record between two systems on the list. The list's own rows decide depth and order; this
// statement only reads the records, so the tree can be checked against the list rather than built from it.
export const TREE_EDGES = `MATCH (b:Utility)-[l:BUYS_FROM]->(s:Utility)
WHERE b.pwsid IN $list AND s.pwsid IN $list AND (l.availability = 'P' OR $include_emergency)
RETURN b.pwsid AS buyer, s.pwsid AS seller, l.availability AS availability
ORDER BY buyer, seller`;

export const RULE_URL = "https://www.ecfr.gov/current/title-40/chapter-I/subchapter-D/part-141/subpart-Q/section-141.201";
// 40 CFR 141.201(c)(1), second sentence (eCFR, current as of 11/30/2026).
export const RULE_QUOTE = "are required to give public notice to the owner or operator of the consecutive system; the consecutive system is responsible for providing public notice to the persons it serves";

/**
 * cl: a call list (callList or callListOne). Returns {roots, nodes, records}: roots in call-list order, each
 * node {pwsid, name, people, depth, seller, also, children, branchPeople, branchSystems}. A buyer sits under
 * the first of its sellers, in call-list order, one sale shallower than itself; its other sellers on the
 * list go in also. people stays null where SDWIS has no population. records: "buyer>seller" as read, less cut.
 */
export async function noticeTree(db, cl, { includeEmergency = false, cut = [] } = {}) {
  const list = cl.rows.map((r) => r.pwsid);
  // cut: sale records struck from this list ("buyer>seller"); the list was run without them, so the tree is too.
  const rows = (await db.query(TREE_EDGES, { list, include_emergency: includeEmergency })).rows.filter((e) => !cut.includes(`${e.buyer}>${e.seller}`));
  const order = new Map(list.map((p, i) => [p, i]));
  const sellers = new Map();
  for (const e of rows) {
    if (!sellers.has(e.buyer)) sellers.set(e.buyer, []);
    sellers.get(e.buyer).push(e.seller);
  }
  for (const s of sellers.values()) s.sort((a, b) => order.get(a) - order.get(b));

  const nodes = new Map();
  const roots = [];
  for (const r of cl.rows) {
    const depth = r.kind === "intake" ? 0 : r.salesDeep;
    const mine = sellers.get(r.pwsid) ?? [];
    const seller = depth === 0 ? null : mine.find((s) => nodes.get(s)?.depth === depth - 1) ?? null;
    const n = { pwsid: r.pwsid, name: r.name, people: r.people ?? null, depth, seller,
      also: mine.filter((s) => s !== seller), children: [], branchPeople: 0, branchSystems: 0 };
    nodes.set(r.pwsid, n);
    if (depth === 0) roots.push(n);
    else if (seller) nodes.get(seller).children.push(n);
    else throw new Error(`${r.pwsid} has no seller on the list one sale shallower`);
  }
  const total = (n) => {
    n.branchPeople = n.people ?? 0;
    n.branchSystems = 1;
    for (const c of n.children) {
      total(c);
      n.branchPeople += c.branchPeople;
      n.branchSystems += c.branchSystems;
    }
  };
  roots.forEach(total);
  return { roots, nodes, records: rows.map((e) => `${e.buyer}>${e.seller}`) };
}

// Print: every branch opens for the print and closes again after, so the printed tree is whole.
let printOpened = [];
globalThis.addEventListener?.("beforeprint", () => {
  printOpened = [...document.querySelectorAll(".tree-list details:not([open])")];
  printOpened.forEach((d) => { d.open = true; });
});
globalThis.addEventListener?.("afterprint", () => {
  printOpened.forEach((d) => { d.open = false; });
  printOpened = [];
});

const int = (n) => n.toLocaleString("en-US");
const plural = (n, one, many) => `${int(n)} ${n === 1 ? one : many}`;

function served(n) {
  if (n.people) return `${int(n.people)} people`;
  return n.children.length ? "sells water; serves no one directly" : "no population on record";
}

// A river system with buyers is its own disclosure (closed), so the open section reads as the river systems
// first; deeper branches stay open inside it.
function nodeHtml(n, tree) {
  const name = (p) => esc(tree.nodes.get(p).name);
  const also = n.also.map((p) => `${name(p)}${tree.nodes.get(p).also.includes(n.pwsid) || tree.nodes.get(p).seller === n.pwsid ? " (the two sell to each other)" : ""}`);
  const how = n.depth === 0 ? "Draws from the river"
    : `Buys from ${name(n.seller)}, sale record <code>${esc(n.pwsid)}&gt;${esc(n.seller)}</code>`;
  const branch = n.children.length
    ? ` <span class="branch">Its sale records carry it to ${plural(n.branchSystems - 1, "more system", "more systems")}; ${int(n.branchPeople)} people in this branch.</span>` : "";
  const head = `<b>${esc(n.name)}</b>, <span class="served">${served(n)}</span>. <span class="how">${how}${also.length ? `; also buys from ${also.join(", ")}` : ""}.</span>${branch}`;
  const kids = n.children.length ? `<ul>${n.children.map((c) => nodeHtml(c, tree)).join("")}</ul>` : "";
  const data = `data-pwsid="${esc(n.pwsid)}" data-depth="${n.depth}" data-people="${n.people ?? ""}"`
    + (n.children.length ? ` data-branch-systems="${n.branchSystems - 1}" data-branch-people="${n.branchPeople}"` : "");
  return n.depth === 0 && kids ? `<li ${data}><details><summary>${head}</summary>${kids}</details></li>` : `<li ${data}>${head}${kids}</li>`;
}

/**
 * The tree for a call list and the #tree section's body as HTML: {tree, ms, html}. The page sets html itself.
 * where: "below this point", or "below the outfalls in this box" for a storm. cut and names: a struck sale
 * record and the full list's names (its buyer may have left the list), so the section can say what it left out.
 */
export async function drawTree(db, cl, { includeEmergency = false, where = "below this point", cut = null, names = new Map() } = {}) {
  const t0 = performance.now();
  const tree = await noticeTree(db, cl, { includeEmergency, cut: cut ? [cut] : [] });
  const ms = Math.round(performance.now() - t0);
  const r = tree.roots.length, b = tree.nodes.size - r;
  const deep = Math.max(0, ...[...tree.nodes.values()].map((n) => n.depth));
  const lead = b
    ? `${plural(r, "system draws", "systems draw")} from the river ${where}. Their sale records carry a notice to ${plural(b, "more system", "more systems")}, up to ${plural(deep, "sale", "sales")} deep.`
    : `${plural(r, "system draws", "systems draw")} from the river ${where}. No sale records on this list carry a notice further.`;
  const struck = cut && cut.split(">").map((p) => esc(names.get(p) ?? p));
  const html = (cut ? `<p class="small" id="tree-cut">Drawn without the struck sale record, ${struck[0]} buys from ${struck[1]} (<code>${esc(cut)}</code>), as the list above is. Nothing in the graph changed.</p>` : "")
    + `<p class="lead" id="tree-lead" data-roots="${r}" data-buyers="${b}" data-deep="${deep}">${lead}</p>
    <p class="small rule">This is the channel the federal public-notice rule sets for violations and the other situations it lists: systems that sell water "${esc(RULE_QUOTE)}" (<a href="${RULE_URL}" target="_blank" rel="noopener">40 CFR 141.201(c)(1)</a>; eCFR, current as of 11/30/2026).
      A buyer with more than one seller on this list sits under the first in call-list order, so this is one way to draw the same ${plural(tree.records.length, "sale record", "sale records")}.</p>
    <ul class="tree-list" aria-label="Notice chain, river systems first">${tree.roots.map((n) => nodeHtml(n, tree)).join("")}</ul>
    <p class="small">TREE_EDGES read ${plural(tree.records.length, "sale record", "sale records")} between systems on this list in ${int(ms)} ms, in this tab.</p>`;
  return { tree, ms, html };
}
