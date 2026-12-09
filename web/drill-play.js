// Sample handoff (wave 12 W4): a scripted exercise, played as real writes to the graph in this tab. No model,
// no key, and nothing is sent, dialed or texted. The script picks who replies and when; every number on screen
// is read back from the graph by a statement in web/drill.js after each write.
//
// Shift 1 (Play): a drill on the Asheboro list. River systems reply one by one in the order the water reaches
// them; after five, the page sets aside one sale record (the story's own: Johnston Co-West buys from Harnett
// Regional Water), and the open count is recomputed in one statement with every reply kept. Shift 1 stops
// after seven replies and hands off a link (?drill=, the drill packed, with the page's ?cut=).
// Shift 2 (the link, in any tab): the handoff says who left the list with that sale, which replies still
// apply and who is next, in one statement; Resume carries on down the river without repeating a reply.
// Reset ends the drill: no Drill, Revision or Attempt node is left, and the sample is never saved (app.js).
//
// The same link works for any drill: "Copy drill link" in the drill box packs the open one.

import { SAMPLE_LABEL, drillInfo, endDrill, exportDrill, handoff, importDrill, mark, openNow, packDrill, sellersOpen, startDrill, statuses, unpackDrill } from "./drill.js";
import { esc } from "./esc.js";

export const SAMPLE_CUT = "NC0351070>NC0343045"; // the page's STAGE_CUT
export const STRIKE_AFTER = 5; // replies before the sale is set aside
export const SHIFT_ONE = 7; // replies in shift 1

const river = (rows) => rows.filter((r) => r.kind === "intake");

/** Shift 1 as steps, so the page can paint and pause between them and a test can run them back to back.
 * list: {query, params, rows} as the page's call list ran (rows in river order). After a 'strike' step the
 * caller sets the sale aside on the page. */
export async function* shiftOne(db, list) {
  await startDrill(db, { label: SAMPLE_LABEL, query: list.query, params: list.params });
  let cut = null;
  yield { kind: "start", s: await openNow(db) };
  for (const [i, r] of river(list.rows).slice(0, SHIFT_ONE).entries()) {
    if (i === STRIKE_AFTER) {
      yield { kind: "strike", cut: SAMPLE_CUT };
      cut = [SAMPLE_CUT];
      yield { kind: "struck", s: await openNow(db, null, { cut }) };
    }
    await mark(db, r.pwsid, "acknowledged");
    yield { kind: "ack", pwsid: r.pwsid, s: await openNow(db, null, { cut }) };
  }
  yield await ending(db, cut);
}

/** Shift 2: the river systems that have not replied, in river order, then the same ending. */
export async function* resume(db, list, cut) {
  const st = await statuses(db);
  for (const r of river(list.rows)) {
    if (st.get(r.pwsid)?.has("acknowledged")) continue; // a completed reply is not repeated
    await mark(db, r.pwsid, "acknowledged");
    yield { kind: "ack", pwsid: r.pwsid, s: await openNow(db, null, { cut }) };
  }
  yield await ending(db, cut);
}

async function ending(db, cut) {
  const sellers = await sellersOpen(db, null, { cut });
  return { kind: "end", s: await openNow(db, null, { cut }), top: sellers.rows[0] ?? null, sellers };
}

const int = (n) => n.toLocaleString("en-US");
const plural = (n, one, many) => `${int(n)} ${n === 1 ? one : many}`;
// Wave 12 (polish 3): plain words; the revision a strike makes is said in its own line when it happens.
export const countLine = (s) => `${int(s.open)} of ${plural(s.listed, "system has", "systems have")} not acknowledged.`;
// The end of shift 2, after the seller line: every river system has replied, the buyers are the calls left.
export const shiftTwoLine = (s) => `Shift 2 ends here: ${plural(s.listed - s.open, "system has", "systems have")} acknowledged, and the ${plural(s.open, "system", "systems")} still open ${s.open === 1 ? "is" : "are"} the next calls.`;
export const closingLine = (top) => (top
  ? `${top.seller} has acknowledged. ${plural(top.buyers_open, "system", "systems")} on this list that buy water from it ${top.buyers_open === 1 ? "has" : "have"} not.`
  : "Every system on this list that buys water from one that acknowledged has acknowledged too.");

