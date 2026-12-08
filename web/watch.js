// The overflow watch (wave 5 D, P1): DEQ's public overflow reports upstream of one water system's sources,
// its own intake or a seller's. This module holds the routing and the statement call; watch.html draws them.
import { snapPin, buildSegIndex, pinParam } from "./snap.js";
import { pinOffset, riverSegments, toFixedEven, MISSING_KM_WARN } from "./calllist.js";
import { openDb } from "./db.js";

// The fields asked of DEQ's feed, here and in tools/watch_snapshot.py (kept equal by tests/web/watch_page.test.mjs).
// The feed also holds the names of the people who submitted and reported each record: never ask for them.
export const LAYER = "https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/survey123_1766d0b5d5294b05a27751560c1f1f97_results/FeatureServer/0/query";
export const OUT_FIELDS = ["incident_number", "program", "county", "municipality", "waterbody", "volume", "volume_waterbody",
  "start_date", "report_date", "CreationDate", "latitude", "longitude"];
export const DAYS = 90;

// A report is routed only when DEQ's own stream index puts it in the Cape Fear basin. DWR's index numbers
// for this basin start 16- (Haw River), 17- (Deep River) or 18- (Cape Fear River): 15A NCAC 02B .0311, the
// Cape Fear River Basin schedule of classifications, and DEQ's Cape Fear classification list (Dec 9, 2013).
// ponytail: a prefix check, not a full index parse; enough to keep a Neuse (27-) or Yadkin (12-) report
// from snapping across a divide onto a Cape Fear reach.
export const CAPE_FEAR_INDEX = /^1[678]-/;
// ponytail: no snap.js divide warning here. DEQ's index already sends both of the feed's cross-divide reports
// (202601763, 202601702) to "other basin", and divide.json marks none of the 9 snapped reports (2026-11-28 copy).
// A divide inside the basin is checkSides' job (below).
// Load it and add divideWarning() to a row if a routed report ever lands in a marked cell.

/** DEQ's stream index from a waterbody field such as "Ellerbe Creek - 27-5-(0.3)", or null. */
export function streamIndex(waterbody) {
  const m = /\s-\s*(\d[\dA-Za-z().,-]*)\s*$/.exec(waterbody ?? "");
  return m ? m[1] : null;
}

/** {status: "routed", snap, index} | {status: "no index"} | {status: "other basin", index} | {status: "no reach"} */
export function routeReport(report, segIndex) {
  const index = streamIndex(report.waterbody);
  if (!index) return { status: "no index" };
  if (!CAPE_FEAR_INDEX.test(index)) return { status: "other basin", index };
  const snap = snapPin(report.latitude, report.longitude, segIndex);
  return snap.error ? { status: "no reach" } : { status: "routed", snap, index };
}

// The nearest reach can lie across a divide inside the basin: DEQ files 202601713 on South Buffalo Creek
// (16-11-14-2, Haw side), but its point is 216 m from a Bull Run reach (Deep side) and 3.1 km from the nearest
// Haw-side reach. So a routed report's reach must drain the way DEQ's index says: through the Haw River (16-), the
// Deep River and not the Haw (17-), or neither (18-, the Cape Fear itself). In the store the Haw's last reach flows
// into the Deep's last reach, so a Haw-side reach reaches both names.
export const SIDES = { 16: "the Haw River", 17: "the Deep River", 18: "the Cape Fear River" };
export const DRAINS_THROUGH = `UNWIND $segs AS sid
MATCH (s0:Seg {id: sid})
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(m:Seg)
WITH sid, collect(DISTINCT m.name) AS names
RETURN sid AS seg, 'Haw River' IN names AS haw, 'Deep River' IN names AS deep`;

/** routes with each routed report whose reach drains to another side than DEQ's index says turned {status: "other side", index, side}. */
export async function checkSides(db, routes) {
  const segs = [...new Set(routes.filter((r) => r.status === "routed").map((r) => r.snap.segId))];
  if (!segs.length) return routes;
  const side = new Map((await db.query(DRAINS_THROUGH, { segs })).rows.map((r) => [r.seg, r.haw ? "16" : r.deep ? "17" : "18"]));
  return routes.map((r) => r.status !== "routed" || side.get(r.snap.segId) === r.index.slice(0, 2) ? r
    : { report: r.report, status: "other side", index: r.index, side: side.get(r.snap.segId) });
}

