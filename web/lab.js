// Lab record (wave 10 B): EPA's 2013 to 2016 survey samples for 1,4-dioxane, counted against Asheboro's list
// in this tab by one statement (data/lab-record.json, built by pipeline/ucmr3.py). Counts only: no system
// names and no result values, on screen or in the file. tests/web/lab.test.mjs pins the rows to relate-db's.
import { upstreamCount } from "./calllist.js";
import { esc } from "./esc.js";

const int = (n) => Number(n).toLocaleString("en-US");

/** Runs the statement and the Jordan Lake intake's upstream count. -> { rows, up: {outfalls, major}, ms } */
export async function labRecord(db, data) {
  const t0 = performance.now();
  const r = await db.query(data.cypher, { start_id: data.start_id, tested: data.tested });
  const up = await upstreamCount(db, data.jordan[0]);
  return { rows: r.rows, up, ms: performance.now() - t0 };
}

/** The four lines, in order: on the list, the control, the one buyer's sample points, Jordan Lake. */
export function labLines({ rows, up }) {
  const g = (set, listed) => rows.find((r) => r.set === set && r.listed === listed);
  const s = g("survey", true), c = g("control", false), j = g("jordan", false), p1 = g("points", true), p0 = g("points", false);
  const all = Number(s.with_detection) === Number(s.entries) ? `All ${int(s.entries)}` : int(s.with_detection);
  return [
    `${int(s.entries)} of the ${int(s.list)} systems on this list were tested. ${all} had a detection, in ${int(s.detections)} of ${int(s.samples)} samples.`,
    `${int(c.entries)} tested systems that no outfall in DEQ's 1,4-dioxane releases reaches: ${int(c.detections)} detections in ${int(c.samples)} samples.`,
    `One buyer on this list has ${int(Number(p1.entries) + Number(p0.entries))} sampling points. Where it takes water from a seller on this list: ${int(p1.detections)} of ${int(p1.samples)} samples. At the other ${int(p0.entries)}: ${int(p0.detections)} of ${int(p0.samples)}.`,
    `${int(j.with_detection)} tested systems off this list take water from Jordan Lake and had a detection. This outfall is not upstream of their intake; ${int(up.outfalls)} other permitted outfalls are.`,
  ];
}

export async function run(el, { db }) {
  const out = el.querySelector("#lab-out");
  out.hidden = false;
  out.innerHTML = `<p class="small">Counting the survey samples</p>`;
  const data = await (await fetch(new URL("data/lab-record.json", import.meta.url))).json();
  const res = await labRecord(db, data);
  const lines = labLines(res);
  out.innerHTML = `<ol class="lab-lines">${lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ol>
    <p class="lab-sentence">${esc(data.sentence)}</p>
    <p class="small">EPA UCMR 3 survey, fetched ${new Date(`${data.source.fetched}T12:00`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}. One Relate statement and one upstream count, run in this tab in ${Math.round(res.ms)} ms.</p>
    <details class="lab-cypher"><summary>The statement</summary><pre>${esc(data.cypher)}</pre></details>`;
  window.__firstCall.lab = { lines, ms: res.ms };
}