/**
 * Wires the control into the page. page: {db, slot, list(), ok(), name(pwsid), strike(cut), unstrike(), cut(),
 * repaint(), showQuery(name)}. list() is the call list on screen; ok() says the sample may play here (Asheboro,
 * with water sales). Returns {onView, copyLink}: app.js calls onView after each list paints.
 */
export function mountSample(page, { sleep = (ms) => new Promise((r) => setTimeout(r, ms)), pace = 800 } = {}) {
  const { db, slot } = page;
  const $ = (k) => slot.querySelector(`[data-sample-${k}]`);
  const WHAT = $("what").innerHTML; // the markup is in index.html, so the box shows before this module loads
  const show = (on) => { for (const k of ["play", "resume", "link", "reset"]) $(k).hidden = !on.includes(k); };
  let run = 0; // bumps on every play, resume and reset: a step from an older run stops there
  let linkDone = false;
  const state = (x) => { window.__firstCall.sample = { ...(window.__firstCall.sample ?? {}), ...x }; };
  const nm = (p) => esc(page.name(p));
  const cutNow = () => (page.cut() ? [page.cut()] : null);

  async function reset() {
    run++;
    if ((await drillInfo(db))?.label === SAMPLE_LABEL) await endDrill(db);
    if (page.cut() === SAMPLE_CUT) page.unstrike();
    const url = new URL(location.href);
    if (url.searchParams.has("drill")) {
      url.searchParams.delete("drill");
      history.replaceState(history.state, "", url);
    }
    $("what").innerHTML = WHAT;
    $("count").textContent = $("line").textContent = "";
    show(["play"]);
    state({ step: "reset", playing: false, line: "" });
    await page.repaint();
  }

  // Plays steps: paint after each, pause between. Returns the last step, or null when stopped.
  async function play(steps, my) {
    let last = null, note = "";
    const recent = [];
    const paintLine = () => { $("line").innerHTML = note + (recent.length ? `<p class="sample-recent">Latest replies: ${recent.join(" · ")}</p>` : ""); };
    for await (const st of steps) {
      if (my !== run) return null;
      if (!page.ok() && !linkDone) { await reset(); return null; }
      if (st.kind === "strike") {
        // Wave 12 (polish 3): say it first, then the headline changes.
        const [b, s] = SAMPLE_CUT.split(">").map(nm);
        note = `<p>One sale record is set aside for this exercise: ${b} buys from ${s}.</p>`;
        paintLine();
        await sleep(pace * 2);
        if (my !== run) return null;
        await page.strike(st.cut);
        continue;
      }
      await page.repaint();
      if (st.kind === "struck") {
        const [b, s] = SAMPLE_CUT.split(">").map(nm);
        note = `<p>One sale record is set aside for this exercise: ${b} buys from ${s}. The list was recomputed in one statement with every reply kept (${st.s.ms.toFixed(0)} ms).</p>`;
        paintLine();
        page.showQuery("drill_open");
        slot.scrollIntoView({ block: "nearest" });
      }
      if (st.kind === "ack") {
        recent.push(`${nm(st.pwsid)} acknowledged`);
        if (recent.length > 3) recent.shift();
        paintLine();
      }
      $("count").textContent = countLine(st.s);
      state({ step: st.kind, open: st.s.open, listed: st.s.listed });
      last = st;
      if (st.kind === "end") break;
      await sleep(st.kind === "struck" ? pace * 4 : pace);
    }
    return last;
  }

  async function shift1() {
    if (!page.ok()) return;
    if (await drillInfo(db)) {
      $("line").textContent = "A call log is open in this tab. End it under Tools first; the sample does not replace it.";
      return;
    }
    const my = ++run;
    show(["reset"]);
    $("line").textContent = "";
    state({ step: "start", playing: true, line: "" });
    slot.scrollIntoView({ block: "nearest" });
    try {
      const end = await play(shiftOne(db, page.list()), my);
      if (!end) return;
      const url = await linkFor();
      $("link").href = url;
      $("line").innerHTML = `<p>${esc(closingLine(end.top))}</p><p>Shift 1 ends here. The handoff link holds the call log itself (system IDs and replies); nothing is uploaded. The sale record stays set aside until Reset puts it back.</p>`;
      show(["link", "reset"]);
      state({ playing: false, step: "shift1", line: $("line").innerText, top: end.top, link: url });
    } catch (err) {
      $("line").textContent = `The sample stopped: ${err.message}`;
      state({ playing: false, error: err.message });
    }
  }

  async function shift2() {
    const my = ++run;
    show(["reset"]);
    state({ step: "resume", playing: true });
    try {
      const end = await play(resume(db, page.list(), cutNow()), my);
      if (!end) return;
      $("line").innerHTML = `<p>${esc(closingLine(end.top))}</p><p>${esc(shiftTwoLine(end.s))} The sale record stays set aside until Reset puts it back.</p>`;
      show(["reset"]);
      state({ playing: false, step: "shift2", line: $("line").innerText, top: end.top });
    } catch (err) {
      $("line").textContent = `The sample stopped: ${err.message}`;
      state({ playing: false, error: err.message });
    }
  }

  // The link for the drill open now: this page's address (start and ?cut=) plus the drill, packed.
  async function linkFor() {
    const url = new URL(location.href);
    url.searchParams.set("drill", packDrill(await exportDrill(db)));
    return url.href;
  }

  // Shift 2: a ?drill= link, once per page load, after the list (and its ?cut=) has painted.
  async function openLink(packed) {
    linkDone = true;
    let x;
    try {
      x = unpackDrill(packed);
      if (await drillInfo(db) && !confirm("This link holds a call log. Replace the call log open in this tab?")) return;
      await importDrill(db, x);
    } catch (err) {
      slot.hidden = false;
      $("line").textContent = err.message;
      return;
    }
    await page.repaint();
    const h = await handoff(db, null, { cut: cutNow() });
    const sample = x.drill.label === SAMPLE_LABEL;
    const names = (ps) => ps.map(nm).join(", ");
    const [b, s] = (page.cut() ?? "").split(">").map(nm);
    $("what").innerHTML = sample
      ? "<b>Sample handoff, shift 2.</b> An exercise: the script picks who replies, and nothing is sent or dialed. What follows is one statement over the graph in this tab."
      : "<b>Call log handoff.</b> A call log opened from a link. What follows is one statement over the graph in this tab.";
    $("count").textContent = countLine({ revision: h.revision, open: h.pending.length, listed: h.listed });
    $("line").innerHTML = `<ul class="handoff">`
      + (h.removed.length ? `<li><b>${plural(h.removed.length, "system left", "systems left")} this list</b> with the sale record ${b} buys from ${s} set aside.<details><summary>Which</summary>${names(h.removed)}</details></li>` : "")
      + `<li><b>${plural(h.retained.length, "reply still applies", "replies still apply")}</b> on this list.${h.kept_off_list.length ? ` ${plural(h.kept_off_list.length, "reply is", "replies are")} kept for systems off it now (${names(h.kept_off_list)}).` : ""}</li>`
      + `<li><b>Next</b>, in river order: ${h.pending.length ? nm(h.pending[0]) : "no one; every system on this list has acknowledged"}.</li></ul>`;
    show(sample ? ["resume", "reset"] : []);
    state({ step: "handoff", playing: false, handoff: { retained: h.retained.length, pending: h.pending.length, removed: h.removed.length, next: h.pending[0] ?? null } });
    slot.hidden = false;
    slot.scrollIntoView({ block: "nearest" });
  }

  async function copyLink(line) {
    const url = await linkFor();
    try {
      await navigator.clipboard.writeText(url);
      line.textContent = "Link copied. It holds the call log itself (system IDs, replies and times of each revision); nothing is uploaded.";
    } catch {
      line.innerHTML = `Copy this link: <a href="${esc(url)}">call log link</a>. It holds the call log itself; nothing is uploaded.`;
    }
  }

  slot.addEventListener("click", (e) => {
    if (e.target.closest("[data-sample-play]")) shift1();
    if (e.target.closest("[data-sample-resume]")) shift2();
    if (e.target.closest("[data-sample-reset]")) reset();
  });
  show(["play"]);

  return {
    play: shift1,
    copyLink,
    onView() {
      const packed = new URLSearchParams(location.search).get("drill");
      if (packed && !linkDone) return openLink(packed);
      slot.hidden = !page.ok() && !linkDone;
    },
  };
}