/** watch_starts' $starts for routed reports: each {n, seg, km, hours, missing_km}, as call_list_one_seg reads a pin. */
export function watchStartsParam(routed, rivers) {
  return routed.map(({ report, snap }) => {
    const { km, hours, missing_km } = pinOffset(rivers.get(snap.segId), snap.comid);
    return { n: report.incident_number, seg: snap.segId, km, hours, missing_km };
  });
}

/** watch_starts rows for one system: the routed reports upstream of its sources, nearest first. */
export async function watchStarts(db, pwsid, starts, includeEmergency = false) {
  if (!starts.length) return [];
  return (await db.query(db.queries.watch_starts, { pwsid, starts, include_emergency: includeEmergency })).rows;
}

/** One keyless query, the same as tools/watch_snapshot.py's. */
export function queryUrl(now = new Date()) {
  const since = new Date(now.getTime() - DAYS * 864e5).toISOString().slice(0, 10);
  const q = new URLSearchParams({ where: `start_date >= DATE '${since}'`, outFields: OUT_FIELDS.join(","),
    returnGeometry: "false", orderByFields: "start_date DESC", f: "json" });
  return `${LAYER}?${q}`;
}

/** Hours for a row, by call_list's clock rules (calllist.js clock()). */
export function hoursText(r) {
  if (r.tidal) return "no estimate, tidal";
  if (r.pool || r.missing_km > MISSING_KM_WARN) return `at least ${toFixedEven(r.hours, 0)} h`;
  return `${toFixedEven(r.hours, 0)} h`;
}

/** watch_lists rows ({report, intake_systems, buyers}) for the routed reports' starts, and the ms it took. */
export async function watchLists(db, starts) {
  if (!starts.length) return { rows: [], ms: 0 };
  const t = performance.now();
  const { rows } = await db.query(db.queries.watch_lists, { starts });
  return { rows, ms: performance.now() - t };
}

/** watch_lists with the starts written in, so it pastes into the Edit tab with no parameters. */
export const watchListsLiteral = (statement, starts) => statement.replace("$starts",
  `[${starts.map((s) => `\n  {n: '${s.n}', seg: '${s.seg}'}`).join(",")}\n]`);

const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
/** The default view's header, for n reports upstream of an intake. */
export function headline(n) {
  if (!n) return "No report in this copy was upstream of a drinking water intake";
  const N = WORDS[n] ?? n.toLocaleString("en-US");
  return n === 1 ? `At least one reported overflow in ${DAYS} days of DEQ reports was upstream of a drinking water intake`
    : `At least ${N} reported overflows in ${DAYS} days of DEQ reports were upstream of a drinking water intake`;
}

// ---- Since the seal (W7 step 9). The section reads DEQ's feed itself, once per view, only when watch.html's
// <section id="since" data-seal-date="YYYY-MM-DD"> carries a date (tools/seal.mjs writes it on stamp day). It routes
// those reports for itself; the 90-day table keeps the committed copy. web/sinceseal.js (C7) checks each report's
// reach list against the sealed one and is imported only then.
export const PROOF = "https://github.com/esbuilds/first-call/blob/main/docs/proof.md";
const UTC_DAY = { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" };
const sealDay = (date) => new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", UTC_DAY);
const readAt = (ms) => `${new Date(ms).toLocaleString("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" })} ET`;
const CAP = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
/** A sealed value as shown: 12 hex digits of a SHA-256, anything else whole. */
export const shortHash = (v) => (/^[0-9a-f]{64}$/.test(v ?? "") ? v.slice(0, 12) : String(v ?? "none"));

/**
 * The section's words. state: {seal: "YYYY-MM-DD", failed} when DEQ's feed did not answer, or {seal, readMs, result}
 * with sinceSeal's {inputs, ok, reports} (reports [] and ok true when nothing started after the seal).
 * Returns {head, lines: [text], link: bool}: head null means no H2.
 */
export function sinceText({ seal, failed = false, readMs = null, result = null }) {
  const sealed = sealDay(seal);
  if (failed) return { head: null, lines: [`The graph was sealed ${sealed}. DEQ's feed didn't answer just now, so reports since then aren't listed; Refresh from DEQ to try again.`], link: false };
  if (!result.ok) return { head: null, link: true, lines: result.inputs.filter((i) => !i.match).map((i) =>
    `This page's ${i.name} doesn't match the seal (sealed ${shortHash(i.sealed)}, here ${shortHash(i.now)}), so no list here is checked against it.`) };
  const n = result.reports.length;
  if (!n) return { head: null, link: false, lines: [`No report that started after ${sealed} has been upstream of a drinking water intake, in DEQ's feed as read ${readAt(readMs)}.`] };
  const N = CAP[n] ?? n.toLocaleString("en-US");
  return { head: `${N} reported overflow${n === 1 ? "" : "s"} that started after ${sealed} ${n === 1 ? "was" : "were"} upstream of a drinking water intake`,
    lines: [`From DEQ's feed as read ${readAt(readMs)}. Each call list below comes from a graph sealed on ${sealed}, before the report was filed. How the seal works:`], link: true };
}

/** One row's cells, the full hashes for titles, and the extra line when the point's list and the reach's differ. */
export function sinceRow(r) {
  const int = (x) => (x == null ? "not given" : Math.round(x).toLocaleString("en-US"));
  const started = new Date(r.started).toLocaleDateString("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", year: "numeric" });
  return {
    cells: [r.record, started, `${r.stream ?? "no stream named"}, ${r.county ?? ""}`,
      `${int(r.volume)} gal total, ${int(r.volume_waterbody)} gal reaching surface water`,
      `${int(r.systems)} system${r.systems === 1 ? "" : "s"}: ${int(r.intake_systems)} with an intake downstream, ${int(r.buyers)} that buy water from them`,
      `its reach's list ${shortHash(r.reach_sha256)}, sealed ${shortHash(r.sealed_sha256)}: ${r.match ? "matched" : "not matched"}`],
    titles: { reach: r.reach_sha256, sealed: r.sealed_sha256 },
    extra: r.systems !== r.reach_systems ? `Call list from the report's point: ${int(r.systems)} systems; sealed list for its reach: ${int(r.reach_systems)}.` : null,
  };
}

// ---- The page (web/watch.html). Nothing below runs in Node.
if (typeof document !== "undefined") {
  const $ = (id) => document.getElementById(id);
  const el = (tag, text, attrs = {}) => Object.assign(document.createElement(tag), attrs, text == null ? {} : { textContent: text });
  const ET = { timeZone: "America/New_York" };
  const day = (ms) => new Date(ms).toLocaleDateString("en-US", { ...ET, month: "short", day: "numeric", year: "numeric" });
  const when = (ms) => ms ? new Date(ms).toLocaleString("en-US", { ...ET, month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "not given";
  const int = (n) => (n == null ? "not given" : Math.round(n).toLocaleString("en-US"));
  const json = (p) => fetch(p).then((r) => { if (!r.ok) throw new Error(`${p}: ${r.status}`); return r.json(); });

  const [db, geo, utilities, snapshot] = await Promise.all([openDb(), json("data/rivers.geojson"), json("data/utilities.json"), json("data/reports.json")]);
  const rivers = riverSegments(geo), segIndex = buildSegIndex(geo);
  const byPwsid = new Map(utilities.map((u) => [u.pwsid, u]));
  for (const u of utilities) $("systems").append(el("option", null, { value: `${u.name} (${u.pwsid})` }));

  let copy = { reports: snapshot.reports, read: Date.parse(snapshot.read), live: false };
  let routes, routed, starts;
  const reroute = async () => {
    routes = await checkSides(db, copy.reports.map((report) => ({ report, ...routeReport(report, segIndex) })));
    routed = routes.filter((r) => r.status === "routed");
    starts = watchStartsParam(routed, rivers);
  };

  function drawCopy() {
    const n = (s) => routes.filter((r) => r.status === s).length;
    $("asof").textContent = `${copy.live ? "Read from DEQ's feed" : "A copy of DEQ's feed read"} ${when(copy.read)} ET: ` +
      `${copy.reports.length} reports started in the ${DAYS} days before it. ${routed.length} are routed to a Cape Fear reach; ` +
      `${n("other basin")} not routed, because DEQ indexes the stream to another basin; ${n("no index")} with no stream index; ` +
      `${n("no reach")} with a Cape Fear index but no reach within 2 km; ${n("other side")} whose nearest reach drains to ` +
      `another part of the basin than DEQ's stream does.`;
    $("refresh").textContent = `Refresh from DEQ (showing the copy read ${day(copy.read)})`;
    const list = $("unrouted");
    list.replaceChildren(...routes.filter((r) => r.status !== "routed").map(({ report: a, status, index, side }) =>
      el("li", `${a.incident_number}, started ${day(a.start_date)}, ${a.waterbody ?? "no stream named"}: not routed, ` +
        (status === "other basin" ? `DEQ indexes this stream to another basin (${index})` :
          status === "no index" ? "DEQ's record gives no stream index" :
          status === "other side" ? `DEQ's index (${index}) puts this stream on ${SIDES[index.slice(0, 2)]} side, but the ` +
            `nearest reach to the report's point drains to ${SIDES[side]}, so no call list is offered from it` :
          "no reach within 2 km of the report's point"))));
  }

  const volume = (a) => `${int(a.volume)} gal total, ${int(a.volume_waterbody)} gal reaching surface water`;
  const labelCells = (tr, table) => {
    const heads = [...table.querySelectorAll("th")].map((th) => th.textContent);
    [...tr.children].forEach((td, i) => { if (heads[i]) td.dataset.label = heads[i]; });
  };
  // Cypher keywords set in the drawer's colour, as app.js does, without innerHTML.
  const KW = /\b(MATCH|OPTIONAL|WHERE|WITH|RETURN|ORDER BY|UNWIND|ANY SHORTEST|DISTINCT|AND|OR|NOT|IN|AS|CASE|WHEN|THEN|ELSE|END)\b/;
  const cypher = (text) => text.split(KW).map((t, i) => (i % 2 ? el("span", t, { className: "kw" }) : document.createTextNode(t)));

  // The default view: every routed report in the copy on screen that is upstream of an intake, largest volume first.
  async function drawRecent() {
    // Only the view on screen holds tr.row rows: one system's card, or this table.
    if ($("recent").hidden) return $("recent-rows").replaceChildren();
    const { rows, ms } = await watchLists(db, starts);
    const reports = new Map(routed.map((r) => [r.report.incident_number, r.report]));
    const dates = copy.reports.map((a) => a.start_date).filter(Boolean);
    $("recent-h").textContent = headline(rows.length);
    $("recent-sub").textContent = (dates.length ? `From NC DEQ's public overflow reports started ${day(Math.min(...dates))} to ` +
      `${day(Math.max(...dates))}, in the copy ${copy.live ? "read from DEQ's feed" : "read"} ${day(copy.read)}. ` : "") +
      "Each report below was routed to a Cape Fear reach that flows to at least one water system's intake. " +
      "Volumes are as reported to DEQ. \u201cAt least\u201d: the page routes only reports whose record gives a stream index; " +
      "the rest are listed below the table.";
    $("recent-table").hidden = rows.length === 0;
    const sorted = rows.map((r) => ({ r, a: reports.get(r.report) })).sort((x, y) => (y.a.volume ?? -1) - (x.a.volume ?? -1));
    $("recent-rows").replaceChildren(...sorted.map(({ r, a }) => {
      const tr = el("tr", null, { className: "row" });
      tr.dataset.report = r.report;
      const n = r.intake_systems + r.buyers;
      tr.append(...[r.report, day(a.start_date), `${a.waterbody ?? "no stream named"}, ${a.county ?? ""}`, volume(a),
        `${int(n)} system${n === 1 ? "" : "s"}: ${int(r.intake_systems)} with an intake downstream, ` +
        `${int(r.buyers)} that buy water from them`].map((c) => el("td", c)),
      el("td").appendChild(el("a", "Open the call list", { href: `./?start=${pinParam(a.latitude, a.longitude)}` })).parentNode);
      labelCells(tr, $("recent-table"));
      return tr;
    }));
    $("stmt-sum").textContent = `Relate computed this table: one statement over the ${starts.length} routed reports' reaches, ` +
      `${rows.length} row${rows.length === 1 ? "" : "s"} in ${Math.max(1, Math.round(ms))} ms. Show the statement`;
    $("stmt-text").replaceChildren(...cypher(watchListsLiteral(db.queries.watch_lists, starts)));
  }

  async function drawCard() {
    const pwsid = new URLSearchParams(location.search).get("watch");
    const u = pwsid && byPwsid.get(pwsid);
    $("card").hidden = !u;
    $("recent").hidden = !!u;
    if (!u) return;
    $("q").value = `${u.name} (${u.pwsid})`;
    $("name").textContent = `DEQ's records reported upstream of ${u.name}`;
    $("sub").textContent = `${u.pwsid}. ${int(u.population)} people served (SDWIS). Its own intake, or a seller's up to three permanent sales away.`;
    const rows = await watchStarts(db, u.pwsid, starts);
    const reports = new Map(routed.map((r) => [r.report.incident_number, r.report]));
    $("none").hidden = rows.length > 0;
    $("table").hidden = rows.length === 0;
    $("rows").replaceChildren(...rows.map((r) => {
      const a = reports.get(r.report);
      const tr = el("tr", null, { className: "row" });
      tr.dataset.report = r.report;
      const link = el("a", "Call list from here", { href: `./?start=${pinParam(a.latitude, a.longitude)}` });
      const cells = [r.report, when(a.start_date), `${a.waterbody ?? "no stream named"}, ${a.county ?? ""}`, volume(a),
        `${toFixedEven(r.river_km, 1)} km above ${r.via_pwsid === u.pwsid ? "its own intake" : `${r.via}'s intake`}`, hoursText(r)];
      tr.append(...cells.map((c) => el("td", c)), el("td").appendChild(link).parentNode);
      labelCells(tr, $("table"));
      return tr;
    }));
  }

  $("q").addEventListener("change", () => {
    const m = /\((NC\d+)\)$/.exec($("q").value);
    if (!m) return;
    history.replaceState(null, "", `?watch=${m[1]}`);
    drawCard().then(drawRecent);
  });
  // Since the seal: hidden, and no request, while data-seal-date is empty.
  const sinceBox = $("since"), sealDate = sinceBox.dataset.sealDate;
  function drawSince(state) {
    const t = sinceText({ seal: sealDate, ...state });
    sinceBox.hidden = false;
    $("since-h").hidden = !t.head;
    $("since-h").textContent = t.head ?? "";
    $("since-sub").replaceChildren(...t.lines.flatMap((l, i) => [i ? " " : "", l]),
      ...(t.link ? [" ", el("a", "docs/proof.md", { href: PROOF })] : []));
    const rows = state.result?.ok ? state.result.reports : [];
    $("since-table").hidden = !rows.length;
    $("since-rows").replaceChildren(...rows.flatMap((r) => {
      const v = sinceRow(r), tr = el("tr", null, { className: "row" });
      tr.dataset.report = r.record;
      tr.append(...v.cells.map((c, i) => {
        const td = el("td", c);
        if (i === 5) td.title = `its reach's list ${v.titles.reach}\nsealed ${v.titles.sealed ?? "none"}`;
        return td;
      }), el("td").appendChild(el("a", "Open the call list", { href: `./?start=${pinParam(r.lat, r.lon)}` })).parentNode);
      labelCells(tr, $("since-table"));
      return v.extra ? [tr, el("tr", null, { className: "since-extra" }).appendChild(el("td", v.extra, { colSpan: 7 })).parentNode] : [tr];
    }));
  }
  // reports: DEQ records already read (a Refresh's), or null to read the feed now.
  async function loadSince(reports = null) {
    if (!sealDate || !$("card").hidden) return;
    let readMs = Date.now();
    try {
      if (!reports) {
        const body = await fetch(queryUrl(), { signal: AbortSignal.timeout(20000) }).then((r) => r.json());
        if (!body.features) throw new Error("no features");
        reports = body.features.map((f) => Object.fromEntries(OUT_FIELDS.map((k) => [k, f.attributes[k] ?? null])));
        readMs = Date.now();
      }
    } catch {
      drawSince({ failed: true });
      document.body.dataset.since = "failed";
      return;
    }
    try {
      const m = await import("./sinceseal.js");
      const routes = await checkSides(db, reports.map((report) => ({ report, ...routeReport(report, segIndex) })));
      let result = { ok: true, inputs: [], reports: [] };
      if (m.afterSeal(routes, sealDate).length) {
        const [seal, graphBytes, pkg] = await Promise.all([json("data/seal.json"), fetch("data/graph.json").then((r) => r.arrayBuffer()),
          json("vendor/relate-wasm/package.json")]);
        result = await m.sinceSeal({ db, seal, routes, rivers, graphBytes, wasmVersion: pkg.version });
      }
      drawSince({ readMs, result });
      document.body.dataset.since = "done";
    } catch {
      drawSince({ failed: true });
      document.body.dataset.since = "failed";
    }
  }

  $("refresh").addEventListener("click", async () => {
    const b = $("refresh");
    b.disabled = true;
    try {
      const body = await json(queryUrl());
      if (!body.features) throw new Error("no features");
      copy = { reports: body.features.map((f) => Object.fromEntries(OUT_FIELDS.map((k) => [k, f.attributes[k] ?? null]))), read: Date.now(), live: true };
      $("refresh-note").textContent = "";
      loadSince(copy.reports);
    } catch {
      $("refresh-note").textContent = `DEQ's feed did not answer. Still showing the copy read ${day(copy.read)}.`;
    }
    await reroute(); drawCopy(); await drawCard(); await drawRecent();
    b.disabled = false;
  });

  await reroute(); drawCopy(); await drawCard(); await drawRecent();
  document.body.dataset.ready = "1";
  loadSince();
}
